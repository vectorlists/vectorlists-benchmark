"""Where should a short code of each row's vector live when the filter is a permission list in its own table?  One server, one session, one question at a time.
table  (a) in its own table, looked up by row id, as in Guenther et al. 2019   12-byte code      column (b) in a column of the permission table   12-byte code
id     (c) inside the row's id   12-byte code                                  bits   (b2) 1-bit code in a column, stock pgvector only   48-byte code
runs   (d) packed runs of 1-bit codes per principal, candidates re-checked against the live list   48-byte code
stock40, stock200  pgvector HNSW with the permission table as a semi-join, relaxed iterative scan       exact  join and sort (two questions per filter)
*_near reads only the nearest first-level clusters, about 50,000 entries of the principal's list.  Every design fetches the best 300 rows by code and sorts them by true distance.
usage: pg_four_designs.py SIMDIR CODES.npz QUESTIONS.npy OUT.npz [run|explain]      QUESTIONS rows: filter, side, question, allowed rows, tenth best allowed score"""
import sys, re, time, numpy as np, psycopg
SIM, CO, QF, OUT = sys.argv[1:5]; MODE = sys.argv[5] if len(sys.argv) > 5 else 'run'; z = np.load(CO); codes, CB = z['codes'], z['books']; V = np.load(SIM + '/V.npy', mmap_mode='r'); H = np.load(SIM + '/H.npy'); M = np.load(SIM + '/M.npy', mmap_mode='r'); Q = np.load(QF)
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres', autocommit=True)
c.execute("SET max_parallel_workers_per_gather = 0; SET jit = off; SET work_mem = '64MB'; SET random_page_cost = 1.1; SET plan_cache_mode = force_custom_plan; SET hnsw.iterative_scan = relaxed_order")
bad = [r for r in c.execute("SELECT relname, relallvisible, relpages FROM pg_class WHERE relname IN ('acl','acl_code','acl_int','acl_bit','acl_runs','idmap','arxiv','docs')").fetchall() if r[1] < .995 * r[2]]
if bad: sys.exit(f'not vacuumed, index-only scans would read the table: {bad}')
for t in ('docs', 'docs_pkey', 'arxiv', 'arxiv_id', 'arxiv_hnsw', 'acl_int', 'acl_int_pkey', 'acl_pkey', 'acl_code_key', 'acl_bit_key', 'acl_runs', 'acl_runs_pkey', 'idmap', 'idmap_by_row', 'idmap_by_cluster'): c.execute('SELECT pg_prewarm(%s)', (t,))     # all in shared buffers (8 GB)
cnt = np.array([np.bincount(codes[np.flatnonzero(m), 0], minlength=256) for m in M]); CAP = 50000
LO = [f'{b:02x}000000-0000-0000-0000-000000000000' for b in range(256)]; HI = LO[1:] + ['ffffffff-ffff-ffff-ffff-ffffffffffff']
top = lambda inner, d='arxiv', dk='id', out='id': f"SELECT d.{out} FROM ({inner} LIMIT 300) y JOIN {d} d ON d.{dk} = y.doc_id ORDER BY (d.emb <=> %(q)s::vector) + 0 LIMIT 10"
rng = lambda t, k, cols: f"unnest(%(lo)s::uuid[], %(hi)s::uuid[]) r(lo, hi), LATERAL (SELECT {cols} FROM {t} WHERE %s{k} >= r.lo AND {k} < r.hi) x"
P = 'principal = %(p)s AND '
SQL = {
 'table': top("SELECT x.doc_id FROM acl_int x JOIN idmap k ON k.old_id = x.doc_id WHERE x.principal = %(p)s ORDER BY id_similarity(k.id, %(t)s) DESC"),
 'table_near': top("SELECT a.doc_id FROM " + rng('idmap', 'id', 'old_id, id AS k').replace('%s{', '{').replace('WHERE %s', 'WHERE ') + " JOIN acl_int a ON a.principal = %(p)s AND a.doc_id = x.old_id ORDER BY id_similarity(x.k, %(t)s) DESC"),
 'column': top("SELECT doc_id FROM acl_code WHERE principal = %(p)s ORDER BY id_similarity(code, %(t)s) DESC"),
 'column_near': top("SELECT x.doc_id FROM " + rng('acl_code', 'code', 'doc_id, code AS k').replace('WHERE %s', 'WHERE ' + P) + " ORDER BY id_similarity(x.k, %(t)s) DESC"),
 'id': top("SELECT doc_id FROM acl WHERE principal = %(p)s ORDER BY id_similarity(doc_id, %(t)s) DESC", 'docs', 'id', 'old_id'),
 'id_near': top("SELECT x.doc_id FROM " + rng('acl', 'doc_id', 'doc_id').replace('WHERE %s', 'WHERE ' + P) + " ORDER BY id_similarity(x.doc_id, %(t)s) DESC", 'docs', 'id', 'old_id'),
 'bits': top("SELECT doc_id FROM acl_bit WHERE principal = %(p)s ORDER BY code <~> binary_quantize(%(q)s::vector)::bit(384)"),
 'runs': "SELECT d.id FROM arxiv d WHERE d.id = ANY((SELECT hamtop(ids, codes, substring(bit_send(binary_quantize(%(q)s::vector)) FROM 5), 300, NULL, NULL, NULL, NULL, NULL) FROM acl_runs WHERE principal = %(p)s)::int[]) AND EXISTS (SELECT 1 FROM acl_int x WHERE x.principal = %(p)s AND x.doc_id = d.id) ORDER BY (d.emb <=> %(q)s::vector) + 0 LIMIT 10",
 'stock40': "SELECT d.id FROM arxiv d WHERE d.id IN (SELECT doc_id FROM acl_int WHERE principal = %(p)s) ORDER BY d.emb <=> %(q)s::vector LIMIT 10"}
SQL['stock200'] = SQL['stock40']; ARMS = list(SQL); EX = "SELECT d.id FROM acl_int x JOIN arxiv d ON d.id = x.doc_id WHERE x.principal = %(p)s ORDER BY (d.emb <=> %(q)s::vector) + 0 LIMIT 10"
CODE12 = {'table', 'table_near', 'column', 'column_near', 'id', 'id_near'}
def args(f, qid):
    q = H[qid].astype(np.float32); t0 = time.perf_counter(); T = (CB @ q).astype(np.float32); o = np.argsort(-T[0]); ch = np.sort(o[:int(np.searchsorted(np.cumsum(cnt[f][o]), CAP)) + 1])
    a = {'p': int(f), 't': T.tobytes(), 'lo': [LO[b] for b in ch], 'hi': [HI[b] for b in ch]}; tm = (time.perf_counter() - t0) * 1e3; a['q'] = '[' + ','.join(f'{x:.7g}' for x in q) + ']'; return a, tm
def pick(k, A): return k[:-5] if k.endswith('_near') and A <= CAP else k
def go(k, a, A):
    s = SQL[pick(k, A)] if k != 'exact' else EX
    if k.startswith('stock'): c.execute(f'SET hnsw.ef_search = {k[5:]}')
    if k == 'table': c.execute('SET enable_hashjoin = off')     # a merge or nested-loop join was faster than the planner's hash join at all six list sizes tried
    t = time.perf_counter(); g = [x[0] for x in c.execute(s, a).fetchall()]; ms = (time.perf_counter() - t) * 1e3
    if k == 'table': c.execute('SET enable_hashjoin = on')
    return ms, g
def grade(g, qid, t10): s = V[np.sort(g)] @ H[qid] if len(g) else np.zeros(0); return float((s >= t10 - 1e-6).sum() / 10), float((s >= 1 - 1.0404 * (1 - t10)).sum() / 10), len(g)
if MODE == 'explain':
    A = M.sum(1)
    for want in (12000, 190000, 888395):
        f = int(np.argmin(np.abs(A - want))); a, _ = args(f, int(Q[Q[:, 0] == f][0, 2])); print(f'--- list of {int(A[f])}')
        for k in ARMS + ['exact']:
            if pick(k, A[f]) != k: continue
            go(k, a, A[f]); p = [x[0] for x in c.execute('EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) ' + (SQL.get(k) or EX), a).fetchall()]
            print(f'{k:12s} {p[-1].split(":")[1].strip():>12s} | ' + ' / '.join(re.sub(r'\(actual rows=(\S+) loops=(\S+)\)', r'[\1x\2]', re.sub(r'^->  ', '', x.strip())).replace('Index Only Scan using', 'IOS').replace('Index Scan using', 'IS') for x in p if 'actual' in x and re.search('Scan|Loop|Join', x))[:330])
    sys.exit()
t0 = time.time(); order = np.random.default_rng(5); rows = []; ex = []
for r in Q[order.permutation(len(Q))[:20]]:
    a, _ = args(int(r[0]), int(r[2])); [go(k, a, r[3]) for k in ARMS]
print('warm', round(time.time() - t0), 's', flush=True)
for i, r in enumerate(Q):
    f, qid = int(r[0]), int(r[2]); a, tm = args(f, qid); d = {}
    for k in order.permutation(ARMS):
        if k.startswith('table') and i % 5: d[k] = (np.nan,) * 4; continue     # their time depends on the list, not the question
        ms, g = go(k, a, r[3]); d[k] = (ms + (tm if k in CODE12 else 0), *grade(g, qid, r[4]))
    rows.append([f, r[1], qid, r[3]] + [v for k in ARMS for v in d[k]])
    if i % 200 == 199: print(i + 1, round(time.time() - t0), 's', flush=True)
for f in range(len(M)):
    for j, r in enumerate(Q[Q[:, 0] == f][[0, -1]]): ms, g = go('exact', args(f, int(r[2]))[0], r[3]); ex.append([f, r[3], j, ms, *grade(g, int(r[2]), r[4])])
np.savez(OUT, rows=np.array(rows), exact=np.array(ex), arms=ARMS); print('done', round(time.time() - t0), 's')
