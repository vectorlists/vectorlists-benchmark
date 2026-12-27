-- Worked example: keeping the cell kit in step with the main table by trigger, and a test that inserts, moves and deletes rows.
-- Main table kt (id, archive, cat, ts, emb): the first 100,000 rows of the arXiv test table.  Centres are reused from arxiv_cells.
-- Everything here is plain SQL; the only thing made outside SQL is the table of centres.
\set ON_ERROR_STOP on
DROP TABLE IF EXISTS kt, kt_cells, kt_kit, kt_kit_n CASCADE;
CREATE TABLE kt AS SELECT id, archive, cat, ts, emb FROM arxiv WHERE id < 100000; ALTER TABLE kt ADD PRIMARY KEY (id);
CREATE TABLE kt_cells AS SELECT * FROM arxiv_cells; ALTER TABLE kt_cells ADD PRIMARY KEY (cell);
CREATE INDEX kt_cells_h ON kt_cells USING hnsw (centre vector_l2_ops);      -- nearest centre in about 0.1 ms
CREATE TABLE kt_kit (id int PRIMARY KEY, archive text, cat text, ts int, cell int, b bit(384));
CREATE TABLE kt_kit_n (col text, val text, cell int, n int, PRIMARY KEY (col, val, cell));
\timing on
-- build in SQL: nearest centre and sign bits for every row, then the counters
INSERT INTO kt_kit SELECT k.id, k.archive, k.cat, k.ts, (SELECT c.cell FROM kt_cells c ORDER BY c.centre <-> k.emb LIMIT 1), binary_quantize(k.emb)::bit(384) FROM kt k;
INSERT INTO kt_kit_n SELECT 'archive', archive, cell, count(*) FROM kt_kit GROUP BY 2, 3 UNION ALL SELECT 'cat', cat, cell, count(*) FROM kt_kit GROUP BY 2, 3;
\timing off
CREATE INDEX kt_kit_archive ON kt_kit (archive, cell) INCLUDE (id, ts, b); CREATE INDEX kt_kit_cat ON kt_kit (cat, cell) INCLUDE (id, ts, b);
VACUUM ANALYZE kt_kit; VACUUM ANALYZE kt_kit_n; ANALYZE kt; ANALYZE kt_cells;

CREATE OR REPLACE FUNCTION kt_kit_sync() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c int; BEGIN
  IF TG_OP IN ('UPDATE', 'DELETE') THEN
    SELECT cell INTO c FROM kt_kit WHERE id = OLD.id;
    UPDATE kt_kit_n SET n = n - 1 WHERE (col = 'archive' AND val = OLD.archive AND cell = c) OR (col = 'cat' AND val = OLD.cat AND cell = c);
    IF TG_OP = 'DELETE' THEN DELETE FROM kt_kit WHERE id = OLD.id; RETURN OLD; END IF;
  END IF;
  IF TG_OP = 'INSERT' OR NEW.emb <> OLD.emb THEN SELECT k.cell INTO c FROM kt_cells k ORDER BY k.centre <-> NEW.emb LIMIT 1; END IF;
  IF TG_OP = 'INSERT' THEN INSERT INTO kt_kit VALUES (NEW.id, NEW.archive, NEW.cat, NEW.ts, c, binary_quantize(NEW.emb)::bit(384));
  ELSE UPDATE kt_kit SET archive = NEW.archive, cat = NEW.cat, ts = NEW.ts, cell = c, b = binary_quantize(NEW.emb)::bit(384) WHERE id = OLD.id; END IF;
  INSERT INTO kt_kit_n VALUES ('archive', NEW.archive, c, 1), ('cat', NEW.cat, c, 1) ON CONFLICT (col, val, cell) DO UPDATE SET n = kt_kit_n.n + 1;
  RETURN NEW;
END $$;
CREATE TRIGGER kt_kit_sync AFTER INSERT OR UPDATE OF archive, cat, ts, emb OR DELETE ON kt FOR EACH ROW EXECUTE FUNCTION kt_kit_sync();

-- checks: counters against a recount; kit rows against main rows; knn_cells against an exact query
CREATE OR REPLACE FUNCTION kt_check(label text) RETURNS TABLE (step text, counter_errors bigint, row_errors bigint, questions int, same_top10 numeric) LANGUAGE plpgsql AS $$
DECLARE ce bigint; re bigint; q record; got bigint[]; tru bigint[]; hit int := 0; nq int := 0; BEGIN
  SELECT count(*) INTO ce FROM (SELECT 'archive' col, archive val, cell, count(*)::int n FROM kt_kit GROUP BY 2, 3 UNION ALL SELECT 'cat', cat, cell, count(*)::int FROM kt_kit GROUP BY 2, 3) a
    FULL JOIN (SELECT * FROM kt_kit_n WHERE n <> 0) b USING (col, val, cell) WHERE a.n IS DISTINCT FROM b.n;
  SELECT count(*) INTO re FROM kt m FULL JOIN kt_kit k USING (id) WHERE m.id IS NULL OR k.id IS NULL OR m.cat <> k.cat OR m.archive <> k.archive OR m.ts <> k.ts OR k.b <> binary_quantize(m.emb)::bit(384);
  FOR q IN SELECT h.emb, c.cat FROM (SELECT emb, row_number() OVER () r FROM arxiv_h LIMIT 60) h JOIN (SELECT cat, row_number() OVER (ORDER BY count(*) DESC) r FROM kt GROUP BY cat) c ON c.r = 1 + (h.r % 12) LOOP
    SELECT array_agg(g.id ORDER BY g.id) INTO got FROM knn_cells('kt', q.emb, 10, 'cat', ARRAY[q.cat], 'true', 100000, 2000) g;
    SELECT array_agg(i ORDER BY i) INTO tru FROM (SELECT id::bigint i FROM kt WHERE cat = q.cat ORDER BY emb <=> q.emb LIMIT 10) s;
    nq := nq + 1; hit := hit + (SELECT count(*) FROM unnest(got) x WHERE x = ANY (tru)); END LOOP;
  RETURN QUERY SELECT label, ce, re, nq, round(hit::numeric / (10 * nq), 3); END $$;
SELECT * FROM kt_check('after build');
\timing on
\echo -- insert 2,000 rows with the trigger
INSERT INTO kt SELECT id, archive, cat, ts, emb FROM arxiv WHERE id BETWEEN 100000 AND 101999;
\echo -- move 1,000 rows to another category (an update of two filter columns)
UPDATE kt SET cat = 'zz.moved', archive = 'zz' WHERE id BETWEEN 5000 AND 5999;
\echo -- change the vector of 500 rows
UPDATE kt SET emb = a.emb FROM arxiv a WHERE kt.id BETWEEN 7000 AND 7499 AND a.id = kt.id + 200000;
\echo -- delete 1,000 rows
DELETE FROM kt WHERE id BETWEEN 9000 AND 9999;
\timing off
SELECT * FROM kt_check('after insert, move, re-embed, delete');
SELECT count(*) moved_rows_found FROM knn_cells('kt', (SELECT emb FROM arxiv_h LIMIT 1), 1000, 'cat', '{zz.moved}', 'true', 100000, 2000) g WHERE g.id BETWEEN 5000 AND 5999;
\echo -- the same four statements with the trigger off, for the cost of the kit alone
ALTER TABLE kt DISABLE TRIGGER kt_kit_sync;
\timing on
INSERT INTO kt SELECT id, archive, cat, ts, emb FROM arxiv WHERE id BETWEEN 102000 AND 103999;
UPDATE kt SET cat = 'zz.moved', archive = 'zz' WHERE id BETWEEN 15000 AND 15999;
UPDATE kt SET emb = a.emb FROM arxiv a WHERE kt.id BETWEEN 17000 AND 17499 AND a.id = kt.id + 200000;
DELETE FROM kt WHERE id BETWEEN 19000 AND 19999;
\timing off
