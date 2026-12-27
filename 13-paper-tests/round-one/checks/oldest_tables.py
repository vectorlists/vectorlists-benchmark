"""Do the oldest arXiv tables follow from the committed loader and the kept tables?  The ids are made again from the codes with the loader's seed and compared with the table; the other tables are compared by joins.   usage: oldest_tables.py codes12.npz"""
import sys, numpy as np, psycopg
CO = sys.argv[1]; codes = np.load(CO)['codes']; n = len(codes); rng = np.random.default_rng(7); POS = [0, 1, 2, 3, 4, 5, 7, 9, 10, 11, 12, 13]; U = np.zeros((n, 16), np.uint8); U[:, POS] = codes
U[:, 6] = 0x80 | rng.integers(0, 16, n); U[:, 8] = 0x80 | rng.integers(0, 64, n); U[:, 14:] = rng.integers(0, 256, (n, 2))
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres', autocommit=True); c.execute("SET work_mem = '512MB'; SET max_parallel_workers_per_gather = 0")
cp = c.cursor()
with cp.copy("COPY (SELECT string_agg(uuid_send(id), ''::bytea ORDER BY old_id) FROM idmap) TO STDOUT (FORMAT binary)") as p: raw = b''.join(bytes(x) for x in p)
raw = raw[-2 - 16 * n:-2]; print('idmap: ids equal to those made again from the codes:', int((np.frombuffer(raw, np.uint8).reshape(n, 16) == U).all(1).sum()), 'of', n)
for name, s in (('docs = idmap joined with the main table', 'SELECT count(*) FROM docs d JOIN idmap m ON m.id = d.id AND m.old_id = d.old_id JOIN arxiv a ON a.id = d.old_id WHERE a.emb = d.emb'), ('acl = the plain list with the new ids', 'SELECT count(*) FROM acl x JOIN idmap m ON m.id = x.doc_id JOIN acl_int i ON i.principal = x.principal AND i.doc_id = m.old_id'), ('acl_code = the plain list with the code', 'SELECT count(*) FROM acl_code x JOIN idmap m ON m.old_id = x.doc_id AND m.id = x.code JOIN acl_int i ON i.principal = x.principal AND i.doc_id = x.doc_id')): print(name + ':', c.execute(s).fetchone()[0], 'rows agree')
