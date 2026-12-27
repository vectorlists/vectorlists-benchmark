"""What a change costs in each design.  (1) A principal gains one movie, then loses it.  (2) A movie gets one new review.  One transaction per change, one session, warm.
synchronous_commit and full_page_writes are off: times are the server's work and the log volume is what the change itself writes.
The movie list (table lists) is the truth in every design.  (a) to (b2) also keep one entry per review and list; (d) puts new codes in a small side table that every search reads too; (e) and (f) keep codes with the movie.
After each grant one of the movie's own reviews is the question and must be found; after each revoke it must be gone.      usage: time_changes.py DIR OUT.npz [N]"""
import sys, time, numpy as np, psycopg
D, OUT = sys.argv[1:3]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 200; z = np.load(D + '/lists.npz'); L, mv = z['movies'], z['review_movie']; CB = np.load(D + '/codes12.npz')['books']; V = np.load(D + '/reviews.npy', mmap_mode='r'); NR = len(mv)
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=more', autocommit=True)
c.execute("SET synchronous_commit = off; SET jit = off; SET max_parallel_workers_per_gather = 0; SET random_page_cost = 1.1; SET work_mem = '64MB'; SET plan_cache_mode = force_custom_plan")
c.execute('CREATE TABLE IF NOT EXISTS acl_runs_side (principal int, doc_id int, code bit(768), PRIMARY KEY (principal, doc_id)); TRUNCATE acl_runs_side')
BQ = 'binary_quantize(emb)::bit(768)'; LIVE = 'INSERT INTO lists VALUES (%(p)s, %(m)s)'; UN = 'DELETE FROM lists WHERE principal = %(p)s AND movie = %(m)s'; OF = 'FROM reviews WHERE movie = %(m)s'
W = {'parent': ([LIVE], [UN]), 'table': ([LIVE, f'INSERT INTO acl_int SELECT %(p)s, id {OF}'], [UN, f'DELETE FROM acl_int WHERE principal = %(p)s AND doc_id = ANY(ARRAY(SELECT id {OF}))']),
 'column': ([LIVE, f'INSERT INTO acl_code (principal, doc_id, code) SELECT %(p)s, id, uid {OF}'], [UN, f'DELETE FROM acl_code WHERE principal = %(p)s AND code = ANY(ARRAY(SELECT uid {OF}))']),
 'id': ([LIVE, f'INSERT INTO acl_uid SELECT %(p)s, uid {OF}'], [UN, f'DELETE FROM acl_uid WHERE principal = %(p)s AND doc_id = ANY(ARRAY(SELECT uid {OF}))']),
 'bits': ([LIVE, f'INSERT INTO acl_bit SELECT %(p)s, id, {BQ} {OF}'], [UN, f'DELETE FROM acl_bit WHERE principal = %(p)s AND doc_id = ANY(ARRAY(SELECT id {OF}))']),
 'runs': ([LIVE, f'INSERT INTO acl_runs_side SELECT %(p)s, id, {BQ} {OF} ON CONFLICT DO NOTHING'], [UN])}
QV = '%(q)s::halfvec(768)'; QB = f'binary_quantize({QV})::bit(768)'; HT = f'hamtop(ids, codes, substring(bit_send({QB}) FROM 5), 300, NULL, NULL, NULL, NULL, NULL)'
top = lambda s, k='id': f'SELECT d.id FROM ({s} LIMIT 300) y JOIN reviews d ON d.{k} = y.doc_id ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'
S = {'parent': f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT} FROM lists l JOIN movie_runs m ON m.movie = l.movie WHERE l.principal = %(p)s)::int[]) ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10',
 'table': top('SELECT x.doc_id FROM acl_int x JOIN rcode k ON k.id = x.doc_id WHERE x.principal = %(p)s ORDER BY id_similarity(k.code, %(t)s) DESC'), 'column': top('SELECT doc_id FROM acl_code WHERE principal = %(p)s ORDER BY id_similarity(code, %(t)s) DESC'),
 'id': top('SELECT doc_id FROM acl_uid WHERE principal = %(p)s ORDER BY id_similarity(doc_id, %(t)s) DESC', 'uid'), 'bits': top(f'SELECT doc_id FROM acl_bit WHERE principal = %(p)s ORDER BY code <~> {QB}'),
 'runs': f'SELECT d.id FROM reviews d WHERE d.id = ANY((SELECT {HT} FROM acl_runs WHERE principal = %(p)s)::int[] || ARRAY(SELECT doc_id FROM acl_runs_side WHERE principal = %(p)s ORDER BY code <~> {QB} LIMIT 300)) AND EXISTS (SELECT 1 FROM lists x WHERE x.principal = %(p)s AND x.movie = d.movie) ORDER BY (d.emb <=> {QV}) + 0 LIMIT 10'}
rng = np.random.default_rng(17); size = L[:, mv].sum(1); small = np.flatnonzero(size < 100000); first = np.full(L.shape[1], -1); first[mv[::-1]] = np.arange(NR)[::-1]; per = np.bincount(mv, minlength=L.shape[1]); out = {}; CHECK = 100
def run(stm, A):
    w0 = c.execute('SELECT pg_current_wal_insert_lsn()').fetchone()[0]; t = []
    for a in A:
        t0 = time.perf_counter()
        with c.transaction():
            for s in stm: c.execute(s, a)
        t.append((time.perf_counter() - t0) * 1e3)
    return np.array(t), float(c.execute('SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), %s)', (w0,)).fetchone()[0]) / len(A)
def show(k, what, t, w, extra=''): print(f'{k:12s} {what:18s} {t.mean():6.2f} ms, 95th {np.percentile(t, 95):6.2f}, {w:8.0f} bytes of log {extra}', flush=True)
pairs = set()
while len(pairs) < N:
    p, m = int(rng.choice(small)), int(rng.integers(0, L.shape[1]))
    if not L[p, m] and per[m] > 0: pairs.add((p, m))
A = [{'p': p, 'm': m} for p, m in sorted(pairs, key=lambda x: hash(x))]; print(f'{N} changes per design; {len(small)} principals with fewer than 100,000 reviews; the movies have {np.mean([per[a["m"]] for a in A]):.1f} reviews on average')
for k, (g, r) in W.items():
    for what, stm in (('grant one movie', g), ('take it back', r)):
        t, w = run(stm, A); ok = 0
        for a in A[:CHECK]:
            i = int(first[a['m']]); q = np.array(V[i], np.float32); got = [x[0] for x in c.execute(S[k], dict(a, q='[' + ','.join(f'{x:.7g}' for x in q) + ']', t=(CB @ q).astype(np.float32).tobytes())).fetchall()]; ok += (i in got) == (stm is g)
        out[f'{k}|{what}'] = t; show(k, what, t, w, f'| search right at once {ok}/{CHECK}')
B = [{'m': int(m), 'i': NR + j, 's': int(rng.integers(0, NR))} for j, m in enumerate(rng.choice(np.flatnonzero(per > 0), N, replace=False))]; print(f'\nnew review for a movie that is on {np.mean([L[:, b["m"]].sum() for b in B]):.1f} lists on average')
t, w = run(['INSERT INTO reviews SELECT %(i)s, %(m)s, votes, gen_random_uuid(), emb FROM reviews WHERE id = %(s)s'], B); out['reviews|new review'] = t; show('reviews', 'row and HNSW', t, w)
NEW = 'FROM lists l, reviews r WHERE l.movie = %(m)s AND r.id = %(i)s'; c.execute('CREATE INDEX IF NOT EXISTS lists_movie ON lists (movie)')
for k, s in (('column', f'INSERT INTO acl_code (principal, doc_id, code) SELECT l.principal, r.id, r.uid {NEW}'), ('id', f'INSERT INTO acl_uid SELECT l.principal, r.uid {NEW}'), ('bits', f'INSERT INTO acl_bit SELECT l.principal, r.id, binary_quantize(r.emb)::bit(768) {NEW}'),
             ('runs', f'INSERT INTO acl_runs_side SELECT l.principal, r.id, binary_quantize(r.emb)::bit(768) {NEW} ON CONFLICT DO NOTHING'), ('child_bits', 'INSERT INTO child_bit SELECT %(m)s, id, binary_quantize(emb)::bit(768) FROM reviews WHERE id = %(i)s'),
             ('movie_runs', 'UPDATE movie_runs x SET n = n + 1, ids = x.ids || int4send(r.id), codes = x.codes || substring(bit_send(binary_quantize(r.emb)::bit(768)) FROM 5) FROM reviews r WHERE r.id = %(i)s AND x.movie = %(m)s')):
    t, w = run([s], B); out[f'{k}|new review'] = t; show(k, 'codes on top', t, w)
np.savez(OUT, **out)
