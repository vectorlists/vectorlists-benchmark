"""Mint one version-8 UUID per row from its 12 code bytes plus 26 random bits; load docs(id, old_id, emb) and two permission tables:
acl(principal, doc_id uuid) for the coded ids and acl_int(principal, doc_id int) for the stock comparison.
usage: pg_ids_load.py SIMDIR CODES.npz UUIDS.npy"""
import sys, struct, time, numpy as np, psycopg
SIM, CO, OUT = sys.argv[1:4]; codes = np.load(CO)['codes']; n = len(codes); M = np.load(SIM + '/M.npy', mmap_mode='r'); rng = np.random.default_rng(7)
POS = [0, 1, 2, 3, 4, 5, 7, 9, 10, 11, 12, 13]; U = np.zeros((n, 16), np.uint8); U[:, POS] = codes
U[:, 6] = 0x80 | rng.integers(0, 16, n); U[:, 8] = 0x80 | rng.integers(0, 64, n); U[:, 14:] = rng.integers(0, 256, (n, 2))
print('distinct ids', len(np.unique(U.view('V16').ravel())), 'of', n); np.save(OUT, U)
def copy(c, sql, cols):
    m = len(cols[0]); w = [np.dtype(('u1', a.shape[1])) if a.dtype == np.uint8 else np.dtype('>i4') for a in cols]
    dt = np.dtype([('n', '>i2')] + [x for i, a in enumerate(cols) for x in ((f'l{i}', '>i4'), (f'v{i}', w[i]))]); B = np.zeros(m, dt); B['n'] = len(cols)
    for i, a in enumerate(cols): B[f'l{i}'] = 16 if a.dtype == np.uint8 else 4; B[f'v{i}'] = a
    with c.cursor().copy(sql) as cp:
        cp.write(b'PGCOPY\n\xff\r\n\0' + struct.pack('>ii', 0, 0)); raw = B.tobytes()
        for a in range(0, len(raw), 1 << 22): cp.write(raw[a:a + (1 << 22)])
        cp.write(struct.pack('>h', -1))
with psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres', autocommit=True) as c:
    t = time.time(); c.execute("SET maintenance_work_mem='1GB'; SET work_mem='256MB'; DROP TABLE IF EXISTS idmap, docs, acl, acl_int")
    c.execute('CREATE TABLE idmap (old_id int, id uuid)'); copy(c, 'COPY idmap FROM STDIN (FORMAT binary)', [np.arange(n, dtype=np.int32), U])
    c.execute('CREATE TABLE docs (id uuid NOT NULL, old_id int NOT NULL, emb vector(384) NOT NULL)')
    c.execute('INSERT INTO docs SELECT m.id, a.id, a.emb FROM arxiv a JOIN idmap m ON m.old_id = a.id'); print('docs filled', round(time.time() - t), 's', flush=True)
    c.execute('ALTER TABLE docs ADD PRIMARY KEY (id)'); print('primary key', round(time.time() - t), 's', flush=True)
    c.execute('CREATE TABLE acl (principal int NOT NULL, doc_id uuid NOT NULL); CREATE TABLE acl_int (principal int NOT NULL, doc_id int NOT NULL)')
    for f in range(len(M)):
        r = rng.permutation(np.flatnonzero(M[f])).astype(np.int32); p = np.full(len(r), f, np.int32)
        copy(c, 'COPY acl FROM STDIN (FORMAT binary)', [p, U[r]]); copy(c, 'COPY acl_int FROM STDIN (FORMAT binary)', [p, r])
    c.execute('ALTER TABLE acl ADD PRIMARY KEY (principal, doc_id); ALTER TABLE acl_int ADD PRIMARY KEY (principal, doc_id)')
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS arxiv_id ON arxiv (id)')
    for x in ('docs', 'acl', 'acl_int', 'arxiv'): c.execute(f'VACUUM (ANALYZE) {x}')
    print('permissions', round(time.time() - t), 's'); print(c.execute("SELECT relname, reltuples::bigint, pg_size_pretty(pg_relation_size(oid)) FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind IN ('r','i') ORDER BY 1").fetchall())
