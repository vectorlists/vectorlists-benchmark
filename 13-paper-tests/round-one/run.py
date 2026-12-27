"""One client for all ten of our approaches and stock pgvector.  One server, one client, one question at a time, everything in memory.
Each setting answers all questions in one block, after 30 unscored ones; blocks and questions come in random order.  Only ids and times are kept; score.py marks them later.
A design's own work outside the database (look-up tables for codes, the shifted question) and its look-up of the list's size are inside the timed part.
Two sessions are open: `read` with the planner free, `walk` with every route but an ordered index scan switched off.  A design that chooses per question uses both.
usage: run.py reviews|arxiv DIR OUTDIR SYSTEM[,SYSTEM...]|all [per=N] [pick=SETTINGS.json] [seed=N] [resume] [check] [explain]
  per=N    N questions per filter and side (default: all)      pick   only the settings named in the file      check   compare every design's own row counts with the truth, then stop      resume   skip designs already saved in OUTDIR"""
import sys, os, re, json, time, numpy as np, psycopg
from statistics import NormalDist
T, D, OUT, WHICH = sys.argv[1:5]; O = dict(x.split('=') if '=' in x else (x, '1') for x in sys.argv[5:]); REV = T == 'reviews'; DIM = 768 if REV else 384; TY = f'halfvec({DIM})' if REV else f'vector({DIM})'; HERE = os.path.dirname(os.path.abspath(__file__))
H = np.load(D + '/questions.npy').astype(np.float32); Q = np.load(D + '/asked.npy'); M = np.load(D + '/masks.npy', mmap_mode='r'); N = M.shape[1]; A = M.sum(1); rng = np.random.default_rng(int(O.get('seed', 1)))
if 'per' in O: g = np.random.default_rng(3); Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:int(O['per'])] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]
PRED = [f'movie IN (SELECT movie FROM lists WHERE principal = {f})' for f in range(len(M))] if REV else json.load(open(D + '/preds.json'))
def session(*sets):
    c = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={"more" if REV else "postgres"}', autocommit=True); c.execute("SELECT '[1]'::vector"); c.execute("LOAD 'cellmap'")
    for s in ('max_parallel_workers_per_gather = 0', 'jit = off', "work_mem = '64MB'", 'random_page_cost = 1.1', 'plan_cache_mode = force_custom_plan', 'cellmap.enable = off', *sets): c.execute('SET ' + s)
    return c
FORCE = ('enable_seqscan = off', 'enable_bitmapscan = off', 'enable_sort = off')
R = session(); W = session(*FORCE, 'hnsw.iterative_scan = relaxed_order', 'hnsw.scan_mem_multiplier = 8', 'hnsw.max_scan_tuples = 200000'); C = session('cellmap.enable = on'); F = session(*FORCE); PIDS = [c.info.backend_pid for c in (R, W, C, F)]
QV = f'%(q)s::{TY}'; VQ = f'%(q)s::vector({DIM})'; BQ = f'binary_quantize({VQ})::bit({DIM})'; END = f'ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'; lit = lambda v: '[' + ','.join(f'{x:.7g}' for x in v) + ']'
rows = lambda c, s, a: [x[0] for x in c.execute(s, a).fetchall()]
size = lambda f: R.execute('SELECT n FROM list_sizes WHERE principal = %s', (f,)).fetchone()[0]
WALK = lambda f: f'SELECT d.id FROM {T} d WHERE {PRED[f]} ORDER BY d.emb <=> {QV} LIMIT 10'
EXACT = lambda f: f'SELECT d.id FROM lists l JOIN reviews d ON d.movie = l.movie WHERE l.principal = %(p)s {END}' if REV else f'SELECT d.id FROM arxiv d WHERE {PRED[f]} {END}'
LIVE = 'EXISTS (SELECT 1 FROM lists x WHERE x.principal = %(p)s AND x.movie = d.movie)' if REV else 'EXISTS (SELECT 1 FROM acl_int x WHERE x.principal = %(p)s AND x.doc_id = d.id)'      # a copy of the list may be stale: ask the list itself
def width(ef): W.execute(f'SET hnsw.ef_search = {ef}')
# --- stock pgvector
def default(): F.execute('RESET enable_seqscan; RESET enable_bitmapscan; RESET enable_sort'); return lambda f, i, a: rows(F, WALK(f), a)
def stock(ef, upto): width(ef); return lambda f, i, a: rows(R, EXACT(f), a) if size(f) <= upto else rows(W, WALK(f), a)
def exact(): return lambda f, i, a: rows(R, EXACT(f), a)
# --- O1 safety switch, O2 plain-SQL kit, O3 cell index
def switch(ef, small): return lambda f, i, a: rows(R, f"SELECT id FROM knn_switch('{T}', {VQ}, %(w)s, 10, {ef}, {small})", {**a, 'w': PRED[f]})
def guard(ef, rerank):
    tab, col = ('child_bit', 'code') if REV else ('arxiv_bits', 'b'); more = f"20000, 20000, 1e12, '{tab}', '{col}', {rerank}, 0.1" if rerank else '5000'
    R.execute(f'SET hnsw.ef_search = {ef}'); return lambda f, i, a: rows(R, f"SELECT id FROM knn_guard('{T}', 'id', 'emb', '<=>', {VQ}, %(w)s, 10, 'be', {more})", {**a, 'w': PRED[f]})
def key(f):
    if REV: return 'principal', [str(f)], 'true', None
    p = PRED[f]; m = re.match(r"(cat|archive) = '([^']*)'(?: AND (.*))?$", p)
    if m: return m[1], [m[2]], m[3] or 'true', None
    m = re.match(r"cat = ANY\('\{(.*)\}'\)$", p)
    if m: return 'cat', m[1].split(','), 'true', None
    m = re.match(r'ts >= (\d+)$', p)
    if m: return 'tb', [str(b) for b in range(int(m[1]) // 2592000, 760)], p, 'arxiv_kitt'
    return 'label', [re.match(r"labels @> '\{(.*)\}'$", p)[1]], 'true', 'arxiv_kitl'
def kit(budget, rerank, lo, hi): K = [key(f) for f in range(len(M))]; return lambda f, i, a: rows(R, f"SELECT id FROM knn_routed('{T}', {VQ}, 10, %(k)s, %(v)s, %(x)s, {budget}, {rerank}, %(kit)s, %(w)s, ef_max => {hi}, ef_min => {lo})", {**a, 'k': K[f][0], 'v': K[f][1], 'x': K[f][2], 'kit': K[f][3], 'w': PRED[f]})
def cellmap(target): C.execute(f'SET cellmap.target_recall = {target}'); w = lambda f: PRED[f].replace('IN (SELECT', '= ANY (ARRAY(SELECT') + ')' * REV; return lambda f, i, a: rows(C, f'SELECT d.id FROM {T} d WHERE {w(f)} ORDER BY d.emb <=> {QV} LIMIT 10', a)
# --- O4 the filter written into the vector (arXiv: only the 12 filters on one category or archive)
def vector(probes):
    F.execute("LOAD 'vchord'"); [F.execute(f'SET {s}') for s in (*FORCE, f"vchordrq.probes = '{probes}'")]
    if REV: vals = 'ARRAY[' + ','.join(f"'{f}'" for f in range(len(M))) + ']'; return lambda f, i, a: rows(F, f"SELECT d.id FROM (SELECT id FROM reviews_fv ORDER BY v <-> ({VQ} || fv_ask_tags(ARRAY['{f}'], {vals}, 1.5::real))::halfvec(792) LIMIT 10) s JOIN reviews d USING (id) WHERE {LIVE}", a)
    arch = dict(F.execute('SELECT DISTINCT cat, archive FROM arxiv').fetchall())
    def ask(f, i, a):
        m = re.match(r"(cat|archive) = '([^']*)'$", PRED[f]); u, v = (arch[m[2]], f"'{m[2]}'") if m[1] == 'cat' else (m[2], 'NULL')
        return rows(F, f"SELECT id FROM (SELECT * FROM arxiv ORDER BY (fv_row(emb, 32, 1.5::real, archive, cat))::vector(448) <-> fv_ask({VQ}, 32, 1.5::real, '{u}', {v})::vector(448) LIMIT 10) s WHERE {PRED[f]}", a)
    ask.only = lambda f: bool(re.match(r"(cat|archive) = '[^']*'$", PRED[f])); return ask
# --- O5 packed runs per list, O10 packed runs per parent, O6 and O10 with the graph for long lists.  kind 1: plain 1-bit codes; 3: the same with a centre and two correction numbers per row
def best(kind, r, ts=False): return f'hamtop(ids, codes, substring(bit_send({BQ}) FROM 5), {r}, NULL, NULL, NULL, NULL, NULL)' if kind == 1 else f'rabtop(ids, codes, corr, (SELECT rabq(({VQ} - c)::real[]) FROM centre), {r}, ' + ('tss, lo, NULL::int4)' if ts else 'NULL::bytea, NULL::bytea)')
def runs(kind, r): s = f"SELECT d.id FROM {T} d WHERE d.id = ANY((SELECT {best(kind, r)} FROM {'acl_runs' if kind == 1 else 'acl_r3'} WHERE principal = %(p)s)::int[]) AND {LIVE} {END}"; return lambda f, i, a: rows(R, s, a)
def parent(r):
    s = lambda ts: f"SELECT d.id FROM {T} d WHERE d.id = ANY((SELECT {best(3, r, ts)} FROM " + ('lists l JOIN movie_r3 m ON m.pmovie = l.movie' if REV else 'cat_lists l JOIN cat_r3 m ON m.pcat = l.cat') + f' WHERE l.principal = %(p)s)::int[]) {END}'; a_, b_ = s(False), s(True)
    if REV: return lambda f, i, a: rows(R, a_, a)
    return lambda f, i, a: rows(R, EXACT(f), a) if PRED[f].startswith('labels') else rows(R, b_ if 'ts' in PRED[f] else a_, a)      # labels have no parent: the exact route
def graph(read, ef, upto): width(ef); return lambda f, i, a: read(f, i, a) if size(f) <= upto else rows(W, WALK(f), a)
# --- O8 residual codes, O9 1-bit codes in a column of the list
Z = {}
def books(b):
    k = 12 if b == 12 else 32
    if k not in Z: z = np.load(f'{D}/codes{k}.npz'); x = z['codes'][:, 0]; Z[k] = z['books'], np.array([np.bincount(x[np.flatnonzero(m)], minlength=256) for m in M])
    return Z[k][0][:b], Z[k][1]
U = lambda b: f'{b:02x}000000-0000-0000-0000-000000000000' if b < 256 else 'ffffffff-ffff-ffff-ffff-ffffffffffff'; B = lambda b: bytes([b]) if b < 256 else b'\xff' * 33
def codes(b, place, r, cap):
    book, cnt = books(b); uu = b == 12; typ, edge, fn = ('uuid', U, 'id_similarity') if uu else ('bytea', B, 'code_similarity'); tab, col = {'column': (f'acl_code{"" if uu else b}', 'code'), 'id': ('acl_uid' if REV else 'acl', 'doc_id'), 'table': ('', '')}[place]
    base, k, out = ('docs', 'id', 'old_id') if place == 'id' and not REV else (T, 'uid' if place == 'id' else 'id', 'id'); top = lambda inner: f'SELECT d.{out} FROM ({inner} LIMIT {r}) y JOIN {base} d ON d.{k} = y.doc_id {END}'
    if place == 'table': whole = top('SELECT x.doc_id FROM acl_int x JOIN ' + ('rcode k ON k.id = x.doc_id WHERE x.principal = %(p)s ORDER BY id_similarity(k.code, %(t)s) DESC' if REV else 'idmap k ON k.old_id = x.doc_id WHERE x.principal = %(p)s ORDER BY id_similarity(k.id, %(t)s) DESC')); R.execute('SET enable_hashjoin = off')
    else: whole = top(f'SELECT doc_id FROM {tab} WHERE principal = %(p)s ORDER BY {fn}({col}, %(t)s) DESC'); near = top(f'SELECT x.doc_id FROM unnest(%(lo)s::{typ}[], %(hi)s::{typ}[]) r(lo, hi), LATERAL (SELECT doc_id, {col} AS k FROM {tab} WHERE principal = %(p)s AND {col} >= r.lo AND {col} < r.hi) x ORDER BY {fn}(x.k, %(t)s) DESC')
    def ask(f, i, a):
        t = (book @ H[i]).astype(np.float32); a = {**a, 't': t.tobytes()}
        if place == 'table' or A[f] <= cap: return rows(R, whole, a)
        o = np.argsort(-t[0]); ch = np.sort(o[:int(np.searchsorted(np.cumsum(cnt[f][o]), cap)) + 1]); return rows(R, near, {**a, 'lo': [edge(int(x)) for x in ch], 'hi': [edge(int(x) + 1) for x in ch]})
    return ask
def bits(r): s = f'SELECT d.id FROM (SELECT doc_id FROM acl_bit WHERE principal = %(p)s ORDER BY code <~> {BQ} LIMIT {r}) y JOIN {T} d ON d.id = y.doc_id {END}'; return lambda f, i, a: rows(R, s, a)
# --- O7 the question shifted by the filter's own mean and covariance: 11-deep-think/study/lib.py, class Steer, with its quadratic forms multiplied out so that a question costs 7 matrix products and not 40
nd = NormalDist(); ETA, ZETA = (1.0, 10.0), np.array([1.0, 2.0, 4.0, 8.0, 16.0]); ST = {}
def moments():
    if os.path.exists(D + '/moments.npz'): z = np.load(D + '/moments.npz'); return z['mu'], z['cov']
    V = np.load(D + '/vectors.npy', mmap_mode='r'); g = np.zeros((len(M) + 1, DIM, DIM)); s = np.zeros((len(M) + 1, DIM)); n = np.zeros(len(M) + 1)
    for i in range(0, N, 50000):
        X = np.array(V[i:i + 50000], 'f4')
        for f in range(len(M) + 1): x = X[M[f, i:i + 50000]] if f < len(M) else X; g[f] += x.T @ x; s[f] += x.sum(0); n[f] += len(x)
    mu = s / n[:, None]; cov = g / n[:, None, None] - mu[:, :, None] * mu[:, None, :]; np.savez(D + '/moments.npz', mu=mu, cov=cov); return mu, cov
def steer(f, q):
    if not ST: ST['m'] = moments()
    if f not in ST:
        mu, cov = ST['m']; ridge = lambda S: S + .03 * np.trace(S) / DIM * np.eye(DIM); SS, SN, dm = cov[f], cov[-1], mu[f] - mu[-1]; a = float(A[f]); Bs = [np.linalg.inv(ridge(SN) + e * ridge(SS)) for e in ETA]
        ST[f] = SS, SN, dm, a, nd.inv_cdf(1 - 10 / a), [(b, b @ dm, SS @ (b @ dm), SN @ (b @ dm)) for b in Bs]
    SS, SN, dm, a, zb, P = ST[f]; cdf = lambda x: np.array([nd.cdf(v) for v in np.atleast_1d(x)]); Sq = SS @ q; sig = np.sqrt(q @ Sq)
    cost = lambda ud, cu, vN, vS: (N - a) * (1 - cdf((ud + zb * cu) / np.sqrt(vN))) + a * (1 - cdf(zb * cu / np.sqrt(vS))); depth = float(cost(q @ dm, sig, q @ (SN @ q), sig * sig)[0]); top = (np.inf,)
    for b, x, Sx, Nx in P:
        e = b @ Sq / sig; z = ZETA * zb; Se, Ne = SS @ e, SN @ e; c = cost(x @ dm + z * (e @ dm), (x @ Sq + z * (e @ Sq)) / sig, x @ Nx + 2 * z * (e @ Nx) + z * z * (e @ Ne), x @ Sx + 2 * z * (e @ Sx) + z * z * (e @ Se)); j = int(np.argmin(c))
        if c[j] < top[0]: top = c[j], x + z[j] * e
    return depth, top[1] / np.linalg.norm(top[1])
DEEP = 1000                                                                          # shift only when the plain question would have to read more rows than this: the rule of 11-deep-think
def shift(ef, inner, upto):
    width(ef); s = lambda f: f'SELECT d.id FROM (SELECT id, emb FROM {T} WHERE {PRED[f]} ORDER BY emb <=> %(u)s::{TY} LIMIT {inner}) d {END}'
    def ask(f, i, a):
        if size(f) <= upto: return rows(R, EXACT(f), a)
        depth, u = steer(f, H[i].astype('f8')); return rows(W, WALK(f), a) if depth < DEEP else rows(W, s(f), {**a, 'u': lit(u)})
    return ask
H_ = [f'{T}_hnsw']; LISTS = ['acl_int_pkey']; G = json.load(open(HERE + '/grid.json'))       # name -> settings; fixed before the timed runs
S = {  # name: (relations it needs beyond the table, its key and the list, settings -> ask)
 'default': (H_, default), 'stock': (H_, stock), 'exact': ([], exact), 'switch': (H_ + [f'{T}_sample256'], switch), 'guard': (H_ + (['child_bit_key', 'child_bit'] if REV else ['arxiv_bits', 'arxiv_bits_cat', 'arxiv_bits_archive_ts', 'arxiv_bits_ts', 'arxiv_bits_labels']), guard),
 'kit': (H_ + [f'{T}_cells', f'{T}_kit', f'{T}_kit_n', f'{T}_kit_n_i', f'{T}_kit_n_c'] + (['reviews_kit_key'] if REV else ['arxiv_kit_cat', 'arxiv_kit_archive', 'arxiv_kitt', 'arxiv_kitt_key', 'arxiv_kitl', 'arxiv_kitl_key']), kit), 'cellmap': ([f'{T}_cellmap'], cellmap),
 'vector': (['reviews_fv', 'reviews_fv_v'] if REV else ['arxiv_fv'], vector), 'runs': (['acl_r3', 'acl_r3_pkey'], runs), 'runs with plain codes': (['acl_runs', 'acl_runs_pkey'], runs), 'runs and graph': (['acl_r3', 'acl_r3_pkey'] + H_, lambda r, ef, upto: graph(runs(3, r), ef, upto)), 'shift': (H_, shift),
 'code 12 in its own table': (['rcode', 'rcode_by_row'] if REV else ['idmap', 'idmap_by_row'], codes), 'code 12 in the list': (['acl_code', 'acl_code_key'], codes), 'code 12 in the id': (['acl_uid', 'acl_uid_pkey'] if REV else ['acl', 'acl_pkey'], codes), 'code 24 in the list': (['acl_code24', 'acl_code24_key'], codes), 'code 32 in the list': (['acl_code32', 'acl_code32_key'], codes),
 'bits and graph': (['acl_bit', 'acl_bit_key'] + H_, lambda r, ef, upto: graph(bits(r), ef, upto)), 'parent runs': (['movie_r3', 'movie_r3_pkey'] if REV else ['cat_r3', 'cat_r3_pkey'], parent), 'parent runs and graph': ((['movie_r3', 'movie_r3_pkey'] if REV else ['cat_r3', 'cat_r3_pkey']) + H_, lambda r, ef, upto: graph(parent(r), ef, upto))}
# Storage is what a design adds to the table, its ordinary indexes and the plain list.  arXiv: the list is acl_int, and a code column (or a coded id) replaces its table, so only the growth counts.
# Reviews: the list is `lists`, one row a movie, so a list with one row a review is extra in full.
LESS = {} if REV else {**{k: ['acl_int'] for k in ('code 12 in the list', 'code 24 in the list', 'code 32 in the list', 'bits and graph')}, 'code 12 in the id': ['acl_int', 'acl_int_pkey']}
HEAP = {'code 12 in the list': 'acl_code', 'code 24 in the list': 'acl_code24', 'code 32 in the list': 'acl_code32', 'bits and graph': 'acl_bit', **({'code 12 in its own table': 'acl_int'} if REV else {})}
for k, h in HEAP.items(): S[k] = (sorted({*S[k][0], h, *(['acl_int_pkey'] if h == 'acl_int' else [])}), S[k][1])
WHICH = list(S) if WHICH == 'all' else WHICH.split(','); PICK = json.load(open(O['pick'])) if 'pick' in O else None
cpu = lambda: sum(int(x) for p in PIDS for x in open(f'/proc/{p}/stat').read().rsplit(')', 1)[1].split()[11:13]) / os.sysconf('SC_CLK_TCK')
arg = [{'p': int(r[0]), 'q': lit(H[int(r[2])])} for r in Q]
if 'check' in O:
    one = lambda s: [R.execute(s.replace('@', str(f)).replace('#', PRED[f])).fetchone()[0] for f in range(len(M))]; per = lambda t, k='principal', n='sum(n)': one(f'SELECT {n} FROM {t} WHERE {k} = @')
    par = 'lists l JOIN movie_r3 m ON m.pmovie = l.movie' if REV else 'cat_lists l JOIN arxiv m ON m.cat = l.cat AND m.ts >= coalesce(l.lo, 0)'; K = [key(f) for f in range(len(M))]
    kitn = [R.execute(f"SELECT count(*) FROM {k[3] or T + '_kit'} WHERE {k[0]} = ANY (%s) AND {k[2]}", (k[1],)).fetchone()[0] for k in K]
    for name, got in (('the condition', one(f'SELECT count(*) FROM {T} WHERE #')), ('list_sizes', per('list_sizes')), ('acl_int', per('acl_int', n='count(*)')), ('packed runs', per('acl_r3')), ('packed runs with plain codes', per('acl_runs')), ('codes 12', per('acl_code', n='count(*)')), ('coded ids', per('acl_uid' if REV else 'acl', n='count(*)')), ('1-bit codes', per('acl_bit', n='count(*)')), ('codes 24', per('acl_code24', n='count(*)')), ('codes 32', per('acl_code32', n='count(*)')), ('kit', kitn), ('parent', per(par, 'l.principal', 'sum(m.n)' if REV else 'count(*)'))):
        off = [(f, int(a), g) for f, (a, g) in enumerate(zip(A, got)) if a != g and not (name == 'parent' and PRED[f].startswith('labels'))]; print(f'{name:26s} {len(M) - len(off)} of {len(M)} lists agree with the truth', off[:4] or '')
    sys.exit()
os.makedirs(OUT, exist_ok=True)
for name in [WHICH[i] for i in rng.permutation(len(WHICH))]:
    out = f"{OUT}/{name.replace(' ', '-').replace(',', '')}.npz"
    if 'resume' in O and os.path.exists(out): print(f'{name:26s} kept from the run before', flush=True); continue
    rel, make = S[name]; todo = [tuple(s) for s in (G[name] if not PICK else PICK[name] if isinstance(PICK[name], list) else [PICK[name]['average']] + [PICK[name]['every filter']] * (PICK[name]['every filter'] != PICK[name]['average']))]; nb = 0; R.execute('RESET enable_hashjoin; RESET hnsw.ef_search')
    for r in [T, 'arxiv_id' if not REV else 'reviews_pkey', *(['reviews_movie', 'lists', 'lists_pkey', 'reviews_uid'] if REV else ['docs', 'docs_pkey'] * (name == 'code 12 in the id')), *LISTS, *rel]: b = R.execute('SELECT pg_prewarm(%s), pg_relation_size(%s::regclass)', (r, r)).fetchone(); nb += b[1] * (r in rel)
    nb -= sum(R.execute('SELECT pg_relation_size(%s::regclass)', (r,)).fetchone()[0] for r in LESS.get(name, []))
    if name == 'shift': steer(0, H[0].astype('f8')); nb += len(M) * (DIM + DIM * (DIM + 1) // 2) * 4
    ids = np.full((len(todo), len(Q), 10), -1, 'i4'); ms = np.full((len(todo), len(Q)), np.nan, 'f4'); proc = np.full(len(todo), np.nan); sel = np.arange(len(Q)) if name != 'exact' else np.sort(np.unique(np.column_stack([Q[:, 0], Q[:, 1]]), axis=0, return_index=True)[1])
    for j in rng.permutation(len(todo)):
        ask = make(*todo[j]); ok = [k for k in rng.permutation(sel) if not hasattr(ask, 'only') or ask.only(int(Q[k, 0]))]
        for k in ok[:30]: ask(int(Q[k, 0]), int(Q[k, 2]), arg[k])
        if 'explain' in O: continue
        c0 = cpu()
        for k in ok: t = time.perf_counter(); g = ask(int(Q[k, 0]), int(Q[k, 2]), arg[k]); ms[j, k] = (time.perf_counter() - t) * 1e3; ids[j, k, :len(g)] = g
        proc[j] = (cpu() - c0) / len(ok) * 1e3
    np.savez_compressed(out, system=name, settings=json.dumps(todo), ids=ids, ms=ms, proc=proc, questions=Q, bytes=nb); print(f'{name:26s} {len(todo):2d} settings, mean ms ' + ' '.join(f'{x:.1f}' for x in np.nanmean(ms, 1)), flush=True)
