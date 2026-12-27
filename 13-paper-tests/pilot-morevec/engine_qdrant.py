"""The pilot's questions on Qdrant 1.21, with the filter given in two ways:  copied = the ids of the lists a movie is on are written into each of its reviews;  sent = the allowed movies' ids go with the question.
Qdrant's defaults (m 16, ef_construct 100, full precision, in memory).  The vectors are the half-precision values Postgres holds, so both systems rank the same numbers.  Payload indexes are made before the rows, as its documentation asks.
usage: engine_qdrant.py load DIR | run DIR QUESTIONS.npy OUT.npz | changes DIR OUT.npz [N]"""
import sys, time, numpy as np
from qdrant_client import QdrantClient, models as m
MODE, D = sys.argv[1:3]; z = np.load(D + '/lists.npz'); L, mv = z['movies'], z['review_movie']; V = np.load(D + '/reviews.npy', mmap_mode='r'); N, d = V.shape; C = 'reviews'
qc = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600)
half = lambda x: (lambda y: y / np.linalg.norm(y, axis=1, keepdims=True))(np.asarray(x).astype(np.float16).astype(np.float32))
copied = lambda f: m.Filter(must=[m.FieldCondition(key='lists', match=m.MatchValue(value=int(f)))]); sent = lambda ids: m.Filter(must=[m.FieldCondition(key='movie', match=m.MatchAny(any=ids))])
if MODE == 'load':
    t0 = time.time(); qc.create_collection(C, vectors_config=m.VectorParams(size=d, distance=m.Distance.COSINE)); on = [np.flatnonzero(L[:, i]).tolist() for i in range(L.shape[1])]
    for k in ('lists', 'movie'): qc.create_payload_index(C, k, field_schema=m.PayloadSchemaType.INTEGER)
    for s in range(0, N, 1000): e = min(N, s + 1000); qc.upsert(C, points=m.Batch(ids=list(range(s, e)), vectors=half(V[s:e]).tolist(), payloads=[{'movie': int(i), 'lists': on[i]} for i in mv[s:e]]), wait=False)
    print('sent', round(time.time() - t0), 's', flush=True)
    while True:
        i = qc.get_collection(C)
        if str(i.status).lower().endswith('green') and (i.points_count or 0) == N and (i.indexed_vectors_count or 0) >= .99 * N: break
        time.sleep(5)
    print('ready', round(time.time() - t0), 's', i.points_count, 'points', i.indexed_vectors_count, 'indexed', i.segments_count, 'segments', flush=True)
    M = np.load(D + '/masks.npy', mmap_mode='r'); bad = sum(qc.count(C, count_filter=g, exact=True).count != int(M[f].sum()) for f in range(len(L)) for g in (copied(f), sent(np.flatnonzero(L[f]).tolist()))); print('lists whose row count differs from the truth, both ways of filtering:', bad, 'of', 2 * len(L))
elif MODE == 'run':
    Q = np.load(sys.argv[3]); H = np.load(D + '/questions.npy'); rng = np.random.default_rng(5); ids = [np.flatnonzero(x).tolist() for x in L]
    ARMS = {'copied': (0, None), 'copied, ef 256': (0, 256), 'sent': (1, None), 'sent, ef 256': (1, 256)}; rows = []; t0 = time.time()
    def ask(k, f, q):
        way, ef = ARMS[k]; t = time.perf_counter(); g = sent(ids[f]) if way else copied(f); b = (time.perf_counter() - t) * 1e3
        r = qc.query_points(C, query=q, query_filter=g, limit=10, with_payload=False, search_params=m.SearchParams(hnsw_ef=ef) if ef else None).points; return (time.perf_counter() - t) * 1e3, b, [p.id for p in r]
    def grade(g, q, t10):
        if not g: return 0., 0., 0
        s = half(V[np.sort(g)]) @ q; return float((s >= t10 - 1e-6).sum() / 10), float((s >= 1 - 1.0404 * (1 - t10)).sum() / 10), len(g)
    for r in Q[rng.permutation(len(Q))[:60]]: [ask(k, int(r[0]), H[int(r[2])].tolist()) for k in ARMS]
    for r in Q:
        f, q = int(r[0]), H[int(r[2])]; o = {}
        for k in rng.permutation(list(ARMS)): ms, b, g = ask(k, f, q.tolist()); o[k] = (ms, b, *grade(g, q, r[4]))
        rows.append([f, r[1], r[2], r[3]] + [v for k in ARMS for v in o[k]])
    np.savez_compressed(sys.argv[4], rows=np.array(rows), arms=list(ARMS)); R = np.array(rows); print(len(R), 'questions', round(time.time() - t0), 's'); sh = R[:, 3] / N; B = [(0, .005), (.005, .02), (.02, .06), (.06, .12), (.12, .3), (.3, 1.01)]
    for i, k in enumerate(ARMS): x = R[:, 4 + 5 * i:9 + 5 * i]; print(f'{k:16s} mean {x[:, 0].mean():6.1f} ms (building the filter {x[:, 1].mean():5.1f}), median {np.median(x[:, 0]):5.1f}, 95th {np.percentile(x[:, 0], 95):6.1f}, exact {x[:, 2].mean():.3f}, within 2% {x[:, 3].mean():.4f}, worst list {min(x[R[:, 0] == f, 3].mean() for f in np.unique(R[:, 0])):.3f}, below 0.8: {int((x[:, 3] < .8 - 1e-9).sum())}, short {int((x[:, 4] < 10).sum())} | by share allowed ' + ' '.join(f'{x[(sh >= a) & (sh < b), 0].mean():.1f}' for a, b in B))
else:
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 200; H = None; rng = np.random.default_rng(17); size = L[:, mv].sum(1); small = np.flatnonzero(size < 100000); per = np.bincount(mv, minlength=L.shape[1]); first = np.full(L.shape[1], -1); first[mv[::-1]] = np.arange(N)[::-1]; P = set()
    while len(P) < n:
        p, i = int(rng.choice(small)), int(rng.integers(0, L.shape[1]))
        if not L[p, i] and per[i] > 0: P.add((p, i))
    out = {}
    for what in ('grant one movie', 'take it back'):
        t = []; ok = 0
        for p, i in sorted(P):
            now = np.flatnonzero(L[:, i]).tolist() + ([p] if what[0] == 'g' else []); t0 = time.perf_counter(); qc.set_payload(C, payload={'lists': now}, points=m.Filter(must=[m.FieldCondition(key='movie', match=m.MatchValue(value=i))]), wait=True); t.append((time.perf_counter() - t0) * 1e3)
        for p, i in sorted(P)[:100]: x = int(first[i]); g = [y.id for y in qc.query_points(C, query=half(V[x:x + 1])[0].tolist(), query_filter=copied(p), limit=10).points]; ok += (x in g) == (what[0] == 'g')
        out[what] = np.array(t); print(f'copied lists   {what:18s} {np.mean(t):6.2f} ms, 95th {np.percentile(t, 95):6.2f} | search right afterwards {ok}/100', flush=True)
    np.savez(sys.argv[3], **out)
