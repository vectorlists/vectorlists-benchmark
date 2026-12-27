-- Packs a table's 1-bit codes into runs: one row per filter value and chunk of 128 rows, rows ordered by cell.
-- Built here from the kit tables of 07-sql-guard (T_kit, T_kitt, T_kitl); a real version would build from the main table.
-- Usage: psql -v t=arxiv -f runs.sql
\set runs :t _runs
\set kit :t _kit
\set kitt :t _kitt
\set kitl :t _kitl
\timing on
CREATE EXTENSION IF NOT EXISTS coderuns;
DROP TABLE IF EXISTS :"runs";
CREATE TABLE :"runs" (col text NOT NULL, val text NOT NULL, chunk int NOT NULL, n int NOT NULL, ids bytea NOT NULL, codes bytea NOT NULL, tss bytea NOT NULL, cells bytea NOT NULL);
ALTER TABLE :"runs" ALTER ids SET STORAGE PLAIN, ALTER codes SET STORAGE PLAIN, ALTER tss SET STORAGE PLAIN, ALTER cells SET STORAGE PLAIN;
INSERT INTO :"runs" SELECT 'cat', v, chunk, count(*), string_agg(int4send(id), ''::bytea ORDER BY cell, id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY cell, id),
    string_agg(int4send(ts), ''::bytea ORDER BY cell, id), string_agg(int2send(cell::int2), ''::bytea ORDER BY cell, id)
  FROM (SELECT cat AS v, cell, id, ts, b, (row_number() OVER (PARTITION BY cat ORDER BY cell, id) - 1) / 128 AS chunk FROM :"kit") s GROUP BY v, chunk ORDER BY v, chunk;
INSERT INTO :"runs" SELECT 'archive', v, chunk, count(*), string_agg(int4send(id), ''::bytea ORDER BY cell, id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY cell, id),
    string_agg(int4send(ts), ''::bytea ORDER BY cell, id), string_agg(int2send(cell::int2), ''::bytea ORDER BY cell, id)
  FROM (SELECT archive AS v, cell, id, ts, b, (row_number() OVER (PARTITION BY archive ORDER BY cell, id) - 1) / 128 AS chunk FROM :"kit") s GROUP BY v, chunk ORDER BY v, chunk;
INSERT INTO :"runs" SELECT 'tb', v, chunk, count(*), string_agg(int4send(id), ''::bytea ORDER BY cell, id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY cell, id),
    string_agg(int4send(ts), ''::bytea ORDER BY cell, id), string_agg(int2send(cell::int2), ''::bytea ORDER BY cell, id)
  FROM (SELECT tb AS v, cell, id, ts, b, (row_number() OVER (PARTITION BY tb ORDER BY cell, id) - 1) / 128 AS chunk FROM :"kitt") s GROUP BY v, chunk ORDER BY v, chunk;
INSERT INTO :"runs" SELECT 'label', v, chunk, count(*), string_agg(int4send(id), ''::bytea ORDER BY cell, id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY cell, id),
    string_agg(int4send(ts), ''::bytea ORDER BY cell, id), string_agg(int2send(cell::int2), ''::bytea ORDER BY cell, id)
  FROM (SELECT label AS v, cell, id, ts, b, (row_number() OVER (PARTITION BY label ORDER BY cell, id) - 1) / 128 AS chunk FROM :"kitl") s GROUP BY v, chunk ORDER BY v, chunk;
ALTER TABLE :"runs" ADD PRIMARY KEY (col, val, chunk);
VACUUM ANALYZE :"runs";
\set runsn :t _runs_n
DROP TABLE IF EXISTS :"runsn";
CREATE TABLE :"runsn" AS SELECT col, val, sum(n)::bigint AS n FROM :"runs" GROUP BY col, val;
ALTER TABLE :"runsn" ADD PRIMARY KEY (col, val);
ANALYZE :"runsn";
\timing off
SELECT col, count(*) AS run_rows, sum(n) AS table_rows, count(DISTINCT val) AS vals FROM :"runs" GROUP BY col ORDER BY col;
SELECT pg_size_pretty(pg_total_relation_size(:'runs')) AS runs_size, pg_size_pretty(pg_relation_size(:'runs')) AS heap;
