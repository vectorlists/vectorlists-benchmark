-- Version 3 of the runs for the 1M benchmark layout: codes about the table's centre with two correction numbers per row (rabtop), and a
-- search function made of plain cached statements instead of statements put together at run time.
-- Usage: psql -v t=arxiv -f v3.sql      Creates T_centre, T_r3, T_r3_n and knn_v3_T(question, k, key column, values, lowest ts, filter text).
-- One question goes to at most one run set: up to small_max allowed rows the runs are read, above it knn_runs (its router) answers.
\set r3 :t _r3
\set r3n :t _r3_n
\set centre :t _centre
\set codes :t _codes
\timing on
SET paradedb.planner_warnings = 'off';
SET work_mem = '512MB';
SET temp_file_limit = '6GB';
DROP TABLE IF EXISTS :"r3", :"r3n", :"centre", :"codes";
CREATE TABLE :"centre" AS SELECT avg(emb) AS c FROM :"t";
-- one small row of codes per table row first, so that the packing below never sorts whole vectors
CREATE UNLOGGED TABLE :"codes" AS SELECT id, ts, cat, archive, labels, substring(bit_send(binary_quantize(z)) FROM 5) AS code, float4send(n2::real) || float4send((n2 / l1_distance(z, z - z))::real) AS corr
  FROM (SELECT id, ts, cat, archive, labels, emb - c AS z, -((emb - c) <#> (emb - c)) AS n2 FROM :"t", :"centre" OFFSET 0) y;
CREATE TABLE :"r3" (col text NOT NULL, val text NOT NULL, chunk int NOT NULL, n int NOT NULL, ids bytea NOT NULL, codes bytea NOT NULL, corr bytea NOT NULL, tss bytea NOT NULL);
ALTER TABLE :"r3" ALTER ids SET STORAGE PLAIN, ALTER codes SET STORAGE PLAIN, ALTER corr SET STORAGE PLAIN, ALTER tss SET STORAGE PLAIN;
INSERT INTO :"r3" SELECT col, v, chunk, count(*), string_agg(int4send(id), ''::bytea ORDER BY id), string_agg(code, ''::bytea ORDER BY id), string_agg(corr, ''::bytea ORDER BY id), string_agg(int4send(ts), ''::bytea ORDER BY id)
  FROM (SELECT k.col, k.v, a.id, a.ts, a.code, a.corr, (row_number() OVER (PARTITION BY k.col, k.v ORDER BY a.id) - 1) / 124 AS chunk
          FROM :"codes" a CROSS JOIN LATERAL (SELECT 'cat' AS col, a.cat AS v UNION ALL SELECT 'archive', a.archive UNION ALL SELECT 'tb', (a.ts / 2592000)::text UNION ALL SELECT 'label', l FROM unnest(a.labels) l) k) s
  GROUP BY col, v, chunk ORDER BY col, v, chunk;
DROP TABLE :"codes";
ALTER TABLE :"r3" ADD PRIMARY KEY (col, val, chunk);
CREATE TABLE :"r3n" AS SELECT col, val, sum(n)::bigint AS n FROM :"r3" GROUP BY col, val;
ALTER TABLE :"r3n" ADD PRIMARY KEY (col, val);
VACUUM ANALYZE :"r3";
VACUUM ANALYZE :"r3n";
SELECT format($f$
CREATE OR REPLACE FUNCTION %2$I(q vector, k int, keycol text, vals text[], lo int DEFAULT NULL, walk_pred text DEFAULT NULL, rerank int DEFAULT 100, small_max int DEFAULT 300000)
RETURNS TABLE (id int, dist float8, how text) LANGUAGE plpgsql AS $b$
DECLARE a bigint; best int4[]; qc bytea; BEGIN
  SELECT sum(r.n) INTO a FROM %3$I r WHERE r.col = keycol AND r.val = ANY (vals);
  IF a IS NULL THEN RETURN; END IF;
  IF a > small_max AND walk_pred IS NOT NULL THEN RETURN QUERY SELECT x.id::int, x.dist, x.how FROM knn_runs(%6$L, q, k, keycol::name, vals, lo => lo, walk_pred => walk_pred) x; RETURN; END IF;
  SELECT rabq((q - x.c)::real[]) INTO qc FROM %4$I x;
  IF lo IS NULL THEN SELECT rabtop(r.ids, r.codes, r.corr, qc, rerank, NULL::bytea, NULL::bytea) INTO best FROM %5$I r WHERE r.col = keycol AND r.val = ANY (vals);
  ELSE SELECT rabtop(r.ids, r.codes, r.corr, qc, rerank, r.tss, lo, NULL::int4) INTO best FROM %5$I r WHERE r.col = keycol AND r.val = ANY (vals); END IF;
  RETURN QUERY SELECT m.id, m.emb <=> q, 'runs'::text FROM %1$I m WHERE m.id = ANY (best) ORDER BY (m.emb <=> q) + 0 LIMIT k;
END $b$ $f$, :'t', 'knn_v3_'||:'t', :'t'||'_r3_n', :'t'||'_centre', :'t'||'_r3', :'t') \gexec
