-- Packs runs straight from the main table, with no kit tables.  The cell of every row is written as 0, so the "near cells" path of
-- knn_runs is not available on a table built this way (call knn_runs with flat_max => 2000000000).
-- Key columns are fixed to this prototype's layout: cat, archive, labels[], ts (as 30-day buckets "tb").
-- Usage: psql -v t=arxiv_w -f direct.sql
\set runs :t _runs
\set runsn :t _runs_n
\timing on
CREATE EXTENSION IF NOT EXISTS coderuns;
CREATE TABLE :"runs" (col text NOT NULL, val text NOT NULL, chunk int NOT NULL, n int NOT NULL, ids bytea NOT NULL, codes bytea NOT NULL, tss bytea NOT NULL, cells bytea NOT NULL);
ALTER TABLE :"runs" ALTER ids SET STORAGE PLAIN, ALTER codes SET STORAGE PLAIN, ALTER tss SET STORAGE PLAIN, ALTER cells SET STORAGE PLAIN;
INSERT INTO :"runs" SELECT col, v, chunk, count(*), string_agg(int4send(id), ''::bytea ORDER BY id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY id),
    string_agg(int4send(ts), ''::bytea ORDER BY id), string_agg(int2send(0::int2), ''::bytea ORDER BY id)
  FROM (SELECT col, v, id, ts, b, (row_number() OVER (PARTITION BY col, v ORDER BY id) - 1) / 128 AS chunk
          FROM (SELECT id, ts, binary_quantize(emb) AS b, cat, archive, labels FROM :"t") a
               CROSS JOIN LATERAL (SELECT 'cat' AS col, a.cat AS v UNION ALL SELECT 'archive', a.archive UNION ALL SELECT 'tb', (a.ts / 2592000)::text
                                   UNION ALL SELECT 'label', l FROM unnest(a.labels) l) k) s
  GROUP BY col, v, chunk ORDER BY col, v, chunk;
ALTER TABLE :"runs" ADD PRIMARY KEY (col, val, chunk);
VACUUM ANALYZE :"runs";
CREATE TABLE :"runsn" AS SELECT col, val, sum(n)::bigint AS n FROM :"runs" GROUP BY col, val;
ALTER TABLE :"runsn" ADD PRIMARY KEY (col, val);
ANALYZE :"runsn";
\timing off
SELECT col, count(*) AS run_rows, sum(n) AS table_rows, count(DISTINCT val) AS vals FROM :"runs" GROUP BY col ORDER BY col;
SELECT pg_size_pretty(pg_total_relation_size(:'runs')) AS runs_size;
