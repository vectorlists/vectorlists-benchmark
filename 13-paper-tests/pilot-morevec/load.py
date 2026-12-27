"""Load MoReVec medium into Postgres: movies, reviews (half precision, in the data set's own order) and the movie lists; then the indexes a normal pgvector user would build.
reviews.uid is a version-8 UUID that carries the row's 12-byte code (design c); every other design ignores it.      usage: load.py DIR CODES.npz"""
import sys, struct, time, numpy as np, psycopg
D = sys.argv[1] + '/'; t = time.time(); m = np.load(D + 'movies-attributes.npz'); r = np.load(D + 'reviews-attributes.npz'); z = np.load(D + 'lists.npz'); V = np.load(D + 'reviews.npy', mmap_mode='r'); N, d = V.shape
codes = np.load(sys.argv[2])['codes']; rng = np.random.default_rng(7); U = np.zeros((N, 16), np.uint8); U[:, [0, 1, 2, 3, 4, 5, 7, 9, 10, 11, 12, 13]] = codes
U[:, 6] = 0x80 | rng.integers(0, 16, N); U[:, 8] = 0x80 | rng.integers(0, 64, N); U[:, 14:] = rng.integers(0, 256, (N, 2)); print('distinct ids', len(np.unique(U.view('V16').ravel())), 'of', N)
def copy(c, table, cols, step=50000):
    f = [('n', '>i2')]
    for i, (k, a) in enumerate(cols): f += [(f'l{i}', '>i4')] + ([(f'h{i}', '>i2', 2), (f'v{i}', '>f2', d)] if k == 'half' else [(f'v{i}', {'int': '>i4', 'real': '>f4', 'uuid': ('u1', 16)}[k])])
    with c.cursor().copy(f'COPY {table} FROM STDIN (FORMAT binary)') as cp:
        cp.write(b'PGCOPY\n\xff\r\n\0' + struct.pack('>ii', 0, 0))
        for s in range(0, len(cols[0][1]), step):
            e = min(s + step, len(cols[0][1])); b = np.zeros(e - s, np.dtype(f)); b['n'] = len(cols)
            for i, (k, a) in enumerate(cols):
                b[f'l{i}'] = 4 + 2 * d if k == 'half' else 16 if k == 'uuid' else 4; b[f'v{i}'] = a[s:e]
                if k == 'half': b[f'h{i}'][:, 0] = d
            cp.write(b.tobytes())
        cp.write(struct.pack('>h', -1))
def movies(c):      # a missing year is loaded as NULL, so that "year >= x" is false for it, as in questions.py
    with c.cursor().copy('COPY movies FROM STDIN') as cp:
        for i, (g, y, a, v) in enumerate(zip(m['genre'], m['year'], m['avgrating'], m['num_votes'])): cp.write_row((i, g.decode(), None if np.isnan(y) else float(y), float(a), float(v)))
with psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres', autocommit=True) as c0: c0.execute('CREATE DATABASE more')
with psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=more', autocommit=True) as c:
    c.execute("CREATE EXTENSION vector; CREATE EXTENSION idcode; CREATE EXTENSION coderuns; CREATE EXTENSION pg_prewarm; SET maintenance_work_mem = '4GB'; SET max_parallel_maintenance_workers = 3")
    c.execute('CREATE TABLE movies (movie int NOT NULL, genre text, year real, rating real, votes real); CREATE TABLE lists (principal int NOT NULL, movie int NOT NULL)')
    c.execute(f'CREATE TABLE reviews (id int NOT NULL, movie int NOT NULL, votes int, uid uuid NOT NULL, emb halfvec({d}) NOT NULL); ALTER TABLE reviews ALTER emb SET STORAGE PLAIN')
    movies(c); p, mv = np.nonzero(z['movies']); copy(c, 'lists', [('int', p), ('int', mv)])
    copy(c, 'reviews', [('int', np.arange(N)), ('int', z['review_movie']), ('int', r['total_votes']), ('uuid', U), ('half', V)]); print('rows loaded', round(time.time() - t), 's', flush=True)
    for i in (0, 777777, N - 1): e = np.array(c.execute('SELECT emb::text FROM reviews WHERE id = %s', (i,)).fetchone()[0].strip('[]').split(','), np.float32); assert np.abs(e - V[i]).max() < 1e-3, 'vector file and table disagree'
    c.execute('ALTER TABLE movies ADD PRIMARY KEY (movie); CREATE INDEX ON movies (genre, year); CREATE INDEX ON movies (year); CREATE INDEX ON movies (rating); CREATE INDEX ON movies (votes); ALTER TABLE lists ADD PRIMARY KEY (principal, movie); ALTER TABLE reviews ADD PRIMARY KEY (id); CREATE UNIQUE INDEX reviews_uid ON reviews (uid); CREATE INDEX reviews_movie ON reviews (movie)'); print('keys', round(time.time() - t), 's', flush=True)
    b = time.time(); c.execute('CREATE INDEX reviews_hnsw ON reviews USING hnsw (emb halfvec_cosine_ops)'); print('graph index built in', round(time.time() - b), 's', flush=True)
    for x in ('movies', 'lists', 'reviews'): c.execute(f'VACUUM (FREEZE, ANALYZE) {x}')
    print(c.execute("SELECT relname, reltuples::bigint, pg_size_pretty(pg_relation_size(oid)) FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'i') ORDER BY 1").fetchall())
