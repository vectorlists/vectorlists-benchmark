-- knn_switch: the safety switch of 04-prototypes (functions prf_p6_* in 03-benchmark/harness/bench.sql) for any table with columns id and emb.
-- Same steps and thresholds, without the trace table:  count the allowed rows exactly;  half the table or more: index;  `small` or less: exact;
-- otherwise compare the question with 32 allowed rows and with 256 fixed table rows and take the exact route if the k-th allowed one looks far away.
-- A short index answer is repeated exactly.  Needs TAB_sample256.  `pred` is SQL text: never build it from user input.
CREATE OR REPLACE FUNCTION knn_switch(tab text, q vector, pred text, k int, ef int DEFAULT 100, small float8 DEFAULT 0.02, risk float8 DEFAULT 5000, apart float8 DEFAULT 2)
RETURNS TABLE (id int, how text) LANGUAGE plpgsql SET hnsw.iterative_scan = strict_order AS $$
DECLARE n float8; m bigint; near float8[]; every float8[]; dk float8; choice text := 'index'; ids int[]; BEGIN
  SELECT c.reltuples INTO n FROM pg_class c WHERE c.oid = tab::regclass;
  PERFORM set_config('enable_seqscan', 'off', true);
  EXECUTE format('SELECT count(*) FROM %I WHERE %s', tab, pred) INTO m;
  IF m <= small * n THEN choice := 'exact';
  ELSIF m < 0.5 * n THEN
    EXECUTE format('SELECT array_agg(d ORDER BY d) FROM (SELECT emb <=> $1 AS d FROM %I WHERE %s LIMIT 32) s', tab, pred) INTO near USING q;
    EXECUTE format('SELECT array_agg(d ORDER BY d) FROM (SELECT emb <=> $1 AS d FROM %I) s', tab || '_sample256') INTO every USING q;
    dk := near[least(k, cardinality(near))];
    IF (SELECT count(*) FILTER (WHERE x <= dk)::float8 / count(*) * n FROM unnest(every) x) >= risk OR dk / every[k] >= apart THEN choice := 'exact'; END IF;
  END IF;
  IF choice = 'index' THEN
    PERFORM set_config('hnsw.ef_search', ef::text, true); PERFORM set_config('enable_bitmapscan', 'off', true); PERFORM set_config('enable_sort', 'off', true);
    EXECUTE format('SELECT array_agg(i) FROM (SELECT id i FROM %I WHERE %s ORDER BY emb <=> $1 LIMIT %s) s', tab, pred, k) INTO ids USING q;
    IF coalesce(cardinality(ids), 0) < least(k, m) THEN choice := 'exact after a short answer'; END IF;
    PERFORM set_config('enable_bitmapscan', 'on', true); PERFORM set_config('enable_sort', 'on', true);
  END IF;
  IF choice <> 'index' THEN EXECUTE format('SELECT array_agg(i) FROM (SELECT id i FROM %I WHERE %s ORDER BY (emb <=> $1) + 0 LIMIT %s) s', tab, pred, k) INTO ids USING q; END IF;
  RETURN QUERY SELECT x, choice FROM unnest(ids) x;
END $$;
