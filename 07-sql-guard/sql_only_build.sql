-- The kit built with SQL alone: the centres are a random sample of the table's own rows (no k-means, nothing outside the database).
-- A view named arxiv_s stands in for the main table, so the result can be raced against the k-means kit on the same rows (E68).
-- psql -v ncells=2000 -f sql_only_build.sql
\set ON_ERROR_STOP on
DROP VIEW IF EXISTS arxiv_s, arxiv_s_f, arxiv_s_fq CASCADE; DROP TABLE IF EXISTS arxiv_s_cells, arxiv_s_kit, arxiv_s_kit_n, arxiv_s_kitt, arxiv_s_kitl CASCADE;
CREATE VIEW arxiv_s AS SELECT * FROM arxiv; CREATE VIEW arxiv_s_f AS SELECT * FROM arxiv_f; CREATE VIEW arxiv_s_fq AS SELECT * FROM arxiv_fq;
\timing on
-- centres: ncells rows picked by a hash of the id
CREATE TABLE arxiv_s_cells AS SELECT (row_number() OVER () - 1)::int AS cell, emb AS centre FROM (SELECT emb FROM arxiv ORDER BY md5(id::text || 'centres') LIMIT :ncells) s;
ALTER TABLE arxiv_s_cells ADD PRIMARY KEY (cell);
CREATE INDEX arxiv_s_cells_h ON arxiv_s_cells USING hnsw (centre vector_l2_ops);     -- only to find each row's nearest centre quickly
ANALYZE arxiv_s_cells;
-- every row: its nearest centre and its sign bits
CREATE TABLE arxiv_s_kit AS SELECT a.id, a.archive, a.cat, a.ts, (SELECT c.cell FROM arxiv_s_cells c ORDER BY c.centre <-> a.emb LIMIT 1) AS cell, binary_quantize(a.emb)::bit(384) AS b FROM arxiv a;
CREATE INDEX arxiv_s_kit_archive ON arxiv_s_kit (archive, cell) INCLUDE (id, ts, b);
CREATE INDEX arxiv_s_kit_cat ON arxiv_s_kit (cat, cell) INCLUDE (id, ts, b);
CREATE TABLE arxiv_s_kit_n AS SELECT 'archive'::text AS col, archive AS val, cell, count(*)::int AS n FROM arxiv_s_kit GROUP BY 2, 3 UNION ALL SELECT 'cat', cat, cell, count(*)::int FROM arxiv_s_kit GROUP BY 2, 3;
CREATE INDEX arxiv_s_kit_n_i ON arxiv_s_kit_n (col, val) INCLUDE (cell, n);
VACUUM ANALYZE arxiv_s_kit; VACUUM ANALYZE arxiv_s_kit_n;
\timing off
DROP INDEX arxiv_s_cells_h;      -- the queries rank the centres by a plain scan
INSERT INTO rtruth SELECT 'arxiv_s', fname, qid, k, d FROM rtruth WHERE tab = 'arxiv' AND NOT EXISTS (SELECT 1 FROM rtruth WHERE tab = 'arxiv_s');
SELECT count(*) cells, min(n), percentile_cont(.5) WITHIN GROUP (ORDER BY n) median, max(n) FROM (SELECT cell, count(*) n FROM arxiv_s_kit GROUP BY 1) s;
SELECT 'k-means' kit, count(*) cells, min(n), percentile_cont(.5) WITHIN GROUP (ORDER BY n) median, max(n) FROM (SELECT cell, count(*) n FROM arxiv_kit GROUP BY 1) s;
