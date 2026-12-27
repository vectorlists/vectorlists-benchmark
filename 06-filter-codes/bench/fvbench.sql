-- Benchmark for foldvec on an expression index: the 12 folder filters of the arXiv set.
-- The search orders by the same expression the index is built on:  (fv_row(emb, m, s, archive, cat))::vector(384 + 2m)
-- Recall is against the exact filtered answer; a returned row outside the folder never counts.
--   guard = 'none'   no WHERE clause at all
--   guard = 'outer'  the filter is applied to the k rows the search returned (a safety net that cannot change the plan)
--   guard = 'where'  the filter is also a WHERE clause of the search itself (what a row-level security policy does)
CREATE OR REPLACE PROCEDURE fvbench(run text, tab text, m int, s real, b real, knob text, vals text[], guard text DEFAULT 'none') LANGUAGE plpgsql AS $$
DECLARE f record; q record; val_ text; sql text; tru float8; d float8[]; ok bool[]; t0 timestamptz; ms float8; a text; c text; val text; BEGIN
  PERFORM set_config('max_parallel_workers_per_gather', '0', false);
  FOR f IN SELECT * FROM arxiv_f WHERE fname ~ '^(archive|category)' ORDER BY sel LOOP
    val := substring(f.pred from '''(.*)''');
    IF f.pred LIKE 'archive%' THEN a := val; c := NULL; ELSE c := val; SELECT archive INTO a FROM tc_node WHERE cat = val; END IF;
    FOR q IN SELECT * FROM arxiv_fq x WHERE x.fname = f.fname LOOP
      SELECT x.d INTO tru FROM rtruth x WHERE x.tab = fvbench.tab AND x.fname = f.fname AND x.qid = q.qid AND x.k = 10;
      IF NOT FOUND THEN PERFORM bset('exact'); EXECUTE format('SELECT array_agg(d) FROM (SELECT emb <=> %L::vector d FROM %I WHERE %s ORDER BY 1 LIMIT 10) s', q.v, tab, f.pred) INTO d;
        tru := d[10]; INSERT INTO rtruth VALUES (tab, f.fname, q.qid, 10, tru); END IF;
      PERFORM bset('exact'); PERFORM set_config('enable_seqscan', 'off', false); PERFORM set_config('enable_indexscan', 'on', false); PERFORM set_config('vchordrq.enable_scan', 'on', false);
      IF guard = 'where' THEN PERFORM set_config('enable_seqscan', 'on', false); PERFORM set_config('enable_bitmapscan', 'on', false); PERFORM set_config('enable_sort', 'on', false); END IF;
      sql := format('SELECT array_agg(emb <=> %4$L::vector), array_agg(ok) FROM (SELECT emb, (%2$s) ok FROM %3$I %8$s ORDER BY (fv_row(emb, %5$s, %6$s::real, archive, cat))::vector(%7$s) <-> %1$L::vector LIMIT 10) z %9$s',
                    fv_ask(q.v, m, b, a, c), f.pred, tab, q.v, m, s, 384 + 2 * m, CASE WHEN guard = 'where' THEN 'WHERE ' || f.pred ELSE '' END, CASE WHEN guard = 'outer' THEN 'WHERE ok' ELSE '' END);
      FOREACH val_ IN ARRAY vals LOOP
        PERFORM set_config(knob, val_, false);
        EXECUTE sql INTO d, ok; t0 := clock_timestamp(); EXECUTE sql INTO d, ok; ms := extract(epoch FROM clock_timestamp() - t0) * 1000;
        INSERT INTO rres VALUES (run, val_, f.fname, f.shape, f.sel, q.place, q.qid, 10, (SELECT count(*) FROM unnest(ok) o WHERE o),
          (SELECT count(*) FROM unnest(d, ok) u(dd, oo) WHERE oo AND dd <= tru + 1e-6) / 10.0, ms);
      END LOOP; END LOOP; COMMIT; END LOOP; END $$;
