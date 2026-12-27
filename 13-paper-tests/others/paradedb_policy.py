"""Is ParadeDB's join with the permission list still used when the filter comes from a row-level security policy and not from the query?   Movie reviews, one middle-sized list, plan and time of each form.
The table reviews_pdb has no other vector index, so nothing else can answer quickly.          usage: paradedb_policy.py DIR LIST       needs paradedb.sql loaded.  Row-level security is switched off again at the end."""
import sys, time, numpy as np, psycopg
D, f = sys.argv[1], int(sys.argv[2]); H = np.load(D + '/questions.npy'); Q = np.load(D + '/asked.npy'); M = np.load(D + '/masks.npy', mmap_mode='r'); r = Q[Q[:, 0] == f][3]; q = "'[" + ','.join(f'{x:.7g}' for x in H[int(r[2])]) + "]'"; ok = np.flatnonzero(M[f]); print('list', f, 'allows', len(ok), 'reviews')
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=more', autocommit=True)
c.execute("DO $$ BEGIN CREATE ROLE app_user; EXCEPTION WHEN duplicate_object THEN NULL; END $$; GRANT SELECT ON reviews_pdb, lists_pdb, lists, movie_r3, centre TO app_user")
for s in ('max_parallel_workers_per_gather = 0', 'jit = off', "work_mem = '64MB'", 'random_page_cost = 1.1', 'paradedb.enable_custom_scan_without_operator = on', f"app.p = '{f}'"): c.execute('SET ' + s)
WHO = "current_setting('app.p')::int"; ASK = f'SELECT id FROM reviews_pdb ORDER BY emb <=> {q} LIMIT 10'; JOIN = f'SELECT a.id FROM reviews_pdb a WHERE a.movie IN (SELECT l.movie FROM lists_pdb l WHERE l.principal = {f}) ORDER BY a.emb <=> {q} LIMIT 10'
V = f'{q}::vector(768)'; RUNS = f"SELECT d.id FROM reviews_pdb d WHERE d.id = ANY((SELECT rabtop(ids, codes, corr, (SELECT rabq(({V} - c)::real[]) FROM centre), 300, NULL::bytea, NULL::bytea) FROM lists l JOIN movie_r3 m ON m.pmovie = l.movie WHERE l.principal = {WHO})::int[]) ORDER BY (d.emb <=> {V}) + 0 LIMIT 10"
def one(name, policy, ask=ASK, hook='on'):
    if policy: c.execute(f'CREATE POLICY p ON reviews_pdb USING ({policy}); ALTER TABLE reviews_pdb ENABLE ROW LEVEL SECURITY; SET ROLE app_user')
    c.execute(f'SET paradedb.enable_custom_scan = {hook}')
    try:
        c.execute(ask).fetchall(); t = time.perf_counter(); g = [x[0] for x in c.execute(ask).fetchall()]; t = time.perf_counter() - t; P = [x[0] for x in c.execute('EXPLAIN (COSTS OFF) ' + ask).fetchall()]; has = lambda *w: any(k in x for x in P for k in w)
        print(f'{name:62s} {t * 1e3:7.1f} ms, {len(g):2d} rows, not allowed {int((~np.isin(g, ok)).sum())}; join scan: {"yes" if has("Join Scan") else "no"}, its vector index: {"yes" if has("Join Scan", "Vector Search", "TopKScan") else "no"}')
    except Exception as e: print(f'{name:62s} ERROR {str(e)[:200]}')
    finally:
        c.execute('RESET ROLE')
        if policy: c.execute('ALTER TABLE reviews_pdb DISABLE ROW LEVEL SECURITY; DROP POLICY p ON reviews_pdb')
IN = f'movie IN (SELECT movie FROM lists_pdb WHERE principal = {WHO})'; EX = f'EXISTS (SELECT 1 FROM lists_pdb l WHERE l.principal = {WHO} AND l.movie = reviews_pdb.movie)'; PLAIN = EX.replace('lists_pdb', 'lists')
one('no policy: the join written in the query', None, JOIN)
one('policy IN (list), plain question', IN)
one('policy EXISTS (list), plain question', EX)
one('policy IN (list), user number written out', IN.replace(WHO, str(f)))
one('policy = ANY (ARRAY(list)), plain question', f'movie = ANY (ARRAY(SELECT movie FROM lists WHERE principal = {WHO}))')
one('policy EXISTS (list), and the join written in the query too', PLAIN, JOIN)
one('policy EXISTS (list), packed runs per parent in the query', PLAIN, RUNS, 'off')
