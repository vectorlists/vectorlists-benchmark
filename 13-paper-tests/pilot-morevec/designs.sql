-- The tables of the compared designs.  psql -v part=lists first, then part = codes, bits, runs, parent (these can run at the same time), then VACUUM all again with nothing else running.
\set ON_ERROR_STOP 1
SET maintenance_work_mem = '1GB'; SET work_mem = '1GB'; SET max_parallel_workers_per_gather = 0;
\timing on
SELECT :'part' = 'lists' AS l, :'part' = 'codes' AS c, :'part' = 'bits' AS b, :'part' = 'runs' AS r, :'part' = 'parent' AS p \gset
\if :l
-- the permission list written out per review: one entry for every review a principal may read
CREATE TABLE acl_int AS SELECT l.principal, r.id AS doc_id FROM lists l JOIN reviews r ON r.movie = l.movie ORDER BY 1, 2;
ALTER TABLE acl_int ADD PRIMARY KEY (principal, doc_id);
CREATE UNLOGGED TABLE bitcodes AS SELECT id, movie, uid, binary_quantize(emb)::bit(768) AS b FROM reviews;
ANALYZE bitcodes; VACUUM (FREEZE, ANALYZE) acl_int;
\endif
\if :c
-- (a) 12-byte code in its own table; (b) in a column of the list; (c) inside the review's id
CREATE TABLE rcode AS SELECT id, uid AS code FROM bitcodes ORDER BY id;
CREATE UNIQUE INDEX rcode_by_row ON rcode (id) INCLUDE (code); CREATE UNIQUE INDEX rcode_by_cluster ON rcode (code) INCLUDE (id);
CREATE TABLE acl_code AS SELECT x.principal, x.doc_id, b.uid AS code FROM acl_int x JOIN bitcodes b ON b.id = x.doc_id;
CREATE INDEX acl_code_key ON acl_code (principal, code) INCLUDE (doc_id);
CREATE TABLE acl_uid AS SELECT x.principal, b.uid AS doc_id FROM acl_int x JOIN bitcodes b ON b.id = x.doc_id;
ALTER TABLE acl_uid ADD PRIMARY KEY (principal, doc_id);
\endif
\if :b
-- (b2) 1-bit code (96 bytes) in a column of the list; needs nothing but pgvector
CREATE TABLE acl_bit AS SELECT x.principal, x.doc_id, b.b AS code FROM acl_int x JOIN bitcodes b ON b.id = x.doc_id;
CREATE UNIQUE INDEX acl_bit_key ON acl_bit (principal, doc_id) INCLUDE (code);
\endif
\if :r
-- (d) packed runs of the 1-bit codes per principal; 80 to a run, the most that fit on one page
CREATE TABLE acl_runs (principal int NOT NULL, chunk int NOT NULL, n int NOT NULL, ids bytea NOT NULL, codes bytea NOT NULL);
ALTER TABLE acl_runs ALTER ids SET STORAGE PLAIN, ALTER codes SET STORAGE PLAIN;
INSERT INTO acl_runs SELECT principal, chunk, count(*), string_agg(int4send(doc_id), ''::bytea ORDER BY doc_id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY doc_id)
  FROM (SELECT x.principal, x.doc_id, b.b, (row_number() OVER (PARTITION BY x.principal ORDER BY x.doc_id) - 1) / 80 AS chunk FROM acl_int x JOIN bitcodes b ON b.id = x.doc_id) s
  GROUP BY principal, chunk ORDER BY principal, chunk;
ALTER TABLE acl_runs ADD PRIMARY KEY (principal, chunk);
\endif
\if :p
-- the list stays per movie (table lists) and the codes are stored once, next to the reviews' foreign key:  (e) as a column of a covering index;  (f) packed, one row per movie
CREATE TABLE child_bit AS SELECT movie, id, b AS code FROM bitcodes ORDER BY movie, id;
CREATE UNIQUE INDEX child_bit_key ON child_bit (movie, id) INCLUDE (code);
CREATE TABLE movie_runs (movie int NOT NULL, n int NOT NULL, ids bytea NOT NULL, codes bytea NOT NULL);
ALTER TABLE movie_runs ALTER ids SET STORAGE PLAIN, ALTER codes SET STORAGE PLAIN;
INSERT INTO movie_runs SELECT movie, count(*), string_agg(int4send(id), ''::bytea ORDER BY id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY id) FROM bitcodes GROUP BY movie ORDER BY movie;
ALTER TABLE movie_runs ADD PRIMARY KEY (movie);
\endif
