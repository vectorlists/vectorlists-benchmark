"""Time the grouped packed lists end to end, one SQL statement per question, on the tuning questions.

Every list is stored in group order (pl2.<t>_grouped) with a directory of (group, members) (pl2.<t>_dir).  In one statement:
pick() ranks the list's groups by their centres and returns the chunks of the nearest groups until BUDGET members are covered
(all chunks if the list is smaller), top_int4 scans them and keeps RERANK ids, and those rows are ranked exactly, keeping only
rows still in the list.  Each answer is scored against the exact ten; the second of two passes is kept.

    python try_pick.py <arxiv|reviews> <data folder> <out.npz> BUDGET:RERANK ...
"""
import sys, time, numpy as np, psycopg
T, D, out = sys.argv[1:4]; arms = [tuple(map(int, a.split(':'))) for a in sys.argv[4:]]
V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy'); N = len(V)
cfg = {'arxiv': ('postgres', 'arxiv', 'emb', 'acl_int', 'principal', 'doc_id', 384, 'arxiv_acl', 118),
       'reviews': ('more', 'reviews', 'emb', 'acl_int', 'principal', 'doc_id', 768, 'reviews_acl', 64)}[T]
db, rows, vcol, acl, kcol, rcol, dims, old, per = cfg
con = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={db}', autocommit=True); cur = con.cursor()
for s in ("max_parallel_workers_per_gather = 0", "jit = off", "random_page_cost = 1.1", "plan_cache_mode = force_custom_plan", "paradedb.enable_custom_scan = off"): cur.execute('SET ' + s)
VT = f'vector({dims})'
SQL = f"""SELECT d.id FROM {rows} d
WHERE d.id = ANY((SELECT pl2.top_int4(r.ids, r.codes, (SELECT pl2.prepare(%(q)s::{VT}::real[], x.centre, 1) FROM packedlists.indexes x WHERE x.name = '{old}'), %(r)s)
                  FROM pl2.{T}_grouped r
                  WHERE r.key = %(p)s AND r.chunk = ANY((SELECT pl2.pick('{T}', 1, l.dir, %(q)s::{VT}::real[], %(b)s, {per}) FROM pl2.{T}_dir l WHERE l.key = %(p)s)::int[]))::int[])
  AND EXISTS (SELECT 1 FROM {acl} x WHERE x.{kcol} = %(p)s AND x.{rcol} = d.id)
ORDER BY d.{vcol} <=> %(q)s::{VT} LIMIT 10"""
txt = lambda v: '[' + ','.join(f'{x:.7g}' for x in v) + ']'
ms = np.zeros((len(arms), len(A))); found = np.zeros_like(ms)
for rep in range(2):
    for i, a in enumerate(A):
        f, q = int(a[0]), H[int(a[2])]
        for j in (range(len(arms)) if i % 2 == 0 else reversed(range(len(arms)))):
            b, r = arms[j]
            t = time.perf_counter(); cur.execute(SQL, {'p': f, 'q': txt(q), 'r': r, 'b': b}, prepare=True); ids = [x[0] for x in cur.fetchall()]; ms[j, i] = (time.perf_counter() - t) * 1e3
            X = np.array(V[ids], 'f4'); found[j, i] = (X @ q >= a[4] - 1e-6).sum() / min(10, a[3])
np.savez(out, arms=np.array(arms), ms=ms, found=found, asked=A)
share = A[:, 3] / N; bands = ((0, .01), (.01, .1), (.1, .3), (.3, 2))
print(f'{T}: {len(A)} questions; mean ms (share of the exact ten found) by share of rows in the list')
print(f'{"budget:rerank":14s} {"all":>14s} ' + ' '.join(f'{f"{lo:.0%}-{min(hi,1):.0%}":>14s}' for lo, hi in bands))
for j, (b, r) in enumerate(arms):
    print(f'{b:>7d}:{r:<6d} {ms[j].mean():6.2f} ({found[j].mean():.3f}) ' + ' '.join(f'{ms[j][(share >= lo) & (share < hi)].mean():6.2f} ({found[j][(share >= lo) & (share < hi)].mean():.3f})' for lo, hi in bands))
