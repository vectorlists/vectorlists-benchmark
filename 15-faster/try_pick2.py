"""As try_pick.py, with three changes to cut fixed costs: the question is sent once, in pgvector's binary format; the statement is
prepared once and run with a generic plan; and the chunks are read as ranges from pick_ranges() (two-step group choice:
super groups first, then the groups inside the nearest super groups until they hold WIDE times the budget; ranges GAP chunks
apart or closer are joined).

    python try_pick2.py <arxiv|reviews> <data folder> <out.npz> BUDGET:RERANK:WIDE:GAP ...
"""
import sys, time, struct, numpy as np, psycopg
from psycopg.adapt import Dumper
from psycopg.pq import Format
T, D, out = sys.argv[1:4]; arms = [tuple(float(x) for x in a.split(':')) for a in sys.argv[4:]]
V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy'); N = len(V)
db, rows, vcol, acl, kcol, rcol, dims, old, per = {'arxiv': ('postgres', 'arxiv', 'emb', 'acl_int', 'principal', 'doc_id', 384, 'arxiv_acl', 118),
       'reviews': ('more', 'reviews', 'emb', 'acl_int', 'principal', 'doc_id', 768, 'reviews_acl', 64)}[T]
con = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={db}', autocommit=True); cur = con.cursor()
for s in ("max_parallel_workers_per_gather = 0", "jit = off", "random_page_cost = 1.1", "plan_cache_mode = force_generic_plan", "paradedb.enable_custom_scan = off"): cur.execute('SET ' + s)
class VecDumper(Dumper):
    format = Format.BINARY
    oid = cur.execute("SELECT 'vector'::regtype::oid").fetchone()[0]
    def dump(self, v): return struct.pack('>HH', len(v), 0) + np.asarray(v, '>f4').tobytes()
con.adapters.register_dumper(np.ndarray, VecDumper); cur = con.cursor()
SQL = f"""WITH rg AS MATERIALIZED (SELECT pl2.pick_ranges('{T}', 1, l.dir, %(q)b::real[], %(b)s::int, {per}, %(w)s::real, %(g)s::int) p FROM pl2.{T}_dir l WHERE l.key = %(p)s::int)
SELECT d.id FROM {rows} d
WHERE d.id = ANY((
    SELECT pl2.top_int4(r.ids, r.codes, (SELECT pl2.prepare(%(q)b::real[], x.centre, 1) FROM packedlists.indexes x WHERE x.name = '{old}'), %(r)s::int)
    FROM rg CROSS JOIN LATERAL generate_series(1, cardinality(rg.p) / 2) i
    CROSS JOIN LATERAL (SELECT r.ids, r.codes FROM pl2.{T}_grouped r WHERE r.key = %(p)s::int AND r.chunk BETWEEN rg.p[2 * i - 1] AND rg.p[2 * i] OFFSET 0) r)::int[])
  AND EXISTS (SELECT 1 FROM {acl} x WHERE x.{kcol} = %(p)s::int AND x.{rcol} = d.id)
ORDER BY d.{vcol} <=> %(q)b LIMIT 10"""
ms = np.zeros((len(arms), len(A))); found = np.zeros_like(ms)
for rep in range(2):
    for i, a in enumerate(A):
        f, q = int(a[0]), H[int(a[2])]
        for j in (range(len(arms)) if i % 2 == 0 else reversed(range(len(arms)))):
            b, r, w, g = arms[j]
            t = time.perf_counter(); cur.execute(SQL, {'p': f, 'q': q, 'r': int(r), 'b': int(b), 'w': w, 'g': int(g)}, prepare=True); ids = [x[0] for x in cur.fetchall()]; ms[j, i] = (time.perf_counter() - t) * 1e3
            X = np.array(V[ids], 'f4'); found[j, i] = (X @ q >= a[4] - 1e-6).sum() / min(10, a[3])
np.savez(out, arms=np.array(arms), ms=ms, found=found, asked=A)
share = A[:, 3] / N; bands = ((0, .01), (.01, .1), (.1, .3), (.3, 2))
print(f'{T}: {len(A)} questions; mean ms (share of the exact ten found) by share of rows in the list')
print(f'{"budget:rerank:wide:gap":24s} {"all":>14s} ' + ' '.join(f'{f"{lo:.0%}-{min(hi,1):.0%}":>14s}' for lo, hi in bands))
for j, (b, r, w, g) in enumerate(arms):
    print(f'{int(b):>7d}:{int(r)}:{w:g}:{int(g):<9d} {ms[j].mean():6.2f} ({found[j].mean():.3f}) ' + ' '.join(f'{ms[j][(share >= lo) & (share < hi)].mean():6.2f} ({found[j][(share >= lo) & (share < hi)].mean():.3f})' for lo, hi in bands))
