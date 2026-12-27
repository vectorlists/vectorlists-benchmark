"""Qdrant and our packed lists timed in one run, question by question, on the same questions the engine comparison used
(13-paper-tests/others/engines.py, per=10, seed 3: up to 10 inside and 10 outside questions per list).

Each question is asked of every system in turn, in an order that alternates, after 20 s of unscored warm-up per system; two
passes, the second kept (the first is saved too). WARM_ASKED=<asked.npy> warms up on those questions instead.  Each answer is scored against the exact ten.  Qdrant: the list is copied
into each point ('who'), HNSW m 16, ef_construct 200, as loaded by engines.py.  Ours: as try_pick3.py.

    python paired.py <arxiv|reviews> <data folder> <out.npz> SYSTEM ...
    SYSTEM is qdrant:EF[:OPTIONS]  or  ours:BUDGET:RERANK:GAP:PICK:CHECK  (PICK s or t, see try_pick3.py)
    or  flat:RERANK  the whole list read, no groups: design O5 of round one
    or  oursext:BUDGET:POOL:MARGIN:INDEX  the public extension (../14-publishing/extension), its index of that name
    OPTIONS, joined by +: x<N> = search the quantized copy, fetch N times the answers and re-score them at full precision;
    n = quantized copy without re-scoring; acorn = its other way of walking the graph.  Without options a quantized copy,
    if there is one, is ignored.  COLL=<name> asks another collection than the data set's own (qdrant_tuned.sh).
"""
import sys, os, time, json, numpy as np
os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1'
T, D, out = sys.argv[1:4]; systems = sys.argv[4:]
ours_arms = [tuple(int(x) if x.isdigit() else x for x in s.split(':')[1:]) for s in systems if s.startswith('ours:')]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'try_pick3.py')).read()
argv = sys.argv; sys.argv = ['try_pick3.py', T, D, '/dev/null'] + [':'.join(map(str, a)) for a in ours_arms]
exec(src[src.index('import sys'):src.index('ms = np.zeros')]); sys.argv = argv
T, D, out = argv[1:4]   # the borrowed set-up code sets its own output path; until 25 Dec this line was missing and every run saved to /dev/null.npz
from qdrant_client import QdrantClient, models, grpc as qg
qc = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600)
g = np.random.default_rng(3); Q = A
Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:10] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]
def asker(spec):
    kind, *a = spec.split(':')
    if kind == 'qdrant':
        # The raw gRPC call: the high-level query_points() turns every result into a Python object, which added
        # 0.3-0.4 ms per question at 10 answers and 0.6-0.9 ms at 100 (results/client-cost.txt). Every run until
        # 25 Dec used query_points(), which favoured ours; this one is the fair, lean path (the same ids come back).
        ef = int(a[0]); opt = a[1].split('+') if len(a) > 1 else []
        qp = dict(ignore=True)
        for o in opt:
            if o[0] == 'x': qp = dict(ignore=False, rescore=True, oversampling=float(o[1:]))
            elif o == 'n': qp = dict(ignore=False, rescore=False)
            else: assert o == 'acorn', o
        sp = dict(hnsw_ef=ef, quantization=qg.QuantizationSearchParams(**qp))
        if 'acorn' in opt: sp['acorn'] = qg.AcornSearchParams(enable=True)
        coll = os.environ.get('COLL', T); sp = qg.SearchParams(**sp)
        def ask(f, q):
            req = qg.QueryPoints(collection_name=coll, query=qg.Query(nearest=qg.VectorInput(dense=qg.DenseVector(data=q.tolist()))),
                                 filter=qg.Filter(must=[qg.Condition(field=qg.FieldCondition(key='who', match=qg.Match(integer=int(f))))]),
                                 limit=KN, with_payload=qg.WithPayloadSelector(enable=False), params=sp)
            return [p.id.num for p in qc.grpc_points.Query(req, timeout=600).result]
        return ask
    if kind == 'flat':      # round one's design O5: the whole list read, no groups (../13-paper-tests/round-one/run.py, 'runs' with corrected codes); arXiv only
        assert T == 'arxiv'
        sql = f'''SELECT d.id FROM arxiv d WHERE d.id = ANY((SELECT rabtop(ids, codes, corr, (SELECT rabq((%(q)b - c)::real[]) FROM centre), {int(a[0])}, NULL::bytea, NULL::bytea) FROM acl_r3 WHERE principal = %(p)s::int)::int[])
          AND EXISTS (SELECT 1 FROM acl_int x WHERE x.principal = %(p)s::int AND x.doc_id = d.id) ORDER BY (d.emb <=> %(q)b) + 0 LIMIT {KN}'''
        def ask(f, q): cur.execute(sql, {'p': int(f), 'q': q}, prepare=True); return [x[0] for x in cur.fetchall()]
        return ask
    if kind == 'oursext':
        sql = f"SELECT id FROM packedlists.{a[3]}_search(%(p)s::int, %(q)b{QCAST}, {KN}, {int(a[0])}, {int(a[1])}, {float(a[2])})"
        def ask(f, q): cur.execute(sql, {'p': int(f), 'q': q}, prepare=True); return [x[0] for x in cur.fetchall()]
        return ask
    j = ours_arms.index(tuple(int(x) if x.isdigit() else x for x in a)); b, r, gp = ours_arms[j][:3]
    def ask(f, q): cur.execute(SQLS[j], {'p': int(f), 'q': q, 'r': r, 'b': b, 'g': gp}, prepare=True); return [x[0] for x in cur.fetchall()]
    return ask
asks = [asker(s) for s in systems]
rng = np.random.default_rng(1)
WQ = np.load(os.environ['WARM_ASKED']) if os.environ.get('WARM_ASKED') else Q   # warm up on other lists, so the first pass asks each list for the first time
for k, ask in enumerate(asks):
    t = time.time()
    while time.time() - t < 20: a = WQ[rng.integers(len(WQ))]; ask(a[0], H[int(a[2])])
ms = np.zeros((2, len(systems), len(Q))); found = np.zeros((2, len(systems), len(Q)))
for rep in range(2):
    for n, i in enumerate(rng.permutation(len(Q))):
        a = Q[i]; q = H[int(a[2])]
        for k in (range(len(asks)) if n % 2 == 0 else reversed(range(len(asks)))):
            t = time.perf_counter(); ids = asks[k](a[0], q); ms[rep, k, i] = (time.perf_counter() - t) * 1e3
            X = scored_rows(ids); found[rep, k, i] = (X @ q >= a[4] - 1e-6).sum() / min(KN, a[3])   # scored_rows(): see try_pick3.py (half precision for the reviews, until 25 Dec full)
assert out.endswith('.npz'); np.savez(out, systems=np.array(systems), ms=ms, found=found, asked=Q)
share = Q[:, 3] / N; bands = ((0, .01), (.01, .1), (.1, .3), (.3, 2)); lists = np.unique(Q[:, 0])
print(f'{T}: {len(Q)} questions, two passes, second kept; mean ms by share of rows in the list; found = share of the exact ten')
print(f'{"system":32s} {"mean":>6s} {"found":>6s} {"worst list":>10s}  ' + '  '.join(f'{f"{lo:.0%}-{min(hi, 1):.0%}":>8s}' for lo, hi in bands) + '   first pass mean')
for k, s in enumerate(systems):
    m, f = ms[1, k], found[1, k]
    print(f'{s:32s} {m.mean():6.2f} {f.mean():6.3f} {min(f[Q[:, 0] == l].mean() for l in lists):10.3f}  ' + '  '.join(f'{m[(share >= lo) & (share < hi)].mean():8.2f}' for lo, hi in bands) + f'   {ms[0, k].mean():6.2f}')
q0 = [k for k, s in enumerate(systems) if s.startswith('qdrant')]
for k0 in q0:
    print(f'\nQdrant time / our time, by band, against {systems[k0]}:')
    for k, s in enumerate(systems):
        if s.startswith('ours'): print(f'  {s:30s} ' + '  '.join(f'{ms[1, k0][(share >= lo) & (share < hi)].mean() / ms[1, k][(share >= lo) & (share < hi)].mean():8.2f}' for lo, hi in bands) + f'   all {ms[1, k0].mean() / ms[1, k].mean():.2f}')
