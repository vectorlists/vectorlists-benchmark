"""Other databases on our two data sets, one client, one question at a time.  Rows are saved as ../round-one/run.py saves them, so its score.py marks all systems alike.
How the filter reaches the engine:  copied = the numbers of the lists a row is on are written into the row;  sent = the allowed parents (reviews: movies, arXiv: row ids) go with the question;  joined = the engine looks the list up itself.
usage: engines.py milvus|opensearch|vespa|qdrant|weaviate load reviews|arxiv DIR [n=ROWS]          engines.py ENGINE run reviews|arxiv DIR OUTDIR [per=N] [way=copied,sent,joined] [grid=SETTINGS.json] [seed=N] [n=ROWS]
n: only the first rows, for a smoke test      grid: {way: [settings]} instead of the full grid      app: engines.py vespa app reviews|arxiv DIR FOLDER writes Vespa's application files"""
import sys, os, json, time, base64, subprocess, numpy as np; from concurrent.futures import ThreadPoolExecutor
ENGINE, MODE, T, D = sys.argv[1:5]; OUT = sys.argv[5] if MODE != 'load' else None; O = dict(x.split('=') for x in sys.argv[6 if MODE != 'load' else 5:]); REV = T == 'reviews'
V = np.load(D + '/vectors.npy', mmap_mode='r'); N, DIM = V.shape; M = np.load(D + '/masks.npy', mmap_mode='r'); N = int(O.get('n', N)); A = M[:, :N].sum(1); H = np.load(D + '/questions.npy').astype(np.float32); Q = np.load(D + '/asked.npy'); t0 = time.time()
if REV: z = np.load(D + '/lists.npz'); LISTS, MOVIE = z['movies'], z['review_movie']; SENT = [np.flatnonzero(x).tolist() for x in LISTS]
else: MOVIE = np.arange(N); SENT = [np.flatnonzero(M[f]).tolist() for f in range(len(M))]
PARENT = 'movie' if REV else 'row'                                                            # the field the sent values are compared with
def vec(s, e):                                                                                  # the values Postgres holds: the reviews are stored at half precision there
    x = np.array(V[s:e], 'f4'); x = x.astype('f2').astype('f4') if REV else x; return x / np.linalg.norm(x, axis=1, keepdims=True)
say = lambda *a: print(f'{time.time() - t0:6.0f} s ', *a, flush=True); inside = lambda name: [int(x) for x in subprocess.check_output(['docker', 'top', name, '-eo', 'pid']).split()[1:]]; who = lambda s, e: [np.flatnonzero(c).tolist() for c in np.asarray(M[:, s:e]).T]

class Milvus:
    """HNSW with M 16 and efConstruction 200, an inverted index on the copied lists, default segment sizes."""
    def __init__(self):
        from pymilvus import MilvusClient, DataType; self.c = MilvusClient('http://127.0.0.1:19530', timeout=600); self.t = DataType; self.pids = inside('milvus')
    def load(self):
        c, t = self.c, self.t; c.has_collection(T) and c.drop_collection(T); s = c.create_schema(auto_id=False, enable_dynamic_field=False); s.add_field('id', t.INT64, is_primary=True); s.add_field('who', t.ARRAY, element_type=t.INT32, max_capacity=64)
        if REV: s.add_field('movie', t.INT32)
        s.add_field('v', t.FLOAT_VECTOR, dim=DIM); x = c.prepare_index_params(); x.add_index('v', index_type='HNSW', metric_type='COSINE', params={'M': 16, 'efConstruction': 200}); x.add_index('who', index_type='INVERTED'); REV and x.add_index('movie', index_type='INVERTED')
        c.create_collection(T, schema=s); B = 4000
        for a in range(0, N, B):
            b = min(N, a + B); X, W = vec(a, b), who(a, b); c.insert(T, [{'id': a + i, 'who': W[i], 'v': X[i], **({'movie': int(MOVIE[a + i])} if REV else {})} for i in range(b - a)]); a % 200000 == 0 and say('sent', a)
        c.flush(T); say('flushed'); j = c.compact(T)
        while str(c.get_compaction_state(j)) not in ('Completed', '3'): time.sleep(3)
        say('merged'); c.create_index(T, x)
        while True:
            i = c.describe_index(T, 'v')
            if i.get('state') == 'Finished' and int(i.get('pending_index_rows', 0)) == 0 and int(i.get('indexed_rows', 0)) >= N: break
            time.sleep(5)
        say('indexed', i.get('indexed_rows')); c.load_collection(T); say('loaded', c.get_collection_stats(T))
    def count(self, f, way): e, p = self.filter(f, way); return int(self.c.query(T, filter=e, filter_params=p, output_fields=['count(*)'], consistency_level='Strong')[0]['count(*)'])
    filter = lambda self, f, way: ('array_contains(who, {p})', {'p': int(f)}) if way != 'sent' else (f'{"movie" if REV else "id"} in {{p}}', {'p': SENT[f]})
    GRID = {'copied': [(e, '') for e in (32, 64, 128, 256, 512, 1024)] + [(e, 'iterative_filter') for e in (128, 512)], 'sent': [(e, '') for e in ((64, 128, 256, 512) if REV else (128,))]}
    def ask(self, way, ef, hint):
        sp = {'params': {'ef': ef}, **({'hints': hint} if hint else {})}
        def one(f, i): e, p = self.filter(f, way); r = self.c.search(T, data=[H[i]], anns_field='v', filter=e, filter_params=p, limit=10, search_params=sp, consistency_level='Eventually'); return [h['id'] for h in r[0]]
        return one
class OpenSearch:
    """Faiss HNSW with m 16 and ef_construction 200, one shard, no copies, merged into one segment as its tuning guide asks.  Lists that are sent or looked up travel as compressed bitmaps, which it recommends above about 10,000 values.  Its disk-space guard is off: it sees the host's disk, not our share of it."""
    def __init__(self):
        import requests, orjson; self.r, self.j = requests, orjson; self.u = 'http://127.0.0.1:9200'; self.s = requests.Session(); self.pids = inside('opensearch')
    def do(self, how, path, body=None, **k): x = self.s.request(how, self.u + path, data=self.j.dumps(body, option=self.j.OPT_SERIALIZE_NUMPY) if isinstance(body, dict) else body, headers={'Content-Type': 'application/json'}, timeout=3600, **k); assert x.status_code < 300, x.text[:500]; return self.j.loads(x.content)
    bits = lambda self, f: base64.b64encode(self.BitMap(SENT[f]).serialize()).decode()
    def load(self):
        from pyroaring import BitMap; self.BitMap = BitMap; d = self.do; self.s.delete(f'{self.u}/{T},lists'); d('PUT', '/_cluster/settings', {'persistent': {'knn.algo_param.index_thread_qty': 4, 'knn.memory.circuit_breaker.limit': '80%', 'cluster.routing.allocation.disk.threshold_enabled': False}})
        d('PUT', f'/{T}', {'settings': {'index': {'knn': True, 'number_of_shards': 1, 'number_of_replicas': 0, 'refresh_interval': '-1', 'translog.durability': 'async', 'max_terms_count': 2000000, 'knn.advanced.approximate_threshold': -1}},
          'mappings': {'_source': {'enabled': False, 'recovery_source_enabled': False}, 'dynamic': False, 'properties': {'row': {'type': 'integer'}, 'movie': {'type': 'integer'}, 'who': {'type': 'keyword'}, 'v': {'type': 'knn_vector', 'dimension': DIM, 'space_type': 'innerproduct', 'method': {'name': 'hnsw', 'engine': 'faiss', 'parameters': {'m': 16, 'ef_construction': 200}}}}}})
        def send(a):
            b = min(N, a + 1000); X, W = vec(a, b), who(a, b); out = []
            for i in range(b - a): out += [b'{"index":{"_id":"%d"}}' % (a + i), self.j.dumps({'row': a + i, 'who': W[i], 'v': X[i], **({'movie': int(MOVIE[a + i])} if REV else {})}, option=self.j.OPT_SERIALIZE_NUMPY)]
            x = self.r.post(f'{self.u}/{T}/_bulk', data=b'\n'.join(out) + b'\n', headers={'Content-Type': 'application/x-ndjson'}, timeout=600); assert x.status_code == 200 and b'"errors":false' in x.content[:200], x.text[:600]
            a % 200000 == 0 and say('sent', a)
        with ThreadPoolExecutor(3) as p: list(p.map(send, range(0, N, 1000)))
        d('POST', f'/{T}/_flush'); d('PUT', f'/{T}/_settings', {'index': {'knn.advanced.approximate_threshold': 0}}); say('all rows in'); t = d('POST', f'/{T}/_forcemerge?max_num_segments=1&wait_for_completion=false')['task']
        x = {'completed': False}
        while not x['completed']: time.sleep(3); x = d('GET', f'/_tasks/{t}')
        n = len(d('GET', f'/_cat/segments/{T}?format=json')); assert 'error' not in x and not x['response']['_shards']['failed'] and n == 1, f'the merge into one segment failed ({n} segments): {str(x)[:400]}'
        d('POST', f'/{T}/_refresh'); d('POST', f'/{T}/_flush'); say('merged and indexed, segments', [(x['docs.count'], x['size']) for x in d('GET', f'/_cat/segments/{T}?format=json')])
        d('PUT', '/lists', {'settings': {'index': {'number_of_shards': 1, 'number_of_replicas': 0}}, 'mappings': {'properties': {'bits': {'type': 'binary', 'store': True}}}}); [d('PUT', f'/lists/_doc/{f}', {'bits': self.bits(f)}) for f in range(len(M))]; d('POST', '/lists/_refresh'); d('GET', f'/_plugins/_knn/warmup/{T}'); say('warm, graph in memory, KB:', sum(x['graph_memory_usage'] for x in d('GET', '/_plugins/_knn/stats')['nodes'].values()))
    def filter(self, f, way):
        if way == 'copied': return {'term': {'who': str(int(f))}}
        return {'terms': {PARENT: [self.bits(f)] if way == 'sent' else {'index': 'lists', 'id': str(int(f)), 'path': 'bits', 'store': True}, 'value_type': 'bitmap'}}
    def count(self, f, way): from pyroaring import BitMap; self.BitMap = BitMap; return self.do('POST', f'/{T}/_count', {'query': {'bool': {'filter': [self.filter(f, way)]}}})['count']
    # (search depth, lists up to this many rows are searched exactly: index.knn.advanced.filtered_exact_search_threshold, 1 = the cache of filter results is emptied before every question)
    ALL = [(64, -1, 0), (256, -1, 0), (1024, -1, 0), (64, 80000, 0), (128, 40000, 0), (128, 80000, 0), (256, 40000, 0), (512, 80000, 0), (256, 160000, 0), (512, 330000, 0), (1024, 330000, 0), (128, 80000, 1)]
    GRID = {'copied': ALL, 'joined': ALL, 'sent': [(256, -1, 0), (128, 80000, 0), (256, 160000, 0), (512, 330000, 0), (128, 80000, 1)]}
    def ask(self, way, ef, exact, cold):
        from pyroaring import BitMap; self.BitMap = BitMap; self.do('PUT', f'/{T}/_settings', {'index': {'knn.advanced.filtered_exact_search_threshold': exact}})
        if cold: self.before = lambda: self.do('POST', f'/{T}/_cache/clear?query=true')
        def one(f, i): x = self.do('POST', f'/{T}/_search', {'size': 10, '_source': False, 'stored_fields': '_none_', 'docvalue_fields': ['row'], 'query': {'knn': {'v': {'vector': H[i], 'k': 10, 'filter': self.filter(f, way), 'method_parameters': {'ef_search': ef}}}}}); return [h['fields']['row'][0] for h in x['hits']['hits']]
        return one
class Vespa:
    """HNSW with 16 links and 200 explored at insert, full-precision vectors in memory, one thread per question (its default).  Filter fields as its tuning guide asks (fast-search, rank filter, hash dictionary) and, for the parent field, a visibility delay of one second, which turns on the cache for the step from parent to child.
    joined (reviews): the lists sit in the movie's own document, and each review imports them through a reference."""
    def __init__(self):
        if MODE != 'app': import requests, orjson; self.j = orjson; self.s = requests.Session(); self.pids = inside('vespa')
    def app(self, to):
        os.makedirs(to + '/schemas', exist_ok=True); w = lambda f, x: open(f'{to}/{f}', 'w').write(x); key = 'attribute: fast-search\n            rank: filter\n            dictionary: hash'
        w('hosts.xml', '<?xml version="1.0" encoding="utf-8" ?>\n<hosts><host name="localhost"><alias>node1</alias></host></hosts>\n')
        w('services.xml', f'''<?xml version="1.0" encoding="utf-8" ?>
<services version="1.0">
  <container id="default" version="1.0"><search/><document-api/><nodes><node hostalias="node1"/></nodes></container>
  <content id="rows" version="1.0">
    <redundancy>1</redundancy>
    <documents><document type="item" mode="index"/>{'<document type="movie" mode="index" global="true"/>' if REV else ''}</documents>
    <nodes><node hostalias="node1" distribution-key="0"/></nodes>
    <search><visibility-delay>1.0</visibility-delay></search>
    <tuning><resource-limits><disk>0.995</disk><memory>0.93</memory></resource-limits></tuning>
    <engine><proton><tuning><searchnode>
      <flushstrategy><native><transactionlog><maxsize>1500000000</maxsize></transactionlog></native></flushstrategy>
      <feeding><concurrency>1.0</concurrency></feeding>
    </searchnode></tuning></proton></engine>
  </content>
</services>
''')
        if REV: w('schemas/movie.sd', 'schema movie {\n    document movie {\n        field who type array<int> {\n            indexing: attribute\n            attribute: fast-search\n            rank: filter\n        }\n    }\n}\n')
        w('schemas/item.sd', f'''schema item {{
    document item {{
        field row type int {{
            indexing: attribute | summary
            {'' if REV else key}
        }}
        field who type array<int> {{
            indexing: attribute
            attribute: fast-search
            rank: filter
        }}
        {"field movie type int {{ {0} }}".format(chr(10) + "            indexing: attribute" + chr(10) + "            " + key + chr(10) + "        ") if REV else ""}
        {"field movie_ref type reference<movie> { indexing: attribute }" if REV else ""}
        field v type tensor<float>(x[{DIM}]) {{
            indexing: attribute | index
            attribute {{
                distance-metric: prenormalized-angular
            }}
            index {{
                hnsw {{
                    max-links-per-node: 16
                    neighbors-to-explore-at-insert: 200
                }}
            }}
        }}
    }}
    {"import field movie_ref.who as movie_who {}" if REV else ""}
    document-summary ids {{
        summary row {{}}
    }}
    rank-profile near {{
        inputs {{
            query(q) tensor<float>(x[{DIM}])
        }}
        first-phase {{
            expression: closeness(field, v)
        }}
    }}
}}
''')
    def ask_raw(self, **b): x = self.s.post('http://127.0.0.1:8080/search/', data=self.j.dumps({'timeout': '60s', 'ranking.softtimeout.enable': False, **b}, option=self.j.OPT_SERIALIZE_NUMPY), headers={'Content-Type': 'application/json'}, timeout=120); a = self.j.loads(x.content)['root']; assert x.status_code == 200 and 'errors' not in a, str(a)[:600]; return a
    def load(self):
        f = subprocess.Popen(['docker', 'exec', '-i', 'vespa', '/opt/vespa/bin/vespa', 'feed', '--connections', '4', '-'], stdin=subprocess.PIPE); put = lambda i, kind, x: f.stdin.write(self.j.dumps({'put': f'id:t:{kind}::{i}', 'fields': x}) + b'\n')
        if REV: [put(i, 'movie', {'who': np.flatnonzero(LISTS[:, i]).tolist()}) for i in range(LISTS.shape[1])]
        for a in range(0, N, 1000):
            b = min(N, a + 1000); X, W = vec(a, b).astype('>f4'), who(a, b)
            for i in range(b - a): put(a + i, 'item', {'row': a + i, 'who': W[i], 'v': {'values': X[i].tobytes().hex()}, **({'movie': int(MOVIE[a + i]), 'movie_ref': f'id:t:movie::{MOVIE[a + i]}'} if REV else {})})
            a % 200000 == 0 and say('sent', a)
        f.stdin.close(); assert f.wait() == 0; say('fed and indexed', self.ask_raw(yql='select * from item where true limit 0')['fields']['totalCount']); subprocess.run(['docker', 'exec', 'vespa', '/opt/vespa/bin/vespa-proton-cmd', '--local', 'triggerFlush'], stdout=subprocess.DEVNULL); say('written to disk')
    def filter(self, f, way): return (f'{"who" if way == "copied" else "movie_who"} = {int(f)}', {}) if way != 'sent' else (f'{PARENT} in (@p)', {'p': self.text[f]})
    def count(self, f, way): self.text = {f: ','.join(map(str, SENT[f]))}; e, p = self.filter(f, way); return self.ask_raw(yql=f'select * from item where {e} limit 0', **p)['fields']['totalCount']
    # (extra nodes explored beside the ten, filter-first exploration, exact search below this share of rows, filter first below this share).  Its defaults are .01, .02, .2; with them some questions return nothing at all
    ALL = [(54, .01, .02, .2), (246, .01, .02, .2), (118, .3, .02, .2), (22, .01, .02, 0), (54, .01, .02, 0), (118, .01, .02, 0), (246, .01, .02, 0), (54, .01, .05, 0), (118, .01, .05, 0), (54, .01, .1, 0), (118, .01, .1, 0), (118, .01, .05, .2)]
    GRID = {'copied': ALL, 'joined': ALL, 'sent': [(54, .01, .05, 0), (118, .01, .05, 0), (246, .01, .02, 0)]} if REV else {'copied': ALL, 'sent': [(118, .01, .05, 0)]}
    def ask(self, way, more, ffe, exact, first):
        self.text = {f: ','.join(map(str, x)) for f, x in enumerate(SENT)} if way == 'sent' else {}
        def one(f, i): e, p = self.filter(f, way); a = self.ask_raw(yql=f'select * from item where {{targetHits:10,hnsw.exploreAdditionalHits:{more}}}nearestNeighbor(v,q) and {e}', hits=10, ranking='near', summary='ids', **{'input.query(q)': H[i], 'ranking.matching.filterFirstExploration': ffe, 'ranking.matching.approximateThreshold': exact, 'ranking.matching.filterFirstThreshold': first}, **p); return [h['fields']['row'] for h in a.get('children', [])]
        return one
class Qdrant:
    """HNSW with m 16 and ef_construct 200, full precision in memory, its own choice of segments.  Payload indexes are made before the rows, as its documentation asks, so that the graph gets extra links for them."""
    def __init__(self):
        from qdrant_client import QdrantClient, models; self.m = models; self.c = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600); self.pids = [int(subprocess.check_output(['pgrep', '-x', 'qdrant']))]
    def load(self):
        c, m = self.c, self.m; c.delete_collection(T); c.create_collection(T, vectors_config=m.VectorParams(size=DIM, distance=m.Distance.COSINE), hnsw_config=m.HnswConfigDiff(m=16, ef_construct=200))
        for k in ('who', 'movie') if REV else ('who',): c.create_payload_index(T, k, field_schema=m.PayloadSchemaType.INTEGER)
        for a in range(0, N, 1000):
            b = min(N, a + 1000); W = who(a, b); c.upsert(T, points=m.Batch(ids=list(range(a, b)), vectors=vec(a, b).tolist(), payloads=[{'who': W[i], **({'movie': int(MOVIE[a + i])} if REV else {})} for i in range(b - a)]), wait=False); a % 200000 == 0 and say('sent', a)
        while True:
            i = c.get_collection(T)
            if str(i.status).lower().endswith('green') and (i.points_count or 0) == N and (i.indexed_vectors_count or 0) >= .99 * N: break
            time.sleep(5)
        say('indexed', i.indexed_vectors_count, 'in', i.segments_count, 'segments')
    def filter(self, f, way):
        m = self.m
        if way == 'copied': return m.Filter(must=[m.FieldCondition(key='who', match=m.MatchValue(value=int(f)))])
        return m.Filter(must=[m.FieldCondition(key='movie', match=m.MatchAny(any=SENT[f])) if REV else m.HasIdCondition(has_id=SENT[f])])
    def count(self, f, way): return self.c.count(T, count_filter=self.filter(f, way), exact=True).count
    GRID = {'copied': [(e, 0) for e in (32, 64, 128, 256, 512)] + [(64, 1), (128, 1)], 'sent': [(e, 0) for e in ((64, 128, 256, 512) if REV else (64, 256))]}
    def ask(self, way, ef, acorn):
        m = self.m; sp = m.SearchParams(hnsw_ef=ef, acorn=m.AcornSearchParams(enable=True) if acorn else None)
        return lambda f, i: [p.id for p in self.c.query_points(T, query=H[i].tolist(), query_filter=self.filter(f, way), limit=10, with_payload=False, search_params=sp).points]
class Weaviate:
    """HNSW with 16 connections and efConstruction 200, no compression.  Three ways to walk the graph under a filter: acorn (its default), sweeping and pathseer.  Lists up to the cutoff are searched exactly (its default: 40,000 rows).
    Its cross-references could join, but its documentation advises against them where speed matters, so that way is not tested."""
    def __init__(self): import weaviate; self.w = weaviate.connect_to_local(); self.t = self.w.collections.get(T.capitalize()); self.pids = [int(subprocess.check_output(['pgrep', '-x', 'weaviate']))]
    def load(self):
        import uuid; from weaviate.classes.config import Configure, Property, DataType, VectorDistances; ints = lambda n, k: Property(name=n, data_type=k, index_filterable=True, index_range_filters=False); self.w.collections.delete(T.capitalize())
        self.t = c = self.w.collections.create(T.capitalize(), vector_config=Configure.Vectors.self_provided(vector_index_config=Configure.VectorIndex.hnsw(distance_metric=VectorDistances.COSINE, max_connections=16, ef_construction=200, quantizer=Configure.VectorIndex.Quantizer.none())),
            properties=[ints('who', DataType.INT_ARRAY), ints(PARENT, DataType.INT)])
        with c.batch.fixed_size(batch_size=1000, concurrent_requests=3) as b:
            for a in range(0, N, 1000):
                e = min(N, a + 1000); X, W = vec(a, e).tolist(), who(a, e); [b.add_object(properties={'who': W[i], PARENT: int(MOVIE[a + i])}, vector=X[i], uuid=uuid.UUID(int=a + i + 1)) for i in range(e - a)]; a % 200000 == 0 and say('sent', a)
        assert not c.batch.failed_objects, c.batch.failed_objects[:2]; say('all in and indexed', c.aggregate.over_all(total_count=True).total_count)
    def filter(self, f, way): from weaviate.classes.query import Filter; return Filter.by_property('who').contains_any([int(f)]) if way == 'copied' else Filter.by_property(PARENT).contains_any(SENT[f])
    def count(self, f, way): return self.t.aggregate.over_all(filters=self.filter(f, way), total_count=True).total_count
    # (search depth, walk, exact search up to this many rows)
    GRID = {'copied': [(64, 'acorn', 40000), (128, 'acorn', 40000), (256, 'acorn', 40000), (512, 'acorn', 40000), (128, 'acorn', 100000), (64, 'sweeping', 40000), (128, 'sweeping', 40000), (256, 'sweeping', 40000), (64, 'pathseer', 40000), (128, 'pathseer', 40000), (256, 'pathseer', 40000), (512, 'pathseer', 40000)],
            'sent': [(64, 'acorn', 40000), (128, 'acorn', 40000), (256, 'acorn', 40000)] if REV else [(128, 'acorn', 40000)]}
    def ask(self, way, ef, walk, exact):
        from weaviate.classes.config import Reconfigure, VectorFilterStrategy; h = dict(ef=ef, filter_strategy=VectorFilterStrategy(walk), flat_search_cutoff=exact); self.t.config.update(vector_config=Reconfigure.Vectors.update(vector_index_config=Reconfigure.VectorIndex.hnsw(**h))); time.sleep(1)
        now = next(iter(self.t.config.get().vector_config.values())).vector_index_config; assert (now.ef, now.filter_strategy.value, now.flat_search_cutoff) == (ef, walk, exact), now
        return lambda f, i: [o.uuid.int - 1 for o in self.t.query.near_vector(near_vector=H[i].tolist(), limit=10, filters=self.filter(f, way), return_properties=[]).objects]
E = {'milvus': Milvus, 'opensearch': OpenSearch, 'vespa': Vespa, 'qdrant': Qdrant, 'weaviate': Weaviate}[ENGINE]()
if MODE == 'app': E.app(OUT); sys.exit()
if 'grid' in O: E.GRID = {k: [tuple(x) for x in v] for k, v in json.load(open(O['grid'])).items()}
def check(ways):
    for way in ways: off = [(f, int(A[f]), k) for f in range(len(M)) for k in [E.count(f, way)] if k != A[f]]; say(f'{way}: {len(M) - len(off)} of {len(M)} lists hold exactly the allowed rows', off[:3] or '')
if MODE == 'load': E.load(); check(E.GRID); sys.stdout.flush(); os._exit(0)
rng = np.random.default_rng(int(O.get('seed', 1))); os.makedirs(OUT, exist_ok=True)
if 'per' in O: g = np.random.default_rng(3); Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:int(O['per'])] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]
cpu = lambda: sum(int(x) for p in E.pids for x in open(f'/proc/{p}/stat').read().rsplit(')', 1)[1].split()[11:13]) / os.sysconf('SC_CLK_TCK')
for way in O['way'].split(',') if 'way' in O else E.GRID:
    todo = E.GRID[way]; E.before = None; ask, t = E.ask(way, *todo[0]), time.time()                    # unscored questions first: engines written in Java get faster over the first thousands
    for k in rng.permutation(len(Q)): time.time() - t < 20 and ask(int(Q[k, 0]), int(Q[k, 2]))
    ids = np.full((len(todo), len(Q), 10), -1, 'i4'); ms = np.full((len(todo), len(Q)), np.nan, 'f4'); proc = np.full(len(todo), np.nan)
    for j in rng.permutation(len(todo)):
        E.before = None; ask = E.ask(way, *todo[j]); o = rng.permutation(len(Q)); [ask(int(Q[k, 0]), int(Q[k, 2])) for k in o[:30]]; c0 = cpu()
        for k in o:
            if E.before: E.before()
            t = time.perf_counter(); g = ask(int(Q[k, 0]), int(Q[k, 2])); ms[j, k] = (time.perf_counter() - t) * 1e3; ids[j, k, :len(g)] = g[:10]
        proc[j] = (cpu() - c0) / len(o) * 1e3; say(way, todo[j], f'{ms[j].mean():.1f} ms, processor {proc[j]:.1f} ms, short {(ids[j] < 0).any(1).sum()}')
    np.savez_compressed(f'{OUT}/{ENGINE}-{way}.npz', system=f'{ENGINE} {way}', settings=json.dumps(todo), ids=ids, ms=ms, proc=proc, questions=Q, bytes=0)
sys.stdout.flush(); os._exit(0)                                                                                                 # some client libraries leave threads behind
