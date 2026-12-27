"""What one permission change costs in each design: grant one document to one principal, then take it back.  One statement per transaction, one session, warm.
synchronous_commit is off, so the times are the server's work and not the disk's; full_page_writes is off, so the log volume is what the change itself writes.
After each grant the new document's own vector is the question: the document must come first.  After each revoke it must be gone.
runs_append rewrites the principal's last run.  runs_side puts the new row in a small side table that every search also reads, as 08-coderuns does for column filters.
For the packed runs a revoke only touches the live list: the search re-checks its candidates against it.      usage: pg_four_writes.py CODES.npz SIMDIR OUT.npz [N]"""
import sys, time, numpy as np, psycopg
CO, SIM, OUT = sys.argv[1:4]; N = int(sys.argv[4]) if len(sys.argv) > 4 else 600
CB = np.load(CO)['books']; V = np.load(SIM + '/V.npy', mmap_mode='r'); M = np.load(SIM + '/M.npy', mmap_mode='r')
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres', autocommit=True)
c.execute("SET synchronous_commit = off; SET jit = off; SET max_parallel_workers_per_gather = 0; SET random_page_cost = 1.1; SET work_mem = '64MB'; SET plan_cache_mode = force_custom_plan")
c.execute("CREATE TABLE IF NOT EXISTS acl_runs_side (principal int, doc_id int, code bit(384), PRIMARY KEY (principal, doc_id))"); c.execute('TRUNCATE acl_runs_side')
LIVE = "INSERT INTO acl_int VALUES (%(p)s, %(d)s)"; UNLIVE = "DELETE FROM acl_int WHERE principal = %(p)s AND doc_id = %(d)s"
W = {'table': ([LIVE], [UNLIVE]),
 'column': (["INSERT INTO acl_code (principal, doc_id, code) SELECT %(p)s, old_id, id FROM idmap WHERE old_id = %(d)s"], ["DELETE FROM acl_code WHERE principal = %(p)s AND code = (SELECT id FROM idmap WHERE old_id = %(d)s) AND doc_id = %(d)s"]),
 'id': (["INSERT INTO acl VALUES (%(p)s, %(u)s)"], ["DELETE FROM acl WHERE principal = %(p)s AND doc_id = %(u)s"]),
 'bits': (["INSERT INTO acl_bit SELECT %(p)s, id, binary_quantize(emb)::bit(384) FROM arxiv WHERE id = %(d)s"], ["DELETE FROM acl_bit WHERE principal = %(p)s AND doc_id = %(d)s"]),
 'runs_append': ([LIVE, """WITH e AS (SELECT int4send(id) AS i, substring(bit_send(binary_quantize(emb)) FROM 5) AS b FROM arxiv WHERE id = %(d)s), l AS (SELECT chunk, n FROM acl_runs WHERE principal = %(p)s ORDER BY chunk DESC LIMIT 1),
   u AS (UPDATE acl_runs r SET n = r.n + 1, ids = r.ids || e.i, codes = r.codes || e.b FROM e, l WHERE r.principal = %(p)s AND r.chunk = l.chunk AND l.n < 128 RETURNING 1)
   INSERT INTO acl_runs SELECT %(p)s, l.chunk + 1, 1, e.i, e.b FROM e, l WHERE l.n >= 128"""], [UNLIVE]),
 'runs_side': ([LIVE, "INSERT INTO acl_runs_side SELECT %(p)s, id, binary_quantize(emb)::bit(384) FROM arxiv WHERE id = %(d)s ON CONFLICT DO NOTHING"], [UNLIVE])}
top = lambda s, d='arxiv', k='id', o='id': f"SELECT d.{o} FROM ({s} LIMIT 300) y JOIN {d} d ON d.{k} = y.doc_id ORDER BY (d.emb <=> %(q)s::vector) + 0 LIMIT 10"
QC = "substring(bit_send(binary_quantize(%(q)s::vector)) FROM 5)"; HT = f"(SELECT hamtop(ids, codes, {QC}, 300, NULL, NULL, NULL, NULL, NULL) FROM acl_runs WHERE principal = %(p)s)::int[]"
SIDE = "ARRAY(SELECT doc_id FROM acl_runs_side WHERE principal = %(p)s ORDER BY code <~> binary_quantize(%(q)s::vector)::bit(384) LIMIT 300)"
run = lambda ids: f"SELECT d.id FROM arxiv d WHERE d.id = ANY({ids}) AND EXISTS (SELECT 1 FROM acl_int x WHERE x.principal = %(p)s AND x.doc_id = d.id) ORDER BY (d.emb <=> %(q)s::vector) + 0 LIMIT 10"
S = {'table': top("SELECT x.doc_id FROM acl_int x JOIN idmap k ON k.old_id = x.doc_id WHERE x.principal = %(p)s ORDER BY id_similarity(k.id, %(t)s) DESC"), 'column': top("SELECT doc_id FROM acl_code WHERE principal = %(p)s ORDER BY id_similarity(code, %(t)s) DESC"),
 'id': top("SELECT doc_id FROM acl WHERE principal = %(p)s ORDER BY id_similarity(doc_id, %(t)s) DESC", 'docs', 'id', 'old_id'), 'bits': top("SELECT doc_id FROM acl_bit WHERE principal = %(p)s ORDER BY code <~> binary_quantize(%(q)s::vector)::bit(384)"), 'runs_append': run(HT), 'runs_side': run(HT + ' || ' + SIDE)}
rng = np.random.default_rng(17); size = M.sum(1); small = np.flatnonzero(size < 100000); out = {}; print(f'{N} changes per design, principals with fewer than 100,000 documents: {len(small)}')
for k, (g, r) in W.items():
    pairs = []
    while len(pairs) < N:
        p = int(rng.choice(small)); d = int(rng.integers(0, 1000000))
        if not M[p, d] and (p, d) not in pairs: pairs.append((p, d))
    u = dict(c.execute('SELECT old_id, id FROM idmap WHERE old_id = ANY(%s)', ([d for _, d in pairs],)).fetchall()); A = [{'p': p, 'd': d, 'u': u[d]} for p, d in pairs]; T = []; wal = []
    for stm in (g, r):
        l0 = c.execute('SELECT pg_current_wal_insert_lsn()').fetchone()[0]; t = []
        for a in A:
            t0 = time.perf_counter()
            with c.transaction():
                for s in stm: assert c.execute(s, a).rowcount >= 0
            t.append((time.perf_counter() - t0) * 1e3)
        wal.append(float(c.execute('SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), %s)', (l0,)).fetchone()[0]) / N); T.append(t)
        ok = 0
        for a in A[:150]:
            q = np.array(V[a['d']], np.float32); b = dict(a, q='[' + ','.join(f'{x:.7g}' for x in q) + ']', t=(CB @ q).astype(np.float32).tobytes()); got = [x[0] for x in c.execute(S[k], b).fetchall()]; ok += (a['d'] in got) if stm is g else (a['d'] not in got)
        T.append(ok)
    out[k] = np.array([T[0], T[2]]); print(f'{k:12s} grant {np.mean(T[0]):.2f} ms, 95th {np.percentile(T[0], 95):.2f}, {wal[0]:6.0f} bytes of log, found at once {T[1]}/150 | revoke {np.mean(T[2]):.2f} ms, 95th {np.percentile(T[2], 95):.2f}, {wal[1]:5.0f} bytes, gone at once {T[3]}/150', flush=True)
np.savez(OUT, **out)
