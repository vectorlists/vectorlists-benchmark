"""Does running the committed build scripts again give the same tables?  The present tables and their indexes are renamed to old_..., the script runs, and the contents are compared by the fingerprints of inventory.py.
usage: rebuild.py reviews|arxiv DIR codes|kit|pilot-codes|pilot-parent|vector          Nothing is dropped here.  `vector` only compares the content of reviews_fv, without writing it again."""
import sys, os, re, time, subprocess, tempfile, psycopg
T, D, STEP = sys.argv[1:4]; H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); DB = 'more' if T == 'reviews' else 'postgres'; t0 = time.time()
TABLES = {'codes': ['acl_code24', 'acl_code32'], 'kit': ['reviews_cells', 'reviews_kit', 'reviews_kit_n'] if T == 'reviews' else ['arxiv_cells', 'arxiv_kit', 'arxiv_kitt', 'arxiv_kitl', 'arxiv_kit_n', 'arxiv_bits'],
          'pilot-codes': ['rcode', 'acl_code', 'acl_uid'], 'pilot-parent': ['child_bit', 'movie_runs'], 'vector': ['reviews_fv']}[STEP]
c = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={DB}', autocommit=True)
seen = lambda text: {m[1]: (int(m[2]), m[3]) for m in re.finditer(r'^(\w+): (\d+) rows.*?fingerprint (\w+)', text, re.M)}
was = seen(open(f'{H}/results/tables-{T}.txt').read())
if STEP == 'vector':
    s = re.search(r"CREATE TABLE reviews_fv AS (SELECT .*?)'''", open(H + '/build.py').read(), re.S)[1]; c.execute("SET work_mem = '1GB'")
    n, h = c.execute(f"SELECT count(*), mod(sum(('x' || left(md5(coalesce(int4send(id), '\\x00'::bytea) || coalesce(halfvec_send(v), '\\x00'::bytea)), 15))::bit(60)::bigint::numeric), 1152921504606846976) FROM ({s}) y").fetchone(); now = {'reviews_fv': (n, f'{int(h):015x}')}
else:
    for t in TABLES:
        for (i,) in c.execute('SELECT indexrelid::regclass::text FROM pg_index WHERE indrelid = %s::regclass', (t,)).fetchall(): c.execute(f'ALTER INDEX {i} RENAME TO old_{i}')
        c.execute(f'ALTER TABLE {t} RENAME TO old_{t}')
    if STEP.startswith('pilot'): cmd = ['psql', '-h', '/var/run/postgresql', '-p', '5544', '-U', 'postgres', '-X', '-q', '-d', DB, '-v', 'part=' + STEP[6:], '-f', H + '/../pilot-morevec/designs.sql']
    else: cmd = [sys.executable, '-I', H + '/build.py', T, D, STEP]
    r = subprocess.run(cmd, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-600:]
    with tempfile.TemporaryDirectory() as d: subprocess.run([sys.executable, '-I', H + '/inventory.py', T, d + '/now.txt', ','.join(TABLES)], check=True, capture_output=True); now = seen(open(d + '/now.txt').read())
for t in TABLES: print(f'{T:8s} {t:14s} {now[t][0]:8d} rows, was {was[t][0]:8d}; content {"the same" if now[t] == was[t] else "DIFFERENT"}')
print(f'{T} {STEP}: {time.time() - t0:.0f} s', file=sys.stderr)
