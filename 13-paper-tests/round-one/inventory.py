"""What is in the two databases, written down so that a table can be dropped and a later rebuild checked against it.
For every table and index: size on disk and definition; for every table also its row count and a fingerprint of its content (the sum over the rows of the first 60 bits of the md5 of all columns, so the order of the rows does not matter).
Also the server's version, extensions and every setting that is not a default.          usage: inventory.py reviews|arxiv OUT.txt [TABLE,TABLE,...]     with a list of tables only those are printed"""
import sys, psycopg
T, OUT = sys.argv[1:3]; ONLY = sys.argv[3].split(',') if len(sys.argv) > 3 else None
c = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={"more" if T == "reviews" else "postgres"}', autocommit=True); q = lambda s, *a: c.execute(s, a or None).fetchall()
c.execute("SET max_parallel_workers_per_gather = 2; SET work_mem = '256MB'"); L = []
if not ONLY:
    L += [q('SELECT version()')[0][0], 'extensions: ' + ', '.join(f'{a} {b}' for a, b in q('SELECT extname, extversion FROM pg_extension ORDER BY 1')), 'settings that are not defaults: ' + ', '.join(f'{a} = {b}{u or ""}' for a, b, u in q("SELECT name, setting, unit FROM pg_settings WHERE source IN ('configuration file', 'database', 'user', 'command line') AND name !~ 'file|directory|socket|lc_|TimeZone|timezone' ORDER BY 1")), '']
R = q("SELECT c.oid, c.relname, c.relpersistence, pg_relation_size(c.oid), pg_indexes_size(c.oid) FROM pg_class c WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' ORDER BY 2"); total = 0
for o, name, kind, size, ix in R:
    if ONLY and name not in ONLY: continue
    A = q("SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, a.attstorage, t.typsend::text FROM pg_attribute a JOIN pg_type t ON t.oid = a.atttypid WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum", o)
    row = ' || '.join(f"""coalesce({s}("{a}"), '\\x00'::bytea)""" for a, _, _, _, s in A)
    n, h = q(f'''SELECT count(*), mod(coalesce(sum(('x' || left(md5({row}), 15))::bit(60)::bigint::numeric), 0), 1152921504606846976) FROM "{name}"''')[0]; total += size + ix
    L.append(f'{name}: {n} rows, {size} bytes, indexes {ix} bytes, fingerprint {int(h):015x}{", unlogged" if kind == "u" else ""}'); L.append('    ' + ', '.join(f'{a} {t}{" NOT NULL" if nn else ""}{" PLAIN" if st == "p" and t == "bytea" else ""}' for a, t, nn, st, _ in A))
    L += [f'    {d.replace("public.", "").replace("CREATE ", "")}  [{b} bytes]' for d, b in q('SELECT pg_get_indexdef(indexrelid), pg_relation_size(indexrelid) FROM pg_index WHERE indrelid = %s ORDER BY 1', o)]
L.append(f'\n{sum(1 for r in R if not ONLY or r[1] in ONLY)} tables, {total / 2**20:.0f} MB with their indexes'); open(OUT, 'w').write('\n'.join(L) + '\n'); print(L[-1].strip())
