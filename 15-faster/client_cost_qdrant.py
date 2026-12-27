# How much of Qdrant's measured time is its Python client turning results into objects?
# Same questions three ways: the high-level call used in paired.py, the raw gRPC stub (protobuf, no conversion),
# and for ours the SQL as timed, returning rows (unnest) or one array.
import time, numpy as np
from qdrant_client import QdrantClient, models, grpc as qg
D = '$WORK/r1/arxiv'
A = np.load(D + '/asked.npy'); H = np.load(D + '/questions.npy').astype('f4')
qc = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600)
qs = A[(A[:, 3] < 10000)][:60]
for K in (10, 100):
    for ef in (128,):
        sp = models.SearchParams(hnsw_ef=ef)
        hi = lambda a: [p.id for p in qc.query_points('arxiv', query=H[int(a[2])].tolist(), query_filter=models.Filter(must=[models.FieldCondition(key='who', match=models.MatchValue(value=int(a[0])))]), limit=K, with_payload=False, search_params=sp).points]
        req = lambda a: qg.QueryPoints(collection_name='arxiv', query=qg.Query(nearest=qg.VectorInput(dense=qg.DenseVector(data=H[int(a[2])].tolist()))),
                                      filter=qg.Filter(must=[qg.Condition(field=qg.FieldCondition(key='who', match=qg.Match(integer=int(a[0]))))]),
                                      limit=K, with_payload=qg.WithPayloadSelector(enable=False), params=qg.SearchParams(hnsw_ef=ef))
        lo = lambda a: [p.id.num for p in qc.grpc_points.Query(req(a), timeout=600).result]
        for a in qs[:10]: assert sorted(hi(a)) == sorted(lo(a))
        for name, f in (('high-level', hi), ('raw gRPC', lo), ('high-level', hi), ('raw gRPC', lo)):
            t = time.perf_counter()
            for a in qs: f(a)
            print(f'K {K:3d} ef {ef}: {name:10s} {(time.perf_counter() - t) * 1e3 / len(qs):.2f} ms per question (lists under 1%)')
