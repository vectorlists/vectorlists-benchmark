"""try_pick3.py: as try_pick2.py, with two options per arm.  PICK: r = pick_ranges (super groups, then full centres; WIDE 4),
c = pick_coded (every group ranked by its centre's 1-bit code), s = search_list (the same choice, and the reading, in one C call), f = as t, the whole search in one C call (search_full); t = as s, with chunks of 96 that also hold each row's address: the exact ranking fetches rows by address, checks the id, and looks up by id any row that has moved.  CHECK: l = each candidate is checked against the list table,
c = only against the index's change table (removals since packing; empty here, as it is after upkeep).

As try_pick.py, with three changes to cut fixed costs: the question is sent once, in pgvector's binary format; the statement is
prepared once and run with a generic plan; and the chunks are read as ranges from pick_ranges() (two-step group choice:
super groups first, then the groups inside the nearest super groups until they hold WIDE times the budget; ranges GAP chunks
apart or closer are joined).

    python try_pick3.py <arxiv|reviews> <data folder> <out.npz> BUDGET:RERANK:GAP:PICK:CHECK ...
"""
import sys, os, time, struct, numpy as np, psycopg
from psycopg.adapt import Dumper
from psycopg.pq import Format
T, D, out = sys.argv[1:4]; arms = [(int(a.split(':')[0]), int(a.split(':')[1]), int(a.split(':')[2]), a.split(':')[3], a.split(':')[4]) + tuple(a.split(':')[5:6]) for a in sys.argv[4:]]   # optional 6th field: layout (tables pl2.<layout>_..., groups <layout>), default the data set's
V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy'); N = len(V)
KN = int(os.environ.get('K', 10))   # answers per question (scenario C); asked.npy column 4 must then hold the K-th exact similarity
def scored_rows(ids):
    # rows as scored by ../13-paper-tests/round-one/score.py: the reviews at half precision (as Postgres and Qdrant hold them), unit length
    X = np.array(V[ids], 'f4'); X = X.astype('f2').astype('f4') if T == 'reviews' else X; return X / np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-12)
db, rows, vcol, acl, kcol, rcol, dims, old, per = {'arxiv': ('postgres', 'arxiv', 'emb', 'acl_int', 'principal', 'doc_id', 384, 'arxiv_acl', 118),
       'reviews': ('more', 'reviews', 'emb', 'acl_int', 'principal', 'doc_id', 768, 'reviews_acl', 64)}[T]
con = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={db}', autocommit=True); cur = con.cursor()
for s in ("max_parallel_workers_per_gather = 0", "jit = off", "random_page_cost = 1.1", "plan_cache_mode = force_generic_plan", "paradedb.enable_custom_scan = off"): cur.execute('SET ' + s)
class VecDumper(Dumper):
    format = Format.BINARY
    oid = cur.execute("SELECT 'vector'::regtype::oid").fetchone()[0]
    def dump(self, v): return struct.pack('>HH', len(v), 0) + np.asarray(v, '>f4').tobytes()
con.adapters.register_dumper(np.ndarray, VecDumper); cur = con.cursor()
def make_sql(pick, check, L=None):
    L = L or T
    if pick[0] == 'f':
        # ...D: changes since packing read from the packed delta (build/delta.sh) instead of the change table
        CH = '_delta' if 'D' in pick else '_changes'; pick = pick.replace('D', '')
        V8 = 'V' in pick; pick = pick.replace('V', '')
        # f = as before; fE<x> = stop ranking at E = x (error scales); fA = chunks fetched by stored address; fAE<x> both
        # ...R<n>: rescore up to n candidate groups by exact centre score before choosing
        # ...P<f>: budget = max(BUDGET, f x the list's size): a fixed share of a large list, so that large lists read as many groups as smaller ones
        R = int(pick.split('R')[1].split('P')[0].split('S')[0]) if 'R' in pick else 0
        PF = float(pick.split('P')[1].split('S')[0]) if 'P' in pick else 0.0
        # ...S<m>: score the super groups first and estimate only the groups inside the nearest, until they hold m x the budget
        SM = float(pick.split('S')[1]) if 'S' in pick else 0.0
        BUD = f"greatest(%(b)s::int, (l.total * {PF})::int)" if PF else "%(b)s::int"
        E = float(pick.split('E')[1].split('R')[0].split('P')[0].split('S')[0]) if 'E' in pick else 0.0
        extra = ((f", {E}::float8, " + ("l.addrs" if 'A' in pick else "''::bytea") + (f", {R}" if ('R' in pick or 'S' in pick) else '') + (f", {SM}::float8" if 'S' in pick else '') + ((', 0' if not ('R' in pick or 'S' in pick) else '') + f", 'pl2.{L}_v8l'::regclass, 'pl2.{L}_v8l_pkey'::regclass" if V8 else '')) if pick != 'f' else '')   # V: the 8-bit copy of the small lists (build/v8lists.py)
        return f"""SELECT unnest(s.ids) FROM pl2.{L}_dir_t l CROSS JOIN LATERAL pl2.search_full('pl2.{L}_grouped_t'::regclass, 'pl2.{L}_grouped_t_pkey'::regclass, '{L}', 1, l.dir, %(p)s::int, %(q)b::real[],
     (SELECT pl2.prepare(%(q)b::real[], x.centre, 1) FROM packedlists.indexes x WHERE x.name = '{old}'), {BUD}, {PER_T}, %(g)s::int, %(r)s::int,
     '{rows}'::regclass, '{IDX}'::regclass, %(q)b{QCAST}, 'cosine_distance({QT}, {QT})'::regprocedure, {KN}, 'pl2.{L}{CH}'::regclass, 'pl2.{L}{CH}_pkey'::regclass, 'id', '{vcol}'{extra}) s
WHERE l.key = %(p)s::int"""
    if pick == 't':
        ck = f"NOT EXISTS (SELECT 1 FROM pl2.{T}_changes c WHERE c.key = %(p)s::int AND c.id = x.id AND c.op = '-')"
        return f"""WITH c AS MATERIALIZED (
  SELECT s.ids, s.tids FROM pl2.{T}_dir_t l CROSS JOIN LATERAL pl2.search_list_tids('pl2.{T}_grouped_t'::regclass, 'pl2.{T}_grouped_t_pkey'::regclass, '{T}', 1, l.dir, %(p)s::int, %(q)b::real[],
     (SELECT pl2.prepare(%(q)b::real[], x.centre, 1) FROM packedlists.indexes x WHERE x.name = '{old}'), %(b)s::int, 96, %(g)s::int, %(r)s::int) s WHERE l.key = %(p)s::int),
f AS MATERIALIZED (
  SELECT d.id, d.{vcol} <=> %(q)b AS dist FROM c CROSS JOIN LATERAL unnest(c.ids, c.tids) u(id, t) JOIN {rows} d ON d.ctid = u.t AND d.id = u.id)
SELECT x.id FROM (
  SELECT id, dist FROM f
  UNION ALL
  SELECT d.id, d.{vcol} <=> %(q)b FROM {rows} d WHERE d.id = ANY(ARRAY(SELECT unnest(c.ids) FROM c EXCEPT SELECT f.id FROM f))) x
WHERE {ck}
ORDER BY x.dist LIMIT 10"""
    if pick == 's':
        ck = (f"EXISTS (SELECT 1 FROM {acl} x WHERE x.{kcol} = %(p)s::int AND x.{rcol} = d.id)" if check == 'l' else
              f"NOT EXISTS (SELECT 1 FROM pl2.{T}_changes c WHERE c.key = %(p)s::int AND c.id = d.id AND c.op = '-')")
        return f"""SELECT d.id FROM {rows} d
WHERE d.id = ANY((SELECT pl2.search_list('pl2.{T}_grouped'::regclass, 'pl2.{T}_grouped_pkey'::regclass, '{T}', 1, l.dir, %(p)s::int, %(q)b::real[],
                   (SELECT pl2.prepare(%(q)b::real[], x.centre, 1) FROM packedlists.indexes x WHERE x.name = '{old}'), %(b)s::int, {per}, %(g)s::int, %(r)s::int)
                  FROM pl2.{T}_dir l WHERE l.key = %(p)s::int)::int[])
  AND {ck}
ORDER BY d.{vcol} <=> %(q)b LIMIT 10"""
    pk = (f"pl2.pick_ranges('{T}', 1, l.dir, %(q)b::real[], %(b)s::int, {per}, 4::real, %(g)s::int)" if pick == 'r' else
          f"pl2.pick_coded('{T}', 1, l.dir, %(q)b::real[], %(b)s::int, {per}, %(g)s::int)")
    ck = (f"EXISTS (SELECT 1 FROM {acl} x WHERE x.{kcol} = %(p)s::int AND x.{rcol} = d.id)" if check == 'l' else
          f"NOT EXISTS (SELECT 1 FROM pl2.{T}_changes c WHERE c.key = %(p)s::int AND c.id = d.id AND c.op = '-')")
    return f"""WITH rg AS MATERIALIZED (SELECT {pk} p FROM pl2.{T}_dir l WHERE l.key = %(p)s::int)
SELECT d.id FROM {rows} d
WHERE d.id = ANY((
    SELECT pl2.top_int4(r.ids, r.codes, (SELECT pl2.prepare(%(q)b::real[], x.centre, 1) FROM packedlists.indexes x WHERE x.name = '{old}'), %(r)s::int)
    FROM rg CROSS JOIN LATERAL generate_series(1, cardinality(rg.p) / 2) i
    CROSS JOIN LATERAL (SELECT r.ids, r.codes FROM pl2.{T}_grouped r WHERE r.key = %(p)s::int AND r.chunk BETWEEN rg.p[2 * i - 1] AND rg.p[2 * i] OFFSET 0) r)::int[])
  AND {ck}
ORDER BY d.{vcol} <=> %(q)b LIMIT 10"""
IDX = {'arxiv': 'arxiv_id', 'reviews': 'reviews_pkey'}[T]
QT = {'arxiv': 'vector', 'reviews': 'halfvec'}[T]; PER_T = {'arxiv': 96, 'reviews': 64}[T]; QCAST = '' if QT == 'vector' else '::halfvec'
SQLS = [make_sql(a[3], a[4], a[5] if len(a) > 5 else None) for a in arms]
ms = np.zeros((len(arms), len(A))); found = np.zeros_like(ms)
for rep in range(2):
    for i, a in enumerate(A):
        f, q = int(a[0]), H[int(a[2])]
        for j in (range(len(arms)) if i % 2 == 0 else reversed(range(len(arms)))):
            b, r, g = arms[j][:3]
            t = time.perf_counter(); cur.execute(SQLS[j], {'p': f, 'q': q, 'r': r, 'b': b, 'g': g}, prepare=True); ids = [x[0] for x in cur.fetchall()]; ms[j, i] = (time.perf_counter() - t) * 1e3
            X = scored_rows(ids); found[j, i] = (X @ q >= a[4] - 1e-6).sum() / min(KN, a[3])
np.savez(out, arms=np.array(arms), ms=ms, found=found, asked=A)
share = A[:, 3] / N; bands = ((0, .01), (.01, .1), (.1, .3), (.3, 2))
print(f'{T}: {len(A)} questions; mean ms (share of the exact ten found) by share of rows in the list')
print(f'{"budget:rerank:gap:pick:check":28s} {"all":>14s} ' + ' '.join(f'{f"{lo:.0%}-{min(hi,1):.0%}":>14s}' for lo, hi in bands))
for j, (b, r, g, pk, ck) in enumerate(arms):
    print(f'{b:>7d}:{r}:{g}:{pk}:{ck:<13s} {ms[j].mean():6.2f} ({found[j].mean():.3f}) ' + ' '.join(f'{ms[j][(share >= lo) & (share < hi)].mean():6.2f} ({found[j][(share >= lo) & (share < hi)].mean():.3f})' for lo, hi in bands))
