-- A write path for the packed runs (pattern 25, "sediment layers", of 05-cellmap/record/patterns.md).
--   T_runs_new   one unpacked row per (key value, table row) written since the last fold.  A question reads it next to the packed runs.
--   runs_sync()  row trigger on the main table.  An insert adds loose rows.  An update adds loose rows for the key values that changed
--                (for all of them when the vector changed).  A delete adds nothing.
--   Stale entries: a packed entry whose row has moved, changed or gone is left where it is.  knn_runs(loose => true) re-checks the filter
--                on the main table when it re-ranks, so a stale entry can waste a re-rank slot but can never be returned.
--   runs_fold    packs the loose rows into new chunks behind the existing ones.
--   runs_repack  rebuilds one value's runs from the main table, which also drops its stale entries.
-- Fixed to this prototype's layout (cat, archive, labels[], ts, emb, id).  Usage: psql -v t=arxiv_w -f writes.sql
\set new :t _runs_new
\set newid :t _runs_new_id
CREATE TABLE IF NOT EXISTS :"new" (col text NOT NULL, val text NOT NULL, id int NOT NULL, code bytea NOT NULL, ts int NOT NULL, PRIMARY KEY (col, val, id));
CREATE INDEX IF NOT EXISTS :"newid" ON :"new" (id);

CREATE OR REPLACE FUNCTION runs_sync() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE newt text := TG_TABLE_NAME || '_runs_new'; code bytea; allk bool; BEGIN
  IF TG_OP = 'DELETE' THEN EXECUTE format('DELETE FROM %I WHERE id = $1', newt) USING OLD.id; RETURN NULL; END IF;
  code := substring(bit_send(binary_quantize(NEW.emb)) FROM 5);
  IF TG_OP = 'INSERT' THEN
    EXECUTE format($f$INSERT INTO %I SELECT k, v, $1, $2, $3 FROM (VALUES ('cat', $4), ('archive', $5), ('tb', $6)) x(k, v)
                      UNION ALL SELECT 'label', l, $1, $2, $3 FROM unnest($7) l$f$, newt)
      USING NEW.id, code, NEW.ts, NEW.cat, NEW.archive, (NEW.ts / 2592000)::text, NEW.labels;
    RETURN NULL; END IF;
  allk := NEW.emb IS DISTINCT FROM OLD.emb OR NEW.id <> OLD.id OR NEW.ts <> OLD.ts;
  IF allk THEN       -- the vector, the id or the date changed: every key value needs a fresh loose row
    EXECUTE format('DELETE FROM %I WHERE id = $1', newt) USING OLD.id;
    EXECUTE format($f$INSERT INTO %I SELECT k, v, $1, $2, $3 FROM (VALUES ('cat', $4), ('archive', $5), ('tb', $6)) x(k, v)
                      UNION ALL SELECT 'label', l, $1, $2, $3 FROM unnest($7) l$f$, newt)
      USING NEW.id, code, NEW.ts, NEW.cat, NEW.archive, (NEW.ts / 2592000)::text, NEW.labels;
  ELSE               -- only key values changed: drop the loose rows of values the row no longer has, add loose rows for the values it gained
    EXECUTE format($f$DELETE FROM %I WHERE id = $1 AND ((col = 'cat' AND val <> $2) OR (col = 'archive' AND val <> $3) OR (col = 'label' AND val <> ALL ($4)))$f$, newt)
      USING OLD.id, NEW.cat, NEW.archive, NEW.labels;
    EXECUTE format($f$INSERT INTO %I SELECT k, v, $1, $2, $3 FROM (SELECT 'cat', $4 WHERE $4 IS DISTINCT FROM $6 UNION ALL SELECT 'archive', $5 WHERE $5 IS DISTINCT FROM $7
                      UNION ALL SELECT 'label', l FROM unnest($8) l WHERE l <> ALL ($9)) x(k, v) ON CONFLICT DO NOTHING$f$, newt)
      USING NEW.id, code, NEW.ts, NEW.cat, NEW.archive, OLD.cat, OLD.archive, NEW.labels, OLD.labels;
  END IF;
  RETURN NULL; END $$;

-- One statement, so one moment in time: exactly the loose rows deleted here are the ones packed.  As first written (E75) the fold
-- was three statements, and with writers running a loose row committed between the first and the last was deleted unpacked (E80).
-- SKIP LOCKED leaves a loose row that a writer is touching right now for the next fold, so a fold never waits on a writer.
-- The advisory lock allows one fold or repack per table at a time: chunk numbers are handed out from the current maximum.
CREATE OR REPLACE PROCEDURE runs_fold(prefix text) LANGUAGE plpgsql AS $$
DECLARE has_cells bool := to_regclass(prefix || '_cells') IS NOT NULL; BEGIN
  PERFORM pg_advisory_xact_lock(hashtext('coderuns ' || prefix));
  EXECUTE format($f$WITH moved AS (DELETE FROM %2$I w USING (SELECT ctid FROM %2$I FOR UPDATE SKIP LOCKED) l WHERE w.ctid = l.ctid RETURNING w.col, w.val, w.id, w.code, w.ts),
      packed AS (INSERT INTO %1$I SELECT s.col, s.val, s.base + s.chunk, count(*), string_agg(int4send(s.id), ''::bytea ORDER BY s.id), string_agg(s.code, ''::bytea ORDER BY s.id),
          string_agg(int4send(s.ts), ''::bytea ORDER BY s.id), string_agg(int2send(coalesce(s.cell, 0)::int2), ''::bytea ORDER BY s.id)
        FROM (SELECT w.col, w.val, w.id, w.code, w.ts, %5$s AS cell, (row_number() OVER (PARTITION BY w.col, w.val ORDER BY w.id) - 1) / 128 AS chunk,
                     coalesce((SELECT max(r.chunk) + 1 FROM %1$I r WHERE r.col = w.col AND r.val = w.val), 0) AS base FROM moved w) s
        GROUP BY s.col, s.val, s.base, s.chunk RETURNING col, val, n)
    INSERT INTO %3$I SELECT col, val, sum(n) FROM packed GROUP BY col, val ON CONFLICT (col, val) DO UPDATE SET n = %3$I.n + excluded.n$f$,
    prefix || '_runs', prefix || '_runs_new', prefix || '_runs_n', prefix,
    CASE WHEN has_cells THEN format('(SELECT c.cell FROM %I c, %I a WHERE a.id = w.id ORDER BY c.centre <-> a.emb LIMIT 1)', prefix || '_cells', prefix) ELSE '0' END);
END $$;

CREATE OR REPLACE PROCEDURE runs_repack(prefix text, keycol text, v text) LANGUAGE plpgsql AS $$
DECLARE cond text := CASE keycol WHEN 'cat' THEN 'a.cat = $1' WHEN 'archive' THEN 'a.archive = $1' WHEN 'tb' THEN 'a.ts / 2592000 = $1::int' WHEN 'label' THEN 'a.labels @> ARRAY[$1]' END;
        has_cells bool := to_regclass(prefix || '_cells') IS NOT NULL; BEGIN
  IF cond IS NULL THEN RAISE EXCEPTION 'unknown key column %', keycol; END IF;
  PERFORM pg_advisory_xact_lock(hashtext('coderuns ' || prefix));
  EXECUTE format('DELETE FROM %I WHERE col = $2 AND val = $1', prefix || '_runs') USING v, keycol;
  EXECUTE format('DELETE FROM %I WHERE col = $2 AND val = $1', prefix || '_runs_new') USING v, keycol;
  EXECUTE format($f$INSERT INTO %1$I SELECT $2, $1, chunk, count(*), string_agg(int4send(id), ''::bytea ORDER BY cell, id), string_agg(substring(bit_send(b) FROM 5), ''::bytea ORDER BY cell, id),
        string_agg(int4send(ts), ''::bytea ORDER BY cell, id), string_agg(int2send(cell::int2), ''::bytea ORDER BY cell, id)
      FROM (SELECT x.*, (row_number() OVER (ORDER BY cell, id) - 1) / 128 AS chunk FROM (SELECT a.id, a.ts, binary_quantize(a.emb) AS b, %3$s AS cell FROM %2$I a WHERE %4$s) x) s GROUP BY chunk$f$,
    prefix || '_runs', prefix, CASE WHEN has_cells THEN format('(SELECT c.cell FROM %I c ORDER BY c.centre <-> a.emb LIMIT 1)', prefix || '_cells') ELSE '0' END, cond) USING v, keycol;
  EXECUTE format($f$INSERT INTO %1$I SELECT $2, $1, coalesce(sum(n), 0) FROM %2$I WHERE col = $2 AND val = $1 ON CONFLICT (col, val) DO UPDATE SET n = excluded.n$f$,
    prefix || '_runs_n', prefix || '_runs') USING v, keycol;
END $$;
