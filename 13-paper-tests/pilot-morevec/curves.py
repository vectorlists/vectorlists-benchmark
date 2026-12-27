"""What it costs to come closer to the exact ten.  Settings are varied on the pilot's own questions, so these rows are tuning data, not a test.
stock: HNSW with ef_search 100 to 1000, relaxed iterative scan, up to 200,000 rows scanned;  runs (d) and movie_runs (f): 300 to 2,000 rows fetched.       usage: curves.py DIR QUESTIONS.npy OUT.npz"""
import sys, time, numpy as np, psycopg
D, QF, OUT = sys.argv[1:4]; V = np.load(D + '/reviews.npy', mmap_mode='r'); H = np.load(D + '/questions.npy'); Q = np.load(QF); N = len(V); c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=more', autocommit=True)
c.execute("SET max_parallel_workers_per_gather = 0; SET jit = off; SET work_mem = '64MB'; SET random_page_cost = 1.1; SET plan_cache_mode = force_custom_plan; SET hnsw.iterative_scan = relaxed_order; SET hnsw.scan_mem_multiplier = 8; SET hnsw.max_scan_tuples = 200000")
QV = '%(q)s::halfvec(768)'; HT = lambda r: f'hamtop(ids, codes, substring(bit_send(binary_quantize({QV})::bit(768)) FROM 5), {r}, NULL, NULL, NULL, NULL, NULL)'; tail = f'ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'
A = {f'stock {e}': (e, f'SELECT d.id FROM reviews d WHERE d.movie IN (SELECT movie FROM lists WHERE principal = %(p)s) ORDER BY d.emb <=> {QV} LIMIT 10') for e in (100, 200, 400, 1000)}
A |= {f'runs {r}': (0, f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT(r)} FROM acl_runs WHERE principal = %(p)s)::int[]) AND EXISTS (SELECT 1 FROM lists x WHERE x.principal = %(p)s AND x.movie = d.movie) {tail}') for r in (300, 600, 1000, 2000)}
A |= {f'movie_runs {r}': (0, f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT(r)} FROM lists l JOIN movie_runs m ON m.movie = l.movie WHERE l.principal = %(p)s)::int[]) {tail}') for r in (300, 1000)}
def grade(g, q, t):
    if not g: return 0., 0., 0
    x = np.array(V[np.sort(g)]).astype(np.float16).astype(np.float32); s = (x / np.linalg.norm(x, axis=1, keepdims=True)) @ q; return float((s >= t - 1e-6).sum() / 10), float((s >= 1 - 1.0404 * (1 - t)).sum() / 10), len(g)
rng = np.random.default_rng(6); K = list(A); rows = []; t0 = time.time()
for t in ('reviews', 'reviews_pkey', 'reviews_hnsw', 'reviews_movie', 'lists', 'lists_pkey', 'acl_runs', 'acl_runs_pkey', 'movie_runs', 'movie_runs_pkey'): c.execute('SELECT pg_prewarm(%s)', (t,))
for r in Q[rng.permutation(len(Q))[:int(sys.argv[4]) if len(sys.argv) > 4 else len(Q)]]:
    q = H[int(r[2])]; a = {'p': int(r[0]), 'q': '[' + ','.join(f'{x:.7g}' for x in q) + ']'}; o = {}
    for k in rng.permutation(K):
        if A[k][0]: c.execute(f'SET hnsw.ef_search = {A[k][0]}')
        t = time.perf_counter(); g = [x[0] for x in c.execute(A[k][1], a).fetchall()]; o[k] = ((time.perf_counter() - t) * 1e3, *grade(g, q, r[4]))
    rows.append([r[0], r[1], r[2], r[3]] + [v for k in K for v in o[k]])
R = np.array(rows); np.savez_compressed(OUT, rows=R, arms=K); f = R[:, 0]; big = R[:, 3] > 300000; print(len(R), 'questions', round(time.time() - t0), 's'); T = {k: R[:, 4 + 4 * i:8 + 4 * i] for i, k in enumerate(K)}
for r in (300, 600, 1000, 2000): T[f'runs {r}, HNSW 400 above 300,000'] = np.where(big[:, None], T['stock 400'], T[f'runs {r}'])
for k, d in T.items(): e = [d[f == g, 1].mean() for g in np.unique(f)]; print(f'{k:34s} mean {d[:, 0].mean():6.1f} ms, 95th {np.percentile(d[:, 0], 95):6.1f} | exact {d[:, 1].mean():.3f}, lists at 0.95 or more {sum(x >= .95 - 1e-9 for x in e):2d} of {len(e)}, lowest list {min(e):.3f} | within 2% {d[:, 2].mean():.4f}, short {int((d[:, 3] < 10).sum())}')
