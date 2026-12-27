"""Waiting time and processor time per question, one client.  A server that spreads one search over several cores looks fast with one client but gains nothing under load, so both numbers are needed.
Processor time is read from /proc for the whole Qdrant server, or for the one Postgres process that serves this connection.  Each setting answers all questions in one block, after a warm-up block.
usage: cpu.py qdrant DIR QUESTIONS.npy PID  |  cpu.py pg DIR QUESTIONS.npy"""
import sys, os, time, numpy as np
MODE, D, QF = sys.argv[1:4]; Q = np.load(QF); H = np.load(D + '/questions.npy'); L = np.load(D + '/lists.npz')['movies']; big = Q[:, 3] > 300000; TICK = os.sysconf('SC_CLK_TCK')
def used(pid): x = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split(); return (int(x[11]) + int(x[12])) / TICK
def block(name, ask, pid):
    [ask(i) for i in range(0, len(Q), 3)]; c0, t0 = used(pid), time.perf_counter(); [ask(i) for i in range(len(Q))]; w, c = time.perf_counter() - t0, used(pid) - c0
    print(f'{name:48s} waiting {w / len(Q) * 1e3:6.2f} ms, processor time in the server {c / len(Q) * 1e3:6.2f} ms, cores in use {c / w:4.2f}', flush=True)
if MODE == 'qdrant':
    from qdrant_client import QdrantClient, models as m
    pid = int(sys.argv[4]); qc = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600); V = [H[int(r[2])].tolist() for r in Q]; ids = [np.flatnonzero(x).tolist() for x in L]
    c0 = used(pid); time.sleep(5); print(f'idle server: {(used(pid) - c0) / 5:.3f} cores')
    cond = {'copied': lambda f: m.FieldCondition(key='lists', match=m.MatchValue(value=f)), 'sent': lambda f: m.FieldCondition(key='movie', match=m.MatchAny(any=ids[f]))}
    for way, ef in (('copied', None), ('copied', 256), ('sent', None)):
        block(f'Qdrant, {way}' + (f', ef {ef}' if ef else ''), lambda i: qc.query_points('reviews', query=V[i], query_filter=m.Filter(must=[cond[way](int(Q[i, 0]))]), limit=10, with_payload=False, search_params=m.SearchParams(hnsw_ef=ef) if ef else None), pid)
else:
    import psycopg
    c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=more', autocommit=True); pid = c.info.backend_pid; T = ['[' + ','.join(f'{x:.7g}' for x in H[int(r[2])]) + ']' for r in Q]
    c.execute("SET max_parallel_workers_per_gather = 0; SET jit = off; SET work_mem = '64MB'; SET random_page_cost = 1.1; SET plan_cache_mode = force_custom_plan; SET hnsw.iterative_scan = relaxed_order; SET hnsw.scan_mem_multiplier = 8; SET hnsw.max_scan_tuples = 200000")
    for t in ('reviews', 'reviews_pkey', 'reviews_hnsw', 'reviews_movie', 'lists', 'lists_pkey', 'acl_runs', 'acl_runs_pkey', 'movie_runs', 'movie_runs_pkey'): c.execute('SELECT pg_prewarm(%s)', (t,))
    QV = '%(q)s::halfvec(768)'; HT = lambda r: f'hamtop(ids, codes, substring(bit_send(binary_quantize({QV})::bit(768)) FROM 5), {r}, NULL, NULL, NULL, NULL, NULL)'; tail = f'ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'
    hnsw = f'SELECT d.id FROM reviews d WHERE d.movie IN (SELECT movie FROM lists WHERE principal = %(p)s) ORDER BY d.emb <=> {QV} LIMIT 10'
    runs = lambda r: f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT(r)} FROM acl_runs WHERE principal = %(p)s)::int[]) AND EXISTS (SELECT 1 FROM lists x WHERE x.principal = %(p)s AND x.movie = d.movie) {tail}'
    per_movie = f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT(1000)} FROM lists l JOIN movie_runs m ON m.movie = l.movie WHERE l.principal = %(p)s)::int[]) {tail}'
    exact = f'SELECT d.id FROM lists l JOIN reviews d ON d.movie = l.movie WHERE l.principal = %(p)s {tail}'
    for name, ef, small, cut in (('Packed runs 600, HNSW 200 above 300,000', 200, runs(600), 300000), ('Packed runs 1000 to 800,000, HNSW 1000 above', 1000, runs(1000), 800000), ('Packed runs 1000 per movie to 100,000, HNSW 400', 400, per_movie, 100000), ('Stock: exact to 100,000, HNSW 400 above', 400, exact, 100000)):
        c.execute(f'SET hnsw.ef_search = {ef}'); block(name, lambda i: c.execute(small if Q[i, 3] <= cut else hnsw, {'p': int(Q[i, 0]), 'q': T[i]}).fetchall(), pid)
