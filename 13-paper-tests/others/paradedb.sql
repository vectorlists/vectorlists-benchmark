-- What ParadeDB needs for these tests: an index on the vectors, and one on the permission list.  Start Postgres with shared_preload_libraries = 'pg_search'.
-- psql -v set=arxiv -d postgres -f paradedb.sql      psql -v set=reviews -d more -f paradedb.sql       ParadeDB does not index half-precision vectors, so the reviews are copied at full precision.
\set ON_ERROR_STOP 1
\timing on
CREATE EXTENSION IF NOT EXISTS pg_search;
SET maintenance_work_mem = '2GB'; SET max_parallel_workers_per_gather = 0;
SELECT :'set' = 'arxiv' AS a \gset
\if :a
CREATE INDEX arxiv_vec ON arxiv USING paradedb (id, emb vector_cosine_ops) WITH (target_segment_count = 1);
CREATE TABLE acl_pdb AS SELECT (row_number() OVER (ORDER BY principal, doc_id))::int AS rid, principal, doc_id FROM acl_int ORDER BY principal, doc_id;
ALTER TABLE acl_pdb ADD PRIMARY KEY (rid);
CREATE INDEX acl_pdb_i ON acl_pdb USING paradedb (rid, principal, doc_id) WITH (target_segment_count = 1);
VACUUM (FREEZE, ANALYZE) acl_pdb; VACUUM (ANALYZE) arxiv;
\else
CREATE TABLE reviews_pdb (id int, movie int, emb vector(768)); ALTER TABLE reviews_pdb ALTER emb SET STORAGE PLAIN;
INSERT INTO reviews_pdb SELECT id, movie, emb::vector(768) FROM reviews;
ALTER TABLE reviews_pdb ADD PRIMARY KEY (id); CREATE INDEX reviews_pdb_vec ON reviews_pdb USING paradedb (id, movie, emb vector_cosine_ops) WITH (target_segment_count = 1);
CREATE TABLE lists_pdb AS SELECT (row_number() OVER (ORDER BY principal, movie))::int AS rid, principal, movie FROM lists ORDER BY principal, movie;
ALTER TABLE lists_pdb ADD PRIMARY KEY (rid);
CREATE INDEX lists_pdb_i ON lists_pdb USING paradedb (rid, principal, movie) WITH (target_segment_count = 1);
VACUUM (FREEZE, ANALYZE) lists_pdb; VACUUM (FREEZE, ANALYZE) reviews_pdb;
\endif
