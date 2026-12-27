-- Two more kinds of key for the cell kit, built from the tables of E63 for the table named by psql variable t (arxiv or arxiv2m):
--   T_kitt  a date range, read by 30-day bucket:  key tb = ts / 2592000, as text
--   T_kitl  an array column, one row per (row, label)
\set kit :t _kit
\set kitt :t _kitt
\set kitl :t _kitl
\set kn :t _kit_n
\timing on
DROP TABLE IF EXISTS :kitt, :kitl;
CREATE TABLE :kitt AS SELECT id, (ts / 2592000)::text AS tb, ts, cell, b FROM :kit;
CREATE INDEX ON :kitt (tb, cell) INCLUDE (id, ts, b);
CREATE TABLE :kitl AS SELECT k.id, l.label, k.ts, k.cell, k.b FROM :kit k JOIN :t a USING (id), unnest(a.labels) AS l(label);
CREATE INDEX ON :kitl (label, cell) INCLUDE (id, ts, b);
DELETE FROM :kn WHERE col IN ('tb', 'label');
INSERT INTO :kn SELECT 'tb', tb, cell, count(*) FROM :kitt GROUP BY 2, 3 UNION ALL SELECT 'label', label, cell, count(*) FROM :kitl GROUP BY 2, 3;
VACUUM ANALYZE :kitt; VACUUM ANALYZE :kitl; VACUUM ANALYZE :kn;
\timing off
SELECT pg_size_pretty(pg_total_relation_size(:'kitt')) buckets_kit, pg_size_pretty(pg_total_relation_size(:'kitl')) labels_kit, (SELECT count(*) FROM :kitl) label_rows,
       (SELECT count(DISTINCT val) FROM :kn WHERE col = 'tb') buckets, (SELECT count(DISTINCT val) FROM :kn WHERE col = 'label') labels, pg_size_pretty(pg_total_relation_size(:'kn')) counters;
