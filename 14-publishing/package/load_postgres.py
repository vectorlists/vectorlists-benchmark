"""Rows, lists and index into Postgres.   python load_postgres.py <data folder> [stock] [each:MAX_ROWS]
Makes database <set> with docs(id, emb), acl(list, doc), and the packed-lists index bench. 'stock' adds pgvector's HNSW index over the table; 'each' one table with its own HNSW index per list of up to
MAX_ROWS rows. Prints times and sizes. The server needs the extensions vector and vectorlists installed."""
import sys, time, psycopg, numpy as np
from common import Data
D = Data(sys.argv[1]); opts = sys.argv[2:]; t0 = time.time(); say = lambda *x: print(f'{time.time() - t0:7.0f} s ', *x, flush=True); ty = 'halfvec' if D.half else 'vector'; ops = f"{ty}_{D.metric}_ops"
c = psycopg.connect(dbname='postgres', autocommit=True)
if not c.execute('SELECT 1 FROM pg_database WHERE datname = %s', (D.name,)).fetchone(): c.execute(f'CREATE DATABASE {D.name}')
c = psycopg.connect(dbname=D.name, autocommit=True); has = lambda t: c.execute('SELECT to_regclass(%s)', (t,)).fetchone()[0]
for e in ('vector', 'vectorlists'): c.execute(f'CREATE EXTENSION IF NOT EXISTS {e}')
c.execute("SET maintenance_work_mem = '2GB'"); size = lambda t: c.execute('SELECT pg_total_relation_size(%s::regclass)', (t,)).fetchone()[0]
if not has('docs'):
    c.execute(f'CREATE TABLE docs (id int NOT NULL, emb {ty}({D.d}) NOT NULL)'); w = 2 if D.half else 4
    if 2000 < w * D.d + 8 <= 8100: c.execute('ALTER TABLE docs ALTER emb SET STORAGE PLAIN')          # vectors of 2 to 8 kB: in the row, as pgvector's documentation shows; Postgres would put them into a side table
    rec = np.dtype([('n', '>i2'), ('l1', '>i4'), ('id', '>i4'), ('l2', '>i4'), ('dim', '>i2'), ('zero', '>i2'), ('x', '>f2' if D.half else '>f4', D.d)])
    with c.cursor().copy('COPY docs FROM STDIN (FORMAT binary)') as cp:
        cp.write(b'PGCOPY\n\xff\r\n\0' + bytes(8))
        for a in range(0, D.N, 20000): x = np.asarray(D.V[a:a + 20000]); r = np.zeros(len(x), rec); r['n'] = 2; r['l1'] = 4; r['id'] = np.arange(a, a + len(x)); r['l2'] = 4 + w * D.d; r['dim'] = D.d; r['x'] = x; cp.write(r.tobytes())
        cp.write(b'\xff\xff')
    c.execute('ALTER TABLE docs ADD PRIMARY KEY (id)'); c.execute('VACUUM ANALYZE docs'); say('rows loaded:', c.execute('SELECT count(*) FROM docs').fetchone()[0], 'size', size('docs'))
if not has('acl'):
    c.execute('CREATE TABLE acl (list int NOT NULL, doc int NOT NULL)'); rec = np.dtype([('n', '>i2'), ('l1', '>i4'), ('a', '>i4'), ('l2', '>i4'), ('b', '>i4')])
    with c.cursor().copy('COPY acl FROM STDIN (FORMAT binary)') as cp:
        cp.write(b'PGCOPY\n\xff\r\n\0' + bytes(8))
        for l, m in D.members.items(): r = np.zeros(len(m), rec); r['n'] = 2; r['l1'] = r['l2'] = 4; r['a'] = l; r['b'] = m; cp.write(r.tobytes())
        cp.write(b'\xff\xff')
    c.execute('ALTER TABLE acl ADD PRIMARY KEY (list, doc)'); c.execute('VACUUM ANALYZE acl'); say('memberships loaded:', c.execute('SELECT count(*) FROM acl').fetchone()[0], 'size', size('acl'))
if not c.execute("SELECT 1 FROM vectorlists.indexes WHERE name = 'bench'").fetchone():
    t = time.time(); c.execute("SELECT vectorlists.create_index('bench', 'docs', 'id', 'emb', 'acl', 'list', 'doc', metric => %s)", (D.metric,)); say(f'packed lists built in {time.time() - t:.0f} s')
    for r in c.execute("SELECT c.relname, pg_total_relation_size(c.oid) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'vectorlists' AND c.relkind = 'r' AND c.relname LIKE 'bench%' ORDER BY 2 DESC").fetchall(): say('   ', *r)
if 'stock' in opts and not has('docs_hnsw'): t = time.time(); c.execute(f'CREATE INDEX docs_hnsw ON docs USING hnsw (emb {ops})'); say(f'HNSW over the table built in {time.time() - t:.0f} s, size', size('docs_hnsw'))
for o in opts:
    if o.startswith('each:'):
        c.execute('CREATE SCHEMA IF NOT EXISTS each'); top = int(o[5:]); total = 0
        for l, m in D.members.items():
            if len(m) > top or has(f'each.l{l}'): continue
            t = time.time(); c.execute(f'CREATE TABLE each.l{l} AS SELECT d.* FROM acl JOIN docs d ON d.id = acl.doc WHERE acl.list = {l}'); c.execute(f'CREATE INDEX ON each.l{l} USING hnsw (emb {ops})'); c.execute(f'VACUUM ANALYZE each.l{l}'); total += size(f'each.l{l}')
            say(f'list {l}: {len(m)} rows, own table and index in {time.time() - t:.0f} s')
        say('one index per list, added storage:', total)
