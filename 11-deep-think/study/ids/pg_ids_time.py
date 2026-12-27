"""Time filtered search where the permission list lives in another table.
coded:  rank the principal's permission entries by the code inside each id (no vectors touched), fetch the best R rows by primary key, re-rank exactly.
capped: the same, but read only the id ranges of the nearest first-level clusters until about CAP entries are scored.
stock:  pgvector 1.0 HNSW over the table with the permission table as a semi-join (relaxed iterative scan), and the exact join-and-sort.
usage: pg_ids_time.py SIMDIR CODES.npz UUIDS.npy OUT.npy [explain|check|run]"""
import sys, time, numpy as np, psycopg
SIM, CO, UU, OUT, MODE = sys.argv[1:6]; z = np.load(CO); codes, CB = z['codes'], z['books']; U = np.load(UU)
V = np.load(SIM + '/V.npy', mmap_mode='r'); H = np.load(SIM + '/H.npy'); M = np.load(SIM + '/M.npy', mmap_mode='r'); Q = np.load(SIM + '/Q.npy'); n = len(V)
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres', autocommit=True)
c.execute("SET max_parallel_workers_per_gather = 0; SET jit = off; SET work_mem = '64MB'; SET hnsw.iterative_scan = relaxed_order")
cnt = np.zeros((len(M), 256), np.int64)
for f in range(len(M)): cnt[f] = np.bincount(codes[np.flatnonzero(M[f]), 0], minlength=256)
def uu(b): return f'{b:02x}000000-0000-0000-0000-000000000000'
LO = [uu(b) for b in range(256)]; HI = [uu(b + 1) for b in range(255)] + ['ffffffff-ffff-ffff-ffff-ffffffffffff']
def vec(q): return '[' + ','.join(f'{x:.7g}' for x in q) + ']'
SQL = {
 'coded': "SELECT d.old_id FROM docs d WHERE d.id = ANY((SELECT id_top(doc_id, %(t)s, %(R)s) FROM acl WHERE principal = %(p)s)::uuid[]) ORDER BY d.emb <=> %(q)s::vector LIMIT 10",
 'capped': "SELECT d.old_id FROM docs d WHERE d.id = ANY((SELECT id_top(x.doc_id, %(t)s, %(R)s) FROM unnest(%(lo)s::uuid[], %(hi)s::uuid[]) r(lo, hi), LATERAL (SELECT doc_id FROM acl WHERE principal = %(p)s AND doc_id >= r.lo AND doc_id < r.hi) x)::uuid[]) ORDER BY d.emb <=> %(q)s::vector LIMIT 10",
 'stock_hnsw': "SELECT a.id FROM arxiv a WHERE a.id IN (SELECT doc_id FROM acl_int WHERE principal = %(p)s) ORDER BY a.emb <=> %(q)s::vector LIMIT 10",
 'stock_exact': "WITH x AS MATERIALIZED (SELECT a.id, a.emb FROM acl_int x JOIN arxiv a ON a.id = x.doc_id WHERE x.principal = %(p)s) SELECT id FROM x ORDER BY emb <=> %(q)s::vector LIMIT 10",
 'nf_capped': "SELECT d.old_id FROM docs d WHERE d.id = ANY((SELECT id_top(x.id, %(t)s, %(R)s) FROM unnest(%(lo)s::uuid[], %(hi)s::uuid[]) r(lo, hi), LATERAL (SELECT id FROM docs WHERE id >= r.lo AND id < r.hi) x)::uuid[]) ORDER BY d.emb <=> %(q)s::vector LIMIT 10",
 'nf_hnsw': "SELECT a.id FROM arxiv a ORDER BY a.emb <=> %(q)s::vector LIMIT 10"}
def args(f, qid, R=300, cap=None):
    q = H[qid].astype(np.float32); t0 = time.perf_counter(); t = (CB @ q).astype(np.float32); a = {'t': t.tobytes(), 'R': R, 'p': f, 'q': vec(q)}
    if cap:
        order = np.argsort(-t[0]); cs = np.cumsum((cnt[f] if f >= 0 else nall)[order]); k = int(np.searchsorted(cs, cap)) + 1; ch = np.sort(order[:k])
        a['lo'] = [LO[b] for b in ch]; a['hi'] = [HI[b] for b in ch]
    return a, (time.perf_counter() - t0) * 1e3
nall = np.bincount(codes[:, 0], minlength=256)
def truth(S, q):
    s = V[S] @ q if len(S) < n else np.asarray(V) @ q; k = min(10, len(S)); t10 = -np.partition(-s, k - 1)[k - 1]; return t10, 1 - 1.0404 * (1 - t10)
def grade(ids, q, t10, acc):
    s = np.sort(V[np.sort(np.array(ids, int))] @ q)[::-1][:10] if len(ids) else np.zeros(0)
    return float((s >= t10 - 1e-6).sum() / 10), float((s >= acc).sum() / 10), len(ids)
def run(name, a, ef=40):
    if name.startswith('stock') or name == 'nf_hnsw': c.execute(f'SET hnsw.ef_search = {ef}')
    t0 = time.perf_counter(); r = c.execute(SQL[name], a).fetchall(); return [x[0] for x in r], (time.perf_counter() - t0) * 1e3
if MODE == 'explain':
    for f in (int(np.argmin(M.sum(1))), int(np.argmax(M.sum(1)))):
        a, _ = args(f, int(Q[Q[:, 0] == f][0, 2]), 300, 50000)
        for name in ('coded', 'capped', 'stock_hnsw', 'stock_exact'):
            print(f'--- {name}, principal {f}, allowed {int(M[f].sum())}'); print('\n'.join(r[0] for r in c.execute('EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF) ' + SQL[name], a).fetchall()))
    sys.exit()
if MODE == 'check':   # the aggregate's chosen ids must equal numpy's top-R by the same code score
    bad = 0
    for f in range(len(M)):
        qid = int(Q[Q[:, 0] == f][0, 2]); q = H[qid].astype(np.float32); a, _ = args(f, qid, 300); S = np.flatnonzero(M[f]); T = CB @ q
        e = np.zeros(len(S), np.float32)
        for l in range(CB.shape[0]): e += T[l][codes[S, l]]
        want = set(np.lexsort((S, -e))[:300].tolist()); want = {bytes(U[S[i]]) for i in want}
        got = {x.bytes for x in c.execute('SELECT unnest(id_top(doc_id, %(t)s, %(R)s)) FROM acl WHERE principal = %(p)s', a).fetchall() and [r[0] for r in c.execute('SELECT unnest(id_top(doc_id, %(t)s, %(R)s)) FROM acl WHERE principal = %(p)s', a).fetchall()]}
        e300 = np.sort(e)[::-1][299] if len(e) >= 300 else -9; ties = int((e == e300).sum()) if len(e) >= 300 else 0
        bad += len(want ^ got) > 2 * max(ties - 1, 0)
    print('filters where the aggregate and numpy disagree beyond ties:', bad, 'of', len(M)); sys.exit()
rows = []; pairs = [tuple(map(int, x)) for x in Q]
for f in range(len(M)): c.execute('SELECT count(*) FROM acl WHERE principal = %s', (f,))
for i, (f, side, qid) in enumerate(pairs[:60]):   # warm-up, not recorded
    for name in ('coded', 'stock_hnsw'): run(name, args(f, qid)[0])
t_start = time.time()
for i, (f, side, qid) in enumerate(pairs):
    S = np.flatnonzero(M[f]); q = H[qid].astype(np.float32); t10, acc = truth(S, q); r = [f, side, qid, len(S)]
    for name, R, cap, ef in (('coded', 300, None, 0), ('coded', 1000, None, 0), ('capped', 300, 50000, 0), ('capped', 1000, 100000, 0), ('stock_hnsw', 0, None, 40), ('stock_hnsw', 0, None, 200), ('stock_exact', 0, None, 0)):
        a, tm = args(f, qid, R or 300, cap); nm = 'coded' if name == 'capped' and len(S) <= cap else name; ids, ms = run(nm, a, ef or 40); r += [ms + (tm if name in ('coded', 'capped') else 0), *grade(ids, q, t10, acc)]
    rows.append(r)
    if i % 100 == 99: print(i + 1, 'pairs', round(time.time() - t_start), 's', flush=True)
for j, qid in enumerate(np.unique(Q[:, 2])[:200]):   # no filter at all
    q = H[qid].astype(np.float32); t10, acc = truth(np.arange(n), q); r = [-1, 2, int(qid), n]
    for name, R, cap, ef in (('nf_capped', 300, 50000, 0), ('nf_capped', 300, 100000, 0), ('nf_capped', 1000, 200000, 0), ('nf_hnsw', 0, None, 40), ('nf_hnsw', 0, None, 100), ('nf_hnsw', 0, None, 200), ('nf_hnsw', 0, None, 400)):
        a, tm = args(-1, qid, R or 300, cap); ids, ms = run(name, a, ef or 40); r += [ms + (tm if name == 'nf_capped' else 0), *grade(ids, q, t10, acc)]
    rows.append(r)
np.save(OUT, np.array(rows, dtype=np.float64)); print('saved', len(rows), 'rows')
