"""Shared by all programs: the data folder, exact answers, scoring, and how each system is asked.

A data folder holds
    vectors.npy     rows x dimensions; row number = identifier in every system
    questions.npy   questions x dimensions
    members.npz     one array of row numbers per list, named by the list's number
    asked.npy       one line per question asked: list, inside (1) or outside (0), question, size of the list, score of the 10th best member
                    A question for rows on two lists at once has first list + 1,000,000 * second list, and the number of rows on both.
    info.json       {"set": name, "half": true where rows are stored at half precision, "metric": "cosine" (default), "l2" or "ip"}
A score is larger for nearer rows: the cosine, the inner product, or minus the squared distance.

Systems, as given to the timing programs
    lists:BUDGET:POOL:MARGIN    the packed lists (extension vectorlists, index bench)
    stock:untouched             pgvector's HNSW index over the whole table, the list as a condition, every setting at its default
    stock:DEPTH:ROWS            the same tuned: lists of up to ROWS rows are sorted exactly, longer ones walk the graph until k members are found
    each:DEPTH                  pgvector, one HNSW index per list
    exact                       the list joined and sorted
    qdrant:DEPTH[:xN][:acorn]   Qdrant; xN: search its compressed copy and score N times as many candidates again; acorn: its second way of walking the graph under a filter
Postgres is found through the usual PGHOST, PGPORT, PGUSER; the database is named after the set. Qdrant: 127.0.0.1:6334, collection named after the set.
"""
import sys, os, json, struct, numpy as np
os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1,localhost'
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
PAIR = 1_000_000; both = lambda l: (int(l) % PAIR, int(l) // PAIR)        # the two lists of a question; the second is 0 when it names only one
class Data:
    def __init__(self, folder, k=10):
        self.folder, self.k = folder, k; self.info = json.load(open(folder + '/info.json')); self.name, self.half, self.metric = self.info['set'], self.info['half'], self.info.get('metric', 'cosine')
        self.V = np.load(folder + '/vectors.npy', mmap_mode='r'); H = np.load(folder + '/questions.npy').astype('f4'); self.H = unit(H) if self.metric == 'cosine' else H; self.N, self.d = self.V.shape; self._m = None
        self.asked = np.load(folder + '/asked.npy') if k == 10 else self.kth(k)
    @property
    def members(self):
        if self._m is None: z = np.load(self.folder + '/members.npz'); self._m = {int(f): z[f] for f in z.files if f != 'kinds'}
        return self._m
    def of(self, l):                                         # the rows a question may return
        a, b = both(l); return self.members[a] if not b else np.intersect1d(self.members[a], self.members[b], assume_unique=True)
    def rows(self, ids):                                     # as the systems store them; unit length for the cosine
        X = np.array(self.V[ids], 'f4'); X = X.astype('f2').astype('f4') if self.half else X; return unit(X) if self.metric == 'cosine' else X
    def score(self, q, X):                                   # questions x rows
        s = q @ X.T; return s if self.metric != 'l2' else 2 * s - (q * q).sum(-1)[..., None] - (X * X).sum(1)
    def exact(self, member, q, k):                           # similarities of the k best members for each question in q
        best = np.full((len(q), k), -np.inf, 'f4')
        for a in range(0, len(member), 100000): best = -np.sort(-np.concatenate([best, self.score(self.H[q], self.rows(member[a:a + 100000]))], 1), 1)[:, :k]
        return best
    def kth(self, k):
        p = f'{self.folder}/asked-{k}.npy'
        if not os.path.exists(p):
            A = np.load(self.folder + '/asked.npy')
            for l in np.unique(A[:, 0]): r = np.flatnonzero(A[:, 0] == l); m = self.of(l); A[r, 4] = self.exact(m, A[r, 2].astype(int), k)[:, min(k, len(m)) - 1]
            np.save(p, A)
        return np.load(p)
    def found(self, ids, a):                                 # share of the exact answers returned; as near as the k-th counts
        return (self.score(self.H[int(a[2])][None], self.rows(ids))[0] >= a[4] - 1e-6 * max(1, abs(a[4]))).sum() / min(self.k, a[3]) if len(ids) else 0.0
def postgres(name):
    import psycopg; from psycopg.adapt import Dumper; from psycopg.pq import Format
    con = psycopg.connect(dbname=name, autocommit=True); oid = con.execute("SELECT 'vector'::regtype::oid").fetchone()[0]
    class Binary(Dumper):                                    # questions are sent in pgvector's binary form
        format = Format.BINARY
        def dump(self, v): return struct.pack('>HH', len(v), 0) + np.asarray(v, '>f4').tobytes()
    Binary.oid = oid; con.adapters.register_dumper(np.ndarray, Binary)
    for s in ('jit = off', 'max_parallel_workers_per_gather = 0', 'random_page_cost = 1.1'): con.execute('SET ' + s)
    return con
def asker(spec, data):
    kind, *a = spec.split(':'); k = data.k; acorn = 'acorn' in a; a = [x for x in a if x != 'acorn']
    if kind == 'qdrant':
        from qdrant_client import QdrantClient, grpc as g        # the raw call: the client's usual one makes a Python object of every answer, which costs up to 0.6 ms
        c = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600)
        quant = g.QuantizationSearchParams(ignore=False, rescore=True, oversampling=float(a[1][1:])) if len(a) > 1 else g.QuantizationSearchParams(ignore=True); sp = g.SearchParams(hnsw_ef=int(a[0]), quantization=quant, **(dict(acorn=g.AcornSearchParams(enable=True)) if acorn else {}))
        def ask(l, q):
            r = g.QueryPoints(collection_name=data.name, query=g.Query(nearest=g.VectorInput(dense=g.DenseVector(data=q.tolist()))), limit=k, with_payload=g.WithPayloadSelector(enable=False), params=sp,
                              filter=g.Filter(must=[g.Condition(field=g.FieldCondition(key='lists', match=g.Match(integer=x))) for x in both(l) if x]))
            return [p.id.num for p in c.grpc_points.Query(r, timeout=600).result]
        return ask
    con = postgres(data.name); cur = con.cursor(); t = '::halfvec' if data.half else ''; op = dict(cosine='<=>', l2='<->', ip='<#>')[data.metric]
    if kind == 'lists': con.execute('SET plan_cache_mode = force_generic_plan'); sql = f'SELECT id FROM vectorlists.bench_search(%(l)s::int, %(q)b{t}, {k}, {int(a[0])}, {int(a[1])}, {float(a[2])})'; sql2 = sql.replace('bench_search(', 'bench_search_both(').replace('%(l)s::int', '%(l)s::int, %(o)s::int')
    elif kind == 'stock':
        walk = f'SELECT id FROM docs d WHERE EXISTS (SELECT 1 FROM acl WHERE list = %(l)s::int AND doc = d.id) ORDER BY emb {op} %(q)b{t} LIMIT {k}'
        if a == ['untouched']: con.execute('RESET ALL'); sql = walk
        else:                                                # tuned: exact for lists of up to a[1] rows; above that the graph, which goes on until k members are found or 200,000 rows were seen
            for s in (f'hnsw.ef_search = {int(a[0])}', 'hnsw.iterative_scan = relaxed_order', 'hnsw.scan_mem_multiplier = 8', 'hnsw.max_scan_tuples = 200000'): con.execute('SET ' + s)
            short = {l for l, m in data.members.items() if len(m) <= int(a[1])}; full = asker('exact', data); cur.execute('SET enable_seqscan = off'); cur.execute('SET enable_bitmapscan = off'); cur.execute('SET enable_sort = off')
            def ask(l, q):
                if int(l) in short: return full(l, q)
                cur.execute(walk, {'l': int(l), 'q': q}, prepare=True); return [x[0] for x in cur.fetchall()]
            return ask
    elif kind == 'each': con.execute(f'SET hnsw.ef_search = {max(int(a[0]), k)}'); sql = f'SELECT id FROM each.l%d ORDER BY emb {op} %%(q)b{t} LIMIT {k}'
    else: assert kind == 'exact', spec; sql = f'SELECT d.id FROM acl JOIN docs d ON d.id = acl.doc WHERE acl.list = %(l)s::int ORDER BY (d.emb {op} %(q)b{t}) + 0 LIMIT {k}'; sql2 = sql.replace('ORDER BY', 'AND EXISTS (SELECT 1 FROM acl o WHERE o.list = %(o)s::int AND o.doc = d.id) ORDER BY')          # + 0: otherwise the planner may answer from the graph, which is not exact
    def ask(l, q):
        if l >= PAIR: a, b = both(l); cur.execute(sql2, {'l': a, 'o': b, 'q': q}, prepare=True)          # only lists and exact
        else: cur.execute(sql % int(l) if kind == 'each' else sql, {'l': int(l), 'q': q}, prepare=True)
        return [x[0] for x in cur.fetchall()]
    return ask
