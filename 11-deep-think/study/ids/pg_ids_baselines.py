"""Baselines missing from pg_ids_time.py: same server, same questions, warm cache.
exact   join the permission list to the table and sort by distance, nothing materialised (the earlier form wrote whole vectors to temporary files).
        Its time depends on the filter, not the question: two questions per filter, under two planner settings.
ids     the code sits inside the id (acl).   column: ordinary integer ids, the same code in its own column of the permission table (acl_code).
        Same statement shape for both, so the only difference is where the code lives.  *_near reads only the nearest first-level clusters (about 50,000 entries).
usage: pg_ids_baselines.py SIMDIR CODES.npz OFFLINE.npy OUT.npz      (OFFLINE.npy gives the true tenth-best score of every question)"""
import sys, time, numpy as np, psycopg
SIM, CO, OFF, OUT = sys.argv[1:5]; z = np.load(CO); codes, CB = z['codes'], z['books']; V = np.load(SIM + '/V.npy', mmap_mode='r'); H = np.load(SIM + '/H.npy'); M = np.load(SIM + '/M.npy', mmap_mode='r'); Q = np.load(OFF)[:, :5]
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres', autocommit=True)
c.execute("SET max_parallel_workers_per_gather = 0; SET jit = off; SET work_mem = '64MB'; SET plan_cache_mode = force_custom_plan")
cnt = np.array([np.bincount(codes[np.flatnonzero(m), 0], minlength=256) for m in M]); CAP = 50000
LO = [f'{b:02x}000000-0000-0000-0000-000000000000' for b in range(256)]; HI = LO[1:] + ['ffffffff-ffff-ffff-ffff-ffffffffffff']
def full(t, key, d, dk, out): return f"SELECT d.{out} FROM (SELECT doc_id FROM {t} WHERE principal = %(p)s ORDER BY id_similarity({key}, %(t)s) DESC LIMIT 300) x JOIN {d} d ON d.{dk} = x.doc_id ORDER BY (d.emb <=> %(q)s::vector) + 0 LIMIT 10"
def near(t, key, d, dk, out): return f"SELECT d.{out} FROM (SELECT x.doc_id FROM unnest(%(lo)s::uuid[], %(hi)s::uuid[]) r(lo, hi), LATERAL (SELECT doc_id, {key} AS k FROM {t} WHERE principal = %(p)s AND {key} >= r.lo AND {key} < r.hi) x ORDER BY id_similarity(x.k, %(t)s) DESC LIMIT 300) y JOIN {d} d ON d.{dk} = y.doc_id ORDER BY (d.emb <=> %(q)s::vector) + 0 LIMIT 10"
I = ('acl', 'doc_id', 'docs', 'id', 'old_id'); C = ('acl_code', 'code', 'arxiv', 'id', 'id')
SQL = {'ids': full(*I), 'column': full(*C), 'ids_near': near(*I), 'column_near': near(*C)}; ARMS = list(SQL)
EX = "SELECT a.id FROM acl_int x JOIN arxiv a ON a.id = x.doc_id WHERE x.principal = %(p)s ORDER BY (a.emb <=> %(q)s::vector) + 0 LIMIT 10"
def args(f, qid):
    q = H[qid].astype(np.float32); t0 = time.perf_counter(); T = (CB @ q).astype(np.float32); o = np.argsort(-T[0]); ch = np.sort(o[:int(np.searchsorted(np.cumsum(cnt[f][o]), CAP)) + 1])
    a = {'p': int(f), 't': T.tobytes(), 'lo': [LO[b] for b in ch], 'hi': [HI[b] for b in ch]}; tm = (time.perf_counter() - t0) * 1e3; a['q'] = '[' + ','.join(f'{x:.7g}' for x in q) + ']'; return a, tm
def go(sql, a): t = time.perf_counter(); g = [x[0] for x in c.execute(sql, a).fetchall()]; return (time.perf_counter() - t) * 1e3, g
def grade(g, qid, t10): s = V[np.sort(g)] @ H[qid]; return float((s >= t10 - 1e-6).sum() / 10), float((s >= 1 - 1.0404 * (1 - t10)).sum() / 10)
bad = [r for r in c.execute("SELECT relname, relallvisible, relpages FROM pg_class WHERE relname IN ('acl','acl_code','acl_int')").fetchall() if r[1] < .999 * r[2]]
if bad: sys.exit(f'not vacuumed, index-only scans would read the table: {bad}')
t0 = time.time()
for r in Q[::7]:
    a, _ = args(int(r[0]), int(r[2])); [go(SQL[k], a) for k in ('ids', 'column')]
print('warm', round(time.time() - t0), 's', flush=True); rows = []
for i, r in enumerate(Q):
    f, qid, A = int(r[0]), int(r[2]), r[3]; a, tm = args(f, qid); d = {}
    for k in (ARMS if i % 2 else ARMS[::-1]):
        ms, g = go(SQL[k.split('_')[0] if A <= CAP else k], a); d[k] = (ms + tm, *grade(g, qid, r[4]), len(g))
    rows.append([f, r[1], qid, A] + [v for k in ARMS for v in d[k]])
rows = np.array(rows); print('codes timed', round(time.time() - t0), 's', flush=True); ex = []
for f in np.argsort(M.sum(1)):
    qs = Q[Q[:, 0] == f]; qs = qs[[0, -1]]
    for rpc in (4, 1.1):
        c.execute(f'SET random_page_cost = {rpc}')
        for j, r in enumerate(qs): ms, g = go(EX, {'p': int(f), 'q': args(int(f), int(r[2]))[0]['q']}); ex.append([f, r[3], rpc, j, ms, *grade(g, int(r[2]), r[4])])
ex = np.array(ex); np.savez(OUT, rows=rows, exact=ex, arms=ARMS); print('exact timed', round(time.time() - t0), 's')
best = {int(f): min(ex[(ex[:, 0] == f) & (ex[:, 2] == p) & (ex[:, 3] == 1), 4][0] for p in (4, 1.1)) for f in range(len(M))}; et = np.array([best[int(f)] for f in rows[:, 0]]); sel = rows[:, 3] / 1e6
print('exact join: ' + ' | '.join(f'A {int(M[f].sum())}: ' + ' '.join(f'{x:.0f}' for x in ex[ex[:, 0] == f, 4]) for f in np.argsort(M.sum(1))[::4]), '(cost 4 q1 q2, cost 1.1 q1 q2)'); print('exact join share of the true ten', ex[:, 5].mean())
print(f'{"class":22s} {"n":>5s} | exact join ms, p95 | ' + ' | '.join(f'{k} ms, p95, exact ten, within 2%' for k in ARMS))
for nm, k in [(f'{sn}, {lo:.0%}-{hi:.0%}', (rows[:, 1] == s) & (sel >= lo) & (sel < hi)) for s, sn in ((0, 'outside'), (1, 'inside')) for lo, hi in ((0, .02), (.02, .12), (.12, .3), (.3, 1.01))] + [('all', sel > 0)]:
    b = rows[k]; print(f'{nm:22s} {len(b):5d} | {et[k].mean():7.1f} {np.percentile(et[k], 95):7.1f} | ' + ' | '.join(f'{b[:, 4+4*j].mean():5.1f} {np.percentile(b[:, 4+4*j], 95):5.1f} {b[:, 5+4*j].mean():.3f} {b[:, 6+4*j].mean():.3f}' for j in range(4)))
print('short answers', [(k, int((rows[:, 7+4*j] < 10).sum())) for j, k in enumerate(ARMS)]); print('done')
