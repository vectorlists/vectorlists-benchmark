"""Time the packed lists read by group, on the tuning questions, at several read budgets.

A list with more members than the budget is read group by group, nearest group first (by the group centre), until the budget is met.
Smaller lists are read whole from the plain packed lists.  The group order is worked out here in numpy and sent as an array;
its own cost is timed apart.  Each answer is scored against the exact ten.

    python try_groups.py arxiv <data folder> <groups.npz> <out.npz> BUDGET:RERANK ...
"""
import sys, time, numpy as np, psycopg
T, D, G, out = sys.argv[1:5]; arms = [tuple(map(int, a.split(':'))) for a in sys.argv[5:]]
V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy'); z = np.load(G); C, CNT = z['centres'], z['counts']
N = len(V); VT = 'vector(384)'
con = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres', autocommit=True); cur = con.cursor()
for s in ("max_parallel_workers_per_gather = 0", "jit = off", "work_mem = '64MB'", "random_page_cost = 1.1", "plan_cache_mode = force_custom_plan", "paradedb.enable_custom_scan = off"): cur.execute('SET ' + s)
LIVE = 'EXISTS (SELECT 1 FROM acl_int x WHERE x.principal = %(p)s AND x.doc_id = d.id)'
PREP = "(SELECT packedlists.prepare(%(q)s::" + VT + "::real[], x.centre, 1) FROM packedlists.indexes x WHERE x.name = 'arxiv_acl')"
GROUPED = f"SELECT d.id FROM arxiv d WHERE d.id = ANY((SELECT packedlists.top_int4(r.ids, r.codes, r.corr, {PREP}, %(r)s) FROM g_runs r WHERE r.key = %(p)s AND r.grp = ANY(%(g)s::int[]))::int[]) AND {LIVE} ORDER BY (d.emb <=> %(q)s::{VT}) + 0 LIMIT 10"
WHOLE = f"SELECT d.id FROM arxiv d WHERE d.id = ANY((SELECT packedlists.top_int4(r.ids, r.codes, r.corr, {PREP}, %(r)s) FROM packedlists.arxiv_acl_runs r WHERE r.key = %(p)s)::int[]) AND {LIVE} ORDER BY (d.emb <=> %(q)s::{VT}) + 0 LIMIT 10"
txt = lambda v: '[' + ','.join(f'{x:.7g}' for x in v) + ']'
def pick(f, q, budget):
    t = time.perf_counter(); s = C @ q; o = np.argsort(-s); c = CNT[f][o]; k = np.searchsorted(np.cumsum(c), budget) + 1; g = o[:k][c[:k] > 0]
    return g.tolist(), (time.perf_counter() - t) * 1e3
ms = np.zeros((len(arms), len(A))); found = np.zeros_like(ms); groups = np.zeros_like(ms); rank_ms = np.zeros_like(ms)
for rep in range(2):
    for i, a in enumerate(A):
        f, q = int(a[0]), H[int(a[2])]
        for j in (range(len(arms)) if i % 2 == 0 else reversed(range(len(arms)))):
            b, r = arms[j]
            if a[3] > b: g, rank_ms[j, i] = pick(f, q, b); sql, arg = GROUPED, {'p': f, 'q': txt(q), 'r': r, 'g': g}; groups[j, i] = len(g)
            else: sql, arg = WHOLE, {'p': f, 'q': txt(q), 'r': r}; groups[j, i] = 0
            t = time.perf_counter(); cur.execute(sql, arg, prepare=True); ids = [x[0] for x in cur.fetchall()]; ms[j, i] = (time.perf_counter() - t) * 1e3     # second pass is kept
            X = np.array(V[ids], 'f4'); found[j, i] = (X @ q >= a[4] - 1e-6).sum() / min(10, a[3])
np.savez(out, arms=np.array(arms), ms=ms, found=found, groups=groups, rank_ms=rank_ms, asked=A)
share = A[:, 3] / N; bands = ((0, .01), (.01, .1), (.1, .3), (.3, 2))
print(f'{T}: {len(A)} questions; mean ms (share of the exact ten found) by share of rows in the list; groups read; numpy ranking ms')
print(f'{"budget:rerank":14s} {"all":>14s} ' + ' '.join(f'{f"{lo:.0%}-{min(hi,1):.0%}":>14s}' for lo, hi in bands) + '   groups   rank')
for j, (b, r) in enumerate(arms):
    print(f'{b:>7d}:{r:<6d} {ms[j].mean():6.2f} ({found[j].mean():.3f}) ' + ' '.join(f'{ms[j][(share >= lo) & (share < hi)].mean():6.2f} ({found[j][(share >= lo) & (share < hi)].mean():.3f})' for lo, hi in bands) + f'   {groups[j][groups[j] > 0].mean():6.0f}   {rank_ms[j][groups[j] > 0].mean():.3f}')
