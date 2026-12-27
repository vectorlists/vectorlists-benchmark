"""ParadeDB with the permission list in its own table, asked the two ways that use its vector index.  Rows are saved as run.py saves them, so ../round-one/score.py marks both alike.
join     id IN (SELECT ... FROM the list): ParadeDB's own join of the vector index with the list (both tables need a ParadeDB index: paradedb.sql)
array    id = ANY (ARRAY(SELECT ... FROM the list)): Postgres reads the list first and hands it over as a filter
usage: paradedb.py reviews|arxiv DIR OUTDIR [per=N] [seed=N] [way=join,array]          settings: the probe budget, and up to how many allowed rows the plain exact route is taken instead (0: never)"""
import sys, os, json, time, numpy as np, psycopg
T, D, OUT = sys.argv[1:4]; O = dict(x.split('=') for x in sys.argv[4:]); REV = T == 'reviews'; DIM = 768 if REV else 384
H = np.load(D + '/questions.npy').astype(np.float32); Q = np.load(D + '/asked.npy'); M = np.load(D + '/masks.npy', mmap_mode='r'); A = M.sum(1); rng = np.random.default_rng(int(O.get('seed', 1)))
if 'per' in O: g = np.random.default_rng(3); Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:int(O['per'])] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]
def session(*sets):
    c = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={"more" if REV else "postgres"}', autocommit=True); c.execute("SELECT '[1]'::vector")
    for s in ('max_parallel_workers_per_gather = 0', 'jit = off', "work_mem = '64MB'", 'random_page_cost = 1.1', 'plan_cache_mode = force_custom_plan', *sets): c.execute('SET ' + s)
    return c
# max_term_set_size: the default, 262144, refuses the longest lists in the array form
P = session('paradedb.enable_custom_scan_without_operator = on', 'enable_indexscan = off', 'paradedb.max_term_set_size = 4000000'); L = session('paradedb.enable_custom_scan = off'); PIDS = [c.info.backend_pid for c in (P, L)]
lit = lambda v: '[' + ','.join(f'{x:.7g}' for x in v) + ']'; rows = lambda c, s, a: [x[0] for x in c.execute(s, a).fetchall()]; TAB = 'reviews_pdb' if REV else 'arxiv'; ON, SRC = ('movie', 'lists_pdb') if REV else ('id', 'acl_pdb'); KEY = 'movie' if REV else 'doc_id'
V = f'%(q)s::vector({DIM})'; E = f'ORDER BY a.emb <=> {V} LIMIT 10'; size = lambda f: L.execute('SELECT n FROM list_sizes WHERE principal = %s', (f,)).fetchone()[0]
WAY = {'join': f'SELECT a.id FROM {TAB} a WHERE a.{ON} IN (SELECT l.{KEY} FROM {SRC} l WHERE l.principal = %(p)s) {E}', 'array': f'SELECT a.id FROM {TAB} a WHERE a.{ON} = ANY (ARRAY(SELECT l.{KEY} FROM {"lists" if REV else "acl_int"} l WHERE l.principal = %(p)s)) {E}'}
EXACT = f'SELECT d.id FROM lists l JOIN reviews d ON d.movie = l.movie WHERE l.principal = %(p)s ORDER BY (d.emb <=> %(q)s::halfvec(768)) + 0 LIMIT 10' if REV else f'SELECT d.id FROM acl_int l JOIN arxiv d ON d.id = l.doc_id WHERE l.principal = %(p)s ORDER BY (d.emb <=> {V}) + 0 LIMIT 10'
GRID = {'join': [(b, s) for s in (0, 20000) for b in (100, 300, 1000, 4000)], 'array': [(b, s) for s in (0, 20000) for b in (300, 1000)]}
cpu = lambda: sum(int(x) for p in PIDS for x in open(f'/proc/{p}/stat').read().rsplit(')', 1)[1].split()[11:13]) / os.sysconf('SC_CLK_TCK'); arg = [{'p': int(r[0]), 'q': lit(H[int(r[2])])} for r in Q]; os.makedirs(OUT, exist_ok=True)
for r in ('reviews' if REV else 'arxiv', f'{TAB}_vec', SRC, f'{SRC}_i', 'list_sizes', *(['lists', 'lists_pkey', 'reviews_movie', 'reviews_pkey'] if REV else ['acl_int_pkey', 'acl_int', 'arxiv_id'])): L.execute('SELECT pg_prewarm(%s)', (r,))
nb = L.execute('SELECT pg_relation_size(%s::regclass) + pg_relation_size(%s::regclass)', (f'{TAB}_vec', f'{SRC}_i')).fetchone()[0]
for way in O['way'].split(',') if 'way' in O else rng.permutation(list(GRID)):
    todo = GRID[way]; ids = np.full((len(todo), len(Q), 10), -1, 'i4'); ms = np.full((len(todo), len(Q)), np.nan, 'f4'); proc = np.full(len(todo), np.nan)
    for j in rng.permutation(len(todo)):
        b, small = todo[j]; P.execute(f'SET paradedb.vector_cluster_max_probe = {b}'); ask = lambda f, a: rows(L, EXACT, a) if small and size(f) <= small else rows(P, WAY[way], a); o = rng.permutation(len(Q))
        for k in o[:30]: ask(int(Q[k, 0]), arg[k])
        c0 = cpu()
        for k in o: t = time.perf_counter(); g = ask(int(Q[k, 0]), arg[k]); ms[j, k] = (time.perf_counter() - t) * 1e3; ids[j, k, :len(g)] = g
        proc[j] = (cpu() - c0) / len(o) * 1e3; print(way, todo[j], f'{ms[j].mean():.1f} ms', flush=True)
    np.savez_compressed(f'{OUT}/paradedb-{way}.npz', system=f'paradedb {way}', settings=json.dumps(todo), ids=ids, ms=ms, proc=proc, questions=Q, bytes=nb)
