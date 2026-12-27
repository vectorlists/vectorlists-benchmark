"""What round one needs beside the tables of 11-deep-think/study/ids (arXiv) and 13-paper-tests/pilot-morevec (reviews).
keys     arXiv: ordinary indexes on the filter columns;  both: list sizes, the 256 fixed rows of the safety switch, the SQL functions
kit      07-sql-guard: k-means cells, the narrow tables keyed by (filter value, cell) and their counters;  arXiv: the narrow table of 1-bit codes for knn_guard
runs     08-coderuns, version 3 codes (centre and two correction numbers per row): one run set per list, one per parent (movie, or arXiv category with the date)
codes    24- and 32-byte residual codes in a column of the list          cellmap  the index of 05-cellmap          vector  06-filter-codes on VectorChord
usage: build.py reviews|arxiv DIR PART[,PART...]          DIR holds vectors.npy, preds.json (arXiv) and codes32.npz.  Run `vacuum` last, with nothing else running."""
import sys, os, re, json, time, numpy as np, psycopg
T, D = sys.argv[1:3]; PARTS = sys.argv[3].split(','); HERE = os.path.dirname(os.path.abspath(__file__)); UP = HERE + '/../..'; REV = T == 'reviews'; DIM = 768 if REV else 384
c = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={"more" if REV else "postgres"}', autocommit=True)
def do(s): t = time.time(); c.execute(s); print(f'{time.time() - t:7.1f} s  {" ".join(s.split())[:120]}', flush=True)
def script(p): c.execute(open(p).read()); print('          ', os.path.basename(p), flush=True)
def copy(into, rows, types):
    with c.cursor().copy(f'COPY {into} FROM STDIN (FORMAT binary)') as f: f.set_types(types); [f.write_row(r) for r in rows]
do("SET maintenance_work_mem = '1GB'; SET work_mem = '1GB'; SET max_parallel_workers_per_gather = 0")
if 'keys' in PARTS:
    if not REV: [do(s) for s in ('CREATE INDEX arxiv_cat ON arxiv (cat)', 'CREATE INDEX arxiv_archive_ts ON arxiv (archive, ts)', 'CREATE INDEX arxiv_ts ON arxiv (ts)', 'CREATE INDEX arxiv_labels ON arxiv USING gin (labels)')]
    do('CREATE TABLE list_sizes AS SELECT principal, count(*)::int AS n FROM acl_int GROUP BY 1'); do('ALTER TABLE list_sizes ADD PRIMARY KEY (principal)')
    do(f'CREATE TABLE {T}_sample256 AS SELECT id, emb FROM {T} ORDER BY ((id::bigint * 2654435761) % 2147483647) LIMIT 256')
    [script(p) for p in (HERE + '/switch.sql', UP + '/07-sql-guard/guard.sql', UP + '/07-sql-guard/cells.sql', UP + '/06-filter-codes/filtervec.sql')]
if 'kit' in PARTS:
    import torch; V = np.load(D + '/vectors.npy', mmap_mode='r'); n = len(V); C = int(2 * np.sqrt(n)); g = np.random.default_rng(1); X = torch.from_numpy(np.array(V[np.sort(g.choice(n, C * 48, replace=False))], 'f4')); cen = X[torch.from_numpy(g.choice(len(X), C, replace=False))].clone(); t = time.time()
    near = lambda x: ((cen * cen).sum(1) - 2 * x @ cen.T).argmin(1)
    for _ in range(6):
        a = torch.cat([near(x) for x in X.split(20000)]); m = torch.bincount(a, minlength=C).float(); s = torch.zeros(C, DIM).index_add_(0, a, X); cen = torch.where((m > 0)[:, None], s / m.clamp(min=1)[:, None], X[torch.randint(len(X), (C,))])
    cell = np.concatenate([near(torch.from_numpy(np.array(V[i:i + 20000], 'f4'))).numpy() for i in range(0, n, 20000)]); size = np.bincount(cell, minlength=C); print(f'{time.time() - t:7.1f} s  {C} cells, largest {size.max()}, empty {(size == 0).sum()}', flush=True)
    do(f'CREATE TABLE {T}_cells (cell int PRIMARY KEY, centre vector({DIM}), n int)'); do('CREATE UNLOGGED TABLE row_cell (id int, cell int)')
    with c.cursor().copy(f'COPY {T}_cells FROM STDIN') as f: [f.write_row((i, '[' + ','.join(f'{x:.6g}' for x in v) + ']', int(size[i]))) for i, v in enumerate(cen.numpy())]
    copy('row_cell', zip(range(n), cell.tolist()), ['int4', 'int4']); do('ANALYZE row_cell')
    if REV:
        do('CREATE TABLE reviews_kit AS SELECT x.doc_id AS id, x.principal::text AS principal, r.cell, b.b FROM acl_int x JOIN row_cell r ON r.id = x.doc_id JOIN bitcodes b ON b.id = x.doc_id')
        do('CREATE INDEX reviews_kit_key ON reviews_kit (principal, cell) INCLUDE (id, b)'); do("CREATE TABLE reviews_kit_n AS SELECT 'principal'::text AS col, principal AS val, cell, count(*)::int AS n FROM reviews_kit GROUP BY 2, 3")
    else:
        do('CREATE TABLE arxiv_kit AS SELECT a.id, a.archive, a.cat, a.ts, r.cell, b.b::bit(384) AS b FROM arxiv a JOIN row_cell r USING (id) JOIN bitcodes b USING (id)')
        [do(f'CREATE INDEX arxiv_kit_{k} ON arxiv_kit ({k}, cell) INCLUDE (id, ts, b)') for k in ('archive', 'cat')]
        do('CREATE TABLE arxiv_kitt AS SELECT id, (ts / 2592000)::text AS tb, ts, cell, b FROM arxiv_kit'); do('CREATE INDEX arxiv_kitt_key ON arxiv_kitt (tb, cell) INCLUDE (id, ts, b)')
        do('CREATE TABLE arxiv_kitl AS SELECT k.id, l.label, k.ts, k.cell, k.b FROM arxiv_kit k JOIN arxiv a USING (id), unnest(a.labels) AS l(label)'); do('CREATE INDEX arxiv_kitl_key ON arxiv_kitl (label, cell) INCLUDE (id, ts, b)')
        do('CREATE TABLE arxiv_kit_n AS ' + ' UNION ALL '.join(f"SELECT '{k}'::text AS col, {k} AS val, cell, count(*)::int AS n FROM {t} GROUP BY 2, 3" for k, t in (('archive', 'arxiv_kit'), ('cat', 'arxiv_kit'), ('tb', 'arxiv_kitt'), ('label', 'arxiv_kitl'))))
        do('CREATE TABLE arxiv_bits AS SELECT a.id, a.archive, a.cat, a.labels, a.ts, b.b::bit(384) AS b FROM arxiv a JOIN bitcodes b USING (id)')
        [do(f'CREATE INDEX arxiv_bits_{k} ON arxiv_bits {x}') for k, x in (('cat', '(cat)'), ('archive_ts', '(archive, ts)'), ('ts', '(ts)'), ('labels', 'USING gin (labels)'))]
    do(f'CREATE INDEX {T}_kit_n_i ON {T}_kit_n (col, val) INCLUDE (cell, n)'); do(f'CREATE INDEX {T}_kit_n_c ON {T}_kit_n (col, cell) INCLUDE (val, n)'); do('DROP TABLE row_cell')
if 'runs' in PARTS:
    more = 'movie' if REV else 'cat, ts'; do(f'CREATE TABLE centre AS SELECT avg(emb)::vector({DIM}) AS c FROM {T}')
    do(f'''CREATE UNLOGGED TABLE codes3 AS SELECT id, {more}, substring(bit_send(binary_quantize(z)) FROM 5) AS code, float4send(n2::real) || float4send((n2 / l1_distance(z, z - z))::real) AS corr
           FROM (SELECT id, {more}, emb::vector({DIM}) - c AS z, -((emb::vector({DIM}) - c) <#> (emb::vector({DIM}) - c)) AS n2 FROM {T}, centre OFFSET 0) y'''); do('ANALYZE codes3')
    def pack(name, key, typ, source, each, ts=False):
        cols = ['ids', 'codes', 'corr'] + ['tss'] * ts; agg = {'ids': 'int4send(id)', 'codes': 'code', 'corr': 'corr', 'tss': 'int4send(ts)'}
        do(f'CREATE TABLE {name} ({key} {typ} NOT NULL, chunk int NOT NULL, n int NOT NULL, {", ".join(x + " bytea NOT NULL" for x in cols)})'); do(f'ALTER TABLE {name} ' + ', '.join(f'ALTER {x} SET STORAGE PLAIN' for x in cols))
        do(f'''INSERT INTO {name} SELECT part, chunk, count(*), {", ".join(f"string_agg({agg[x]}, ''::bytea ORDER BY id)" for x in cols)}
               FROM (SELECT {key} AS part, k.*, (row_number() OVER (PARTITION BY {key} ORDER BY id) - 1) / {each} AS chunk FROM {source}) s GROUP BY part, chunk ORDER BY part, chunk'''); do(f'ALTER TABLE {name} ADD PRIMARY KEY ({key}, chunk)')
    pack('acl_r3', 'principal', 'int', 'acl_int x JOIN codes3 k ON k.id = x.doc_id', 74 if REV else 132)
    if REV: pack('movie_r3', 'pmovie', 'int', '(SELECT movie AS pmovie, * FROM codes3) k', 74)
    else:
        pack('cat_r3', 'pcat', 'text', '(SELECT cat AS pcat, * FROM codes3) k', 124, True); do('CREATE TABLE cat_lists (principal int, cat text, lo int, PRIMARY KEY (principal, cat))')
        for f, p in enumerate(json.load(open(D + '/preds.json'))):
            if p.startswith('labels'): continue
            m = re.search(r'ts >= (\d+)', p); w = re.sub(r'(^| AND )ts >= \d+', '', p) or 'true'; c.execute(f'INSERT INTO cat_lists SELECT {f}, cat, {m[1] if m else "NULL"} FROM (SELECT DISTINCT cat, archive FROM arxiv) x WHERE {w}')
    do('DROP TABLE codes3')
if 'codes' in PARTS:
    do('CREATE EXTENSION IF NOT EXISTS longcode'); z = np.load(D + '/codes32.npz')['codes']; do('CREATE UNLOGGED TABLE longcodes (id int, code bytea)'); copy('longcodes', ((i, x.tobytes()) for i, x in enumerate(z)), ['int4', 'bytea']); do('ANALYZE longcodes')
    for b in (24, 32): do(f'CREATE TABLE acl_code{b} AS SELECT x.principal, x.doc_id, substring(l.code FROM 1 FOR {b}) AS code FROM acl_int x JOIN longcodes l ON l.id = x.doc_id'); do(f'CREATE INDEX acl_code{b}_key ON acl_code{b} (principal, code) INCLUDE (doc_id)')
    do('DROP TABLE longcodes')
if 'cellmap' in PARTS:
    do('CREATE EXTENSION IF NOT EXISTS cellmap')
    if REV: do('CREATE OPERATOR CLASS halfvec_cosine_ops FOR TYPE halfvec USING cellmap AS OPERATOR 1 <=> (halfvec, halfvec) FOR ORDER BY float_ops, FUNCTION 1 (halfvec, halfvec) cellmap_metric_cosine()')
    do(f'CREATE INDEX {T}_cellmap ON {T} USING cellmap (emb {"halfvec" if REV else "vector"}_cosine_ops)')
if 'vector' in PARTS:
    do('CREATE EXTENSION IF NOT EXISTS vchord'); opt = f"WITH (options = $o$ residual_quantization = true\n[build.internal]\nlists = [{2400 if REV else 2000}]\nbuild_threads = 4 $o$)"
    if REV:
        do('''CREATE TABLE reviews_fv AS SELECT r.id, (r.emb::vector(768) || fv_tags(coalesce(t.tags, '{}'), (SELECT array_agg(principal::text ORDER BY principal) FROM list_sizes), 1.5::real, 9))::halfvec(792) AS v
              FROM reviews r LEFT JOIN (SELECT doc_id, array_agg(principal::text) AS tags FROM acl_int GROUP BY 1) t ON t.doc_id = r.id'''); do(f'CREATE INDEX reviews_fv_v ON reviews_fv USING vchordrq (v halfvec_l2_ops) {opt}')
    else: do(f'CREATE INDEX arxiv_fv ON arxiv USING vchordrq (((fv_row(emb, 32, 1.5::real, archive, cat))::vector(448)) vector_l2_ops) {opt}')
if 'vacuum' in PARTS:
    for (t,) in c.execute("SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'").fetchall(): c.execute(f'VACUUM (FREEZE, ANALYZE) {t}')
    bad = c.execute("SELECT relname, relallvisible, relpages FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' AND relallvisible < .995 * relpages").fetchall(); print('not fully visible:', bad)
print('built', T, ' '.join(PARTS), flush=True)
