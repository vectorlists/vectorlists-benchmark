-- Test of the write path (writes.sql) on arxiv_w, a 250,000-row copy of the benchmark table (ids below 250000) with its own HNSW index.
-- New rows come from the benchmark table (ids from 250000 up), so they are real documents with real categories and labels.
-- Questions: the benchmark's 750 questions for its category, label and archive filters.  Truth is recomputed exactly at every stage.
--   CALL w_bench('stage name', ARRAY['runs', 'loose']);     'runs' ignores the loose rows, 'loose' reads them and re-checks the filter
CREATE TABLE IF NOT EXISTS rres_w (stage text, strat text, fname text, shape text, place text, qid int, returned int, r0 float8, r2 float8, ms float8, leaks int, loose_rows bigint);
CREATE TABLE IF NOT EXISTS w_log (step text, n int, ms float8, note text);

CREATE OR REPLACE PROCEDURE w_bench(stage text, strats text[], k int DEFAULT 10) LANGUAGE plpgsql AS $proc$
DECLARE f record; q record; st text; m text[]; kc name; kv text[]; tru float8; ids bigint[]; got float8[]; t0 timestamptz; ms float8; lk int; nl bigint; BEGIN
  SELECT count(*) INTO nl FROM arxiv_w_runs_new;
  PERFORM set_config('max_parallel_workers_per_gather', '0', false);
  FOR f IN SELECT * FROM arxiv_f WHERE shape IN ('category', 'label', 'archive') ORDER BY sel LOOP
    m := regexp_match(f.pred, $r$^(cat|archive) = '([^']*)'$$r$);
    IF m IS NOT NULL THEN kc := m[1]; kv := ARRAY[m[2]]; ELSE m := regexp_match(f.pred, $r$^labels @> '\{(.*)\}'$$r$); kc := 'label'; kv := ARRAY[m[1]]; END IF;
    FOR q IN SELECT * FROM arxiv_fq x WHERE x.fname = f.fname LOOP
      EXECUTE format('SELECT max(d) FROM (SELECT emb <=> $1 d FROM arxiv_w WHERE %s ORDER BY (emb <=> $1) + 0 LIMIT %s) s', f.pred, k) INTO tru USING q.v::vector;
      FOR st IN SELECT x FROM unnest(strats) x ORDER BY random() LOOP
        FOR i IN 1..2 LOOP t0 := clock_timestamp();
          SELECT array_agg(g.id), array_agg(g.dist) INTO ids, got FROM knn_runs('arxiv_w', q.v::vector, k, kc, kv, walk_pred => f.pred, ef_max => 0, flat_max => 2000000000, loose => (st = 'loose')) g;
        END LOOP;
        ms := extract(epoch FROM clock_timestamp() - t0) * 1000;
        EXECUTE format('SELECT count(*) FROM unnest($1) i WHERE NOT EXISTS (SELECT 1 FROM arxiv_w WHERE id = i AND (%s))', f.pred) INTO lk USING coalesce(ids, '{}');
        INSERT INTO rres_w SELECT stage, st, f.fname, f.shape, q.place, q.qid, coalesce(cardinality(got), 0),
          count(*) FILTER (WHERE x <= tru + 1e-7)::float8 / k, count(*) FILTER (WHERE x <= tru * 1.02 ^ 2 + 1e-7)::float8 / k, ms, lk, nl FROM unnest(got) x;
      END LOOP; END LOOP; COMMIT; END LOOP; END $proc$;

-- insert the benchmark table's rows with lo <= id < hi, timed as one statement
CREATE OR REPLACE PROCEDURE w_insert(step text, lo int, hi int) LANGUAGE plpgsql AS $proc$
DECLARE t0 timestamptz := clock_timestamp(); n int; BEGIN
  INSERT INTO arxiv_w SELECT id, archive, cat, labels, ts, emb FROM arxiv WHERE id >= lo AND id < hi; GET DIAGNOSTICS n = ROW_COUNT;
  INSERT INTO w_log VALUES (step, n, extract(epoch FROM clock_timestamp() - t0) * 1000, format('ids %s to %s', lo, hi - 1)); END $proc$;
