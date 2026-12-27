-- What knn_routed needs on top of the kit, for the table named by psql variable t: the size of every cell, and the counters readable by cell.
\set cells :t _cells
\set kit :t _kit
\set kn :t _kit_n
\set kni :t _kit_n_c
ALTER TABLE :cells ADD COLUMN IF NOT EXISTS n int;
UPDATE :cells c SET n = s.n FROM (SELECT cell, count(*) n FROM :kit GROUP BY cell) s WHERE s.cell = c.cell;
UPDATE :cells SET n = 0 WHERE n IS NULL;
CREATE INDEX IF NOT EXISTS :kni ON :kn (col, cell) INCLUDE (val, n);
VACUUM ANALYZE :cells; VACUUM ANALYZE :kn;
