"""Search a movie's reviews when the permission or filter is on the MOVIE.  One server, one session, one question at a time, designs in random order, everything in memory.
Settings are frozen from the arXiv run (../../11-deep-think/study/ids/pg_four_designs.py): 300 rows fetched by code, 50,000 entries for the nearest-cluster forms, ef_search 40 and 200.
stock40, stock200, stock_deep  pgvector HNSW, relaxed iterative scan, the movie list as a semi-join; stock_deep may scan 200,000 rows instead of 20,000      exact  join and sort (two questions per filter)
list written out per review:   table (a)   column, column_near (b)   id, id_near (c)   bits (b2)   runs (d)
list kept per movie, codes stored once with the reviews:   child_bits (e) covering index on (movie, id)   movie_runs (f) one packed row per movie
no list at all, the condition written on the movie table (the 13 'movie:' filters only):   stock_where   HNSW, ef_search 200      movie_runs_where   the packed row per movie
usage: time_designs.py DIR QUESTIONS.npy OUT.npz [run|explain|joins]      QUESTIONS rows: filter, inside, question, allowed reviews, tenth best allowed score"""
import sys, re, time, numpy as np, psycopg
D, QF, OUT = sys.argv[1:4]; MODE = sys.argv[4] if len(sys.argv) > 4 else 'run'; z = np.load(D + '/codes12.npz'); codes, CB = z['codes'], z['books']
V = np.load(D + '/reviews.npy', mmap_mode='r'); H = np.load(D + '/questions.npy'); M = np.load(D + '/masks.npy', mmap_mode='r'); Q = np.load(QF); N = len(V); dim = V.shape[1]
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=more', autocommit=True)
c.execute("SET max_parallel_workers_per_gather = 0; SET jit = off; SET work_mem = '64MB'; SET random_page_cost = 1.1; SET plan_cache_mode = force_custom_plan; SET hnsw.iterative_scan = relaxed_order; SET hnsw.scan_mem_multiplier = 4")
TAB = ['lists', 'reviews', 'rcode', 'acl_int', 'acl_code', 'acl_uid', 'acl_bit', 'acl_runs', 'child_bit', 'movie_runs', 'movies']
bad = [r for r in c.execute('SELECT relname, relallvisible, relpages FROM pg_class WHERE relname = ANY(%s)', (TAB,)).fetchall() if r[1] < .995 * r[2]]
if bad: sys.exit(f'not vacuumed, index-only scans would read the table: {bad}')
for t in ('reviews', 'reviews_pkey', 'reviews_uid', 'reviews_movie', 'reviews_hnsw', 'lists', 'lists_pkey', 'rcode', 'rcode_by_row', 'acl_int_pkey', 'acl_code_key', 'acl_uid_pkey', 'acl_bit_key', 'acl_runs', 'acl_runs_pkey', 'child_bit_key', 'movie_runs', 'movie_runs_pkey', 'movies', 'movies_pkey'): c.execute('SELECT pg_prewarm(%s)', (t,))
cnt = np.array([np.bincount(codes[np.flatnonzero(m), 0], minlength=256) for m in M]); CAP = 50000
LO = [f'{b:02x}000000-0000-0000-0000-000000000000' for b in range(256)]; HI = LO[1:] + ['ffffffff-ffff-ffff-ffff-ffffffffffff']
QV = f'%(q)s::halfvec({dim})'; QB = f'binary_quantize({QV})::bit({dim})'; QC = f'substring(bit_send({QB}) FROM 5)'; HT = f'hamtop(ids, codes, {QC}, 300, NULL, NULL, NULL, NULL, NULL)'
top = lambda inner, key='id': f'SELECT d.id FROM ({inner} LIMIT 300) y JOIN reviews d ON d.{key} = y.doc_id ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'
near = lambda t, k, cols: f'SELECT x.doc_id FROM unnest(%(lo)s::uuid[], %(hi)s::uuid[]) r(lo, hi), LATERAL (SELECT {cols} FROM {t} WHERE principal = %(p)s AND {k} >= r.lo AND {k} < r.hi) x ORDER BY id_similarity(x.k, %(t)s) DESC'
SQL = {
 'stock40': f'SELECT d.id FROM reviews d WHERE d.movie IN (SELECT movie FROM lists WHERE principal = %(p)s) ORDER BY d.emb <=> {QV} LIMIT 10', 'stock200': None, 'stock_deep': None,
 'table': top('SELECT x.doc_id FROM acl_int x JOIN rcode k ON k.id = x.doc_id WHERE x.principal = %(p)s ORDER BY id_similarity(k.code, %(t)s) DESC'),
 'column': top('SELECT doc_id FROM acl_code WHERE principal = %(p)s ORDER BY id_similarity(code, %(t)s) DESC'), 'column_near': top(near('acl_code', 'code', 'doc_id, code AS k')),
 'id': top('SELECT doc_id FROM acl_uid WHERE principal = %(p)s ORDER BY id_similarity(doc_id, %(t)s) DESC', 'uid'), 'id_near': top(near('acl_uid', 'doc_id', 'doc_id, doc_id AS k'), 'uid'),
 'bits': top(f'SELECT doc_id FROM acl_bit WHERE principal = %(p)s ORDER BY code <~> {QB}'),
 'runs': f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT} FROM acl_runs WHERE principal = %(p)s)::int[]) AND EXISTS (SELECT 1 FROM lists x WHERE x.principal = %(p)s AND x.movie = d.movie) ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10',
 'child_bits': top(f'SELECT b.id AS doc_id FROM lists l JOIN child_bit b ON b.movie = l.movie WHERE l.principal = %(p)s ORDER BY b.code <~> {QB}'),
 'movie_runs': f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT} FROM lists l JOIN movie_runs m ON m.movie = l.movie WHERE l.principal = %(p)s)::int[]) ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'}
SQL['stock200'] = SQL['stock_deep'] = SQL['stock40']; 
WHERE = {'genre War': "m.genre = 'War'", 'genre Sport': "m.genre = 'Sport'", 'genre Music': "m.genre = 'Music'", 'genre Western': "m.genre = 'Western'", 'genre Horror, 1990s': "m.genre = 'Horror' AND m.year >= 1990 AND m.year < 2000",
 'over 257,000 votes': 'm.votes >= 257000', 'rating 9 or more': 'm.rating >= 9', 'before 1950': 'm.year < 1950', 'genre Horror': "m.genre = 'Horror'", 'genre Crime': "m.genre = 'Crime'", 'genre Drama': "m.genre = 'Drama'",
 '2012 or later': 'm.year >= 2012', 'Comedy, Action or Drama': "m.genre IN ('Comedy', 'Action', 'Drama')"}
PRED = {f: WHERE[x[7:]] for f, x in enumerate(np.load(D + '/lists.npz')['names']) if x.startswith('movie: ')}
SQL['stock_where'] = f'SELECT d.id FROM reviews d JOIN movies m ON m.movie = d.movie WHERE @ ORDER BY d.emb <=> {QV} LIMIT 10'
SQL['movie_runs_where'] = f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT} FROM movies m JOIN movie_runs r ON r.movie = m.movie WHERE @)::int[]) ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'
for f, w in PRED.items(): assert c.execute(f'SELECT count(*) FROM reviews d JOIN movies m ON m.movie = d.movie WHERE {w}').fetchone()[0] == int(M[f].sum()), f'the condition and the list disagree: {w}'
ARMS = list(SQL); EX = f'SELECT d.id FROM lists l JOIN reviews d ON d.movie = l.movie WHERE l.principal = %(p)s ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'
CODE12 = {'table', 'column', 'column_near', 'id', 'id_near'}
def args(f, qid):
    q = H[qid]; t0 = time.perf_counter(); T = (CB @ q).astype(np.float32); o = np.argsort(-T[0]); ch = np.sort(o[:int(np.searchsorted(np.cumsum(cnt[f][o]), CAP)) + 1])
    a = {'p': int(f), 't': T.tobytes(), 'lo': [LO[b] for b in ch], 'hi': [HI[b] for b in ch]}; tm = (time.perf_counter() - t0) * 1e3; a['q'] = '[' + ','.join(f'{x:.7g}' for x in q) + ']'; return a, tm
def pick(k, A): return k[:-5] if k.endswith('_near') and A <= CAP else k
OFF = {'table': ('hashjoin',)}      # as in the arXiv run: the planner's hash join was slower at every list size tried
def go(k, a, A, off=None):
    s = EX if k == 'exact' else SQL[pick(k, A)].replace('@', PRED.get(a['p'], '')); off = OFF.get(k, ()) if off is None else off
    if k.startswith('stock'): c.execute(f"SET hnsw.ef_search = {40 if k == 'stock40' else 200}; SET hnsw.max_scan_tuples = {200000 if k == 'stock_deep' else 20000}")
    for x in off: c.execute(f'SET enable_{x} = off')
    t = time.perf_counter(); g = [x[0] for x in c.execute(s, a).fetchall()]; ms = (time.perf_counter() - t) * 1e3
    for x in off: c.execute(f'SET enable_{x} = on')
    return ms, g
def grade(g, qid, t10):
    if not g: return 0., 0., 0
    x = np.array(V[np.sort(g)]).astype(np.float16).astype(np.float32); s = (x / np.linalg.norm(x, axis=1, keepdims=True)) @ H[qid]; return float((s >= t10 - 1e-6).sum() / 10), float((s >= 1 - 1.0404 * (1 - t10)).sum() / 10), len(g)
A = M.sum(1)
if MODE == 'explain':
    for want in (11000, 151518, 1409284):
        f = int(np.argmin(np.abs(A - want))); a, _ = args(f, int(Q[Q[:, 0] == f][0, 2])); print(f'--- list of {int(A[f])} reviews')
        for k in ARMS + ['exact']:
            if pick(k, A[f]) != k or (k.endswith('_where') and f not in PRED): continue
            go(k, a, A[f]); [c.execute(f'SET enable_{x} = off') for x in OFF.get(k, ())]; p = [x[0] for x in c.execute('EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) ' + (SQL.get(k) or EX).replace('@', PRED.get(f, '')), a).fetchall()]; [c.execute(f'SET enable_{x} = on') for x in OFF.get(k, ())]
            print(f'{k:12s} {p[-1].split(":")[1].strip():>12s} | ' + ' / '.join(re.sub(r'\(actual rows=(\S+) loops=(\S+)\)', r'[\1x\2]', re.sub(r'^->  ', '', x.strip())).replace('Index Only Scan using', 'IOS').replace('Index Scan using', 'IS') for x in p if 'actual' in x and re.search('Scan|Loop|Join', x))[:300])
    sys.exit()
if MODE == 'joins':      # the best join method for the designs that join two tables, so that none is handicapped by a bad plan
    for want in (2029, 14877, 63559, 151518, 707696, 1409284):
        f = int(np.argmin(np.abs(A - want))); q = Q[Q[:, 0] == f]; print(int(A[f]), '|', ' | '.join(f'{k} {nm} {np.median([go(k, args(f, int(q[j, 2]))[0], A[f], off)[0] for j in (0, 1, 2)]):.1f}' for k in ('table', 'child_bits', 'movie_runs', 'runs') for nm, off in (('planner', ()), ('no hash', ('hashjoin',)), ('no hash, merge', ('hashjoin', 'mergejoin')), ('no loop', ('nestloop',)))), flush=True)
    sys.exit()
t0 = time.time(); order = np.random.default_rng(5); rows = []; ex = []
for r in Q[order.permutation(len(Q))[:15]]: a, _ = args(int(r[0]), int(r[2])); [go(k, a, r[3]) for k in ARMS if not k.endswith('_where') or int(r[0]) in PRED]
print('warm', round(time.time() - t0), 's', flush=True)
for i, r in enumerate(Q):
    f, qid = int(r[0]), int(r[2]); a, tm = args(f, qid); d = {}
    for k in order.permutation(ARMS):
        if (k == 'table' and i % 5) or (k.endswith('_where') and f not in PRED): d[k] = (np.nan,) * 4; continue     # its time depends on the list, not the question
        ms, g = go(k, a, r[3]); d[k] = (ms + (tm if k in CODE12 else 0), *grade(g, qid, r[4]))
    rows.append([f, r[1], qid, r[3]] + [v for k in ARMS for v in d[k]])
    if i % 100 == 99: print(i + 1, round(time.time() - t0), 's', flush=True)
for f in range(len(M)):
    for j, r in enumerate(Q[Q[:, 0] == f][[0, -1]]): ms, g = go('exact', args(f, int(r[2]))[0], r[3]); ex.append([f, r[3], j, ms, *grade(g, int(r[2]), r[4])])
np.savez_compressed(OUT, rows=np.array(rows), exact=np.array(ex), arms=ARMS); print('done', round(time.time() - t0), 's')
