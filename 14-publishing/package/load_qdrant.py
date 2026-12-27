"""Rows and lists into Qdrant.   python load_qdrant.py <data folder> [int8|none|binary|turbo4] [segments]
The form its documentation advises: each row carries the numbers of its lists, with a payload index made before the rows, so that the graph gets extra links for them. HNSW m 16, ef_construct 200 (LINKS and EFC change them), and by
default an 8-bit copy of the vectors kept in memory, the fastest of the configurations we tried on text. The other copies and a fixed number of segments are for tuning. Waits until everything is indexed and checks the size of every list."""
import sys, os, time, numpy as np
from common import Data
from qdrant_client import QdrantClient, models as m
D = Data(sys.argv[1]); T = D.name; copy = sys.argv[2] if len(sys.argv) > 2 else 'int8'; seg = int(sys.argv[3]) if len(sys.argv) > 3 else 0; t0 = time.time(); say = lambda *x: print(f'{time.time() - t0:7.0f} s ', *x, flush=True)
c = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600); on = [[] for _ in range(D.N)]
for l, r in D.members.items():
    for i in r: on[i].append(l)
c.delete_collection(T); c.create_collection(T, vectors_config=m.VectorParams(size=D.d, distance=dict(cosine=m.Distance.COSINE, l2=m.Distance.EUCLID, ip=m.Distance.DOT)[D.metric]), hnsw_config=m.HnswConfigDiff(m=int(os.environ.get('LINKS', 16)), ef_construct=int(os.environ.get('EFC', 200))),
    optimizers_config=m.OptimizersConfigDiff(default_segment_number=seg, max_segment_size=100_000_000) if seg else None,
    quantization_config=dict(int8=m.ScalarQuantization(scalar=m.ScalarQuantizationConfig(type=m.ScalarType.INT8, quantile=.99, always_ram=True)), binary=m.BinaryQuantization(binary=m.BinaryQuantizationConfig(always_ram=True))).get(copy))
if copy.startswith('turbo'):                                   # not in every version of the Python client, so set over HTTP
    import json, urllib.request; urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:6333/collections/{T}', method='PATCH', headers={'Content-Type': 'application/json'}, data=json.dumps(dict(quantization_config=dict(turbo=dict(bits='bits' + copy[5:], memory='pinned')))).encode()))
c.create_payload_index(T, 'lists', field_schema=m.PayloadSchemaType.INTEGER)
for a in range(0, D.N, 1000):
    b = min(D.N, a + 1000); x = np.asarray(D.V[a:b], 'f4'); x = x.astype('f2').astype('f4') if D.half else x; c.upsert(T, points=m.Batch(ids=list(range(a, b)), vectors=x.tolist(), payloads=[{'lists': on[i]} for i in range(a, b)]), wait=False); a % 200000 == 0 and say('sent', a)
ok = 0
while ok < 4: i = c.get_collection(T); ok = ok + 1 if str(i.status).lower().endswith('green') and (i.points_count or 0) == D.N and (i.indexed_vectors_count or 0) >= .99 * D.N else 0; time.sleep(5)       # green four times in a row: it can pause between two merges
say('indexed', i.indexed_vectors_count, 'in', i.segments_count, 'segments')
look = list(D.members.items()); look = look if len(look) <= 5000 else [look[i] for i in np.random.default_rng(1).choice(len(look), 5000, replace=False)]          # of very many lists, 5,000 at random
bad = [l for l, r in look if c.count(T, count_filter=m.Filter(must=[m.FieldCondition(key='lists', match=m.MatchValue(value=int(l)))]), exact=True).count != len(r)]; say('lists with a wrong size:', len(bad), bad[:5], 'of', len(look))
