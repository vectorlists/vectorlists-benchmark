-- Tables for the comparison of where the short code of a row's vector lives, when the filter is a permission list in its own table.
-- Needs arxiv, idmap, acl, acl_int (pg_ids_load.py), acl_code (pg_ids_baselines.py) and the extension of 08-coderuns (make && make install).
-- psql -v part=first -f four_designs.sql, then part = codes, bits and runs, which can run at the same time.  Before timing, VACUUM all of them again with nothing else running.
\set ON_ERROR_STOP 1
SET maintenance_work_mem = '1GB'; SET work_mem = '1GB'; SET max_parallel_workers_per_gather = 0;
\timing on
SELECT :'part' = 'first' AS f, :'part' = 'codes' AS c, :'part' = 'bits' AS b, :'part' = 'runs' AS r \gset
\if :f
CREATE EXTENSION IF NOT EXISTS coderuns;
CREATE UNLOGGED TABLE bitcodes AS SELECT id, binary_quantize(emb) AS b FROM arxiv;
ANALYZE bitcodes;
\endif
\if :c
-- (a) the code in its own table, as in Günther et al. 2019: row id, code (its first byte is the coarse cluster)
CREATE UNIQUE INDEX idmap_by_row ON idmap (old_id) INCLUDE (id);
CREATE UNIQUE INDEX idmap_by_cluster ON idmap (id) INCLUDE (old_id);
VACUUM (FREEZE, ANALYZE) idmap;
\endif
\if :b
-- (b2) a 1-bit code (48 bytes) in a column of the permission table; needs nothing but pgvector
CREATE TABLE acl_bit AS SELECT x.principal, x.doc_id, b.b::bit(384) AS code FROM acl_int x JOIN bitcodes b ON b.id = x.doc_id;
CREATE UNIQUE INDEX acl_bit_key ON acl_bit (principal, doc_id) INCLUDE (code);
VACUUM (FREEZE, ANALYZE) acl_bit;
\endif
\if :r
-- (d) packed runs of 1-bit codes, one run per 128 entries of a principal's list (the layout of 08-coderuns)
CREATE TABLE acl_runs (principal int NOT NULL, chunk int NOT NULL, n int NOT NULL, ids bytea NOT NULL, codes bytea NOT NULL);
ALTER TABLE acl_runs ALTER ids SET STORAGE PLAIN, ALTER codes SET STORAGE PLAIN;
INSERT INTO acl_runs SELECT principal, chunk, count(*), string_agg(int4send(doc_id), ''::bytea ORDER BY doc_id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY doc_id)
  FROM (SELECT x.principal, x.doc_id, b.b, (row_number() OVER (PARTITION BY x.principal ORDER BY x.doc_id) - 1) / 128 AS chunk FROM acl_int x JOIN bitcodes b ON b.id = x.doc_id) s
  GROUP BY principal, chunk ORDER BY principal, chunk;
ALTER TABLE acl_runs ADD PRIMARY KEY (principal, chunk);
VACUUM (FREEZE, ANALYZE) acl_runs;
\endif
