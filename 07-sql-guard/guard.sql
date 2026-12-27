DROP FUNCTION IF EXISTS knn_guard(regclass, name, name, text, vector, text, int, text, float8, int, float8);
-- knn_guard: filtered nearest-neighbour search on stock pgvector that never comes back short without saying so.
-- Plain PL/pgSQL.  Needs pgvector 0.8 or later with an HNSW index on the vector column; no other extension, no superuser.
--
-- What it does
--   1. Asks the planner how many rows the filter allows (one EXPLAIN, no rows read).
--   2. If that is at most `small`, sorts the allowed rows exactly and returns.
--   3. Otherwise walks the HNSW index in distance order, but for at most min(estimate, walk_cap) index rows.
--      Walking a row and listing a row cost about the same, so past that point listing the allowed rows is the cheaper way to finish.
--   4. If the walk returned fewer than k rows, lists the allowed rows and sorts them exactly, unless the estimate is above `list_cap`;
--      then it returns what it has, marked 'cut off'.
-- Every row carries `how`: 'exact' (complete and exact), 'index' (k rows from the index, as good as the index), 'cut off' (incomplete).
--
-- mode 'naive' is the guard several projects wrote by hand: run the ordinary query, and if it is short run an exact one.
-- mode 'list' skips the index and always lists the allowed rows.
--
-- Optional faster listing.  Give `code_tab`: a narrow table holding the id, the filter columns and `code_col`, the vector's sign bits
-- (binary_quantize(vec)::bit(n)).  Listing then reads that table, keeps the `rerank` rows nearest by Hamming distance and sorts only those by
-- true distance.  Those answers are marked 'codes': every allowed row was looked at, but through a 1-bit code, so they are not guaranteed exact.
-- With codes a listed row costs far less than a walked row, so set walk_ratio below 1 (walk budget = estimate * walk_ratio).
CREATE OR REPLACE FUNCTION knn_guard(tab regclass, idcol name, veccol name, op text, q vector, pred text, k int,
                                     mode text DEFAULT 'be', small float8 DEFAULT 5000, walk_cap int DEFAULT 20000, list_cap float8 DEFAULT 1e12,
                                     code_tab regclass DEFAULT NULL, code_col name DEFAULT 'b', rerank int DEFAULT 300, walk_ratio float8 DEFAULT 1)
RETURNS TABLE (id bigint, dist float8, how text) LANGUAGE plpgsql
SET hnsw.max_scan_tuples = 20000 SET hnsw.iterative_scan = strict_order SET enable_seqscan = on SET enable_bitmapscan = on SET enable_sort = on AS $$
DECLARE j json; est float8; n int := 0; ids bigint[]; ds float8[]; lst text; lhow text := 'exact';
  walk  text := format('SELECT array_agg(i), array_agg(d) FROM (SELECT %1$I::bigint i, %2$I %3$s $1 d FROM %4$s WHERE %5$s ORDER BY %2$I %3$s $1 LIMIT %6$s) s', idcol, veccol, op, tab, pred, k);
BEGIN
  IF op NOT IN ('<=>', '<->', '<#>', '<+>') THEN RAISE EXCEPTION 'unknown distance operator %', op; END IF;
  IF code_tab IS NULL THEN   -- list the allowed rows and sort them by their true distance
    lst := format('SELECT array_agg(i), array_agg(d) FROM (SELECT %1$I::bigint i, %2$I %3$s $1 d FROM %4$s WHERE %5$s ORDER BY (%2$I %3$s $1) + 0 LIMIT %6$s) s', idcol, veccol, op, tab, pred, k);
  ELSE                       -- list the allowed rows in a narrow table of 1-bit codes, keep the `rerank` nearest by code, sort those by true distance
    lhow := 'codes';
    lst := format('SELECT array_agg(i), array_agg(d) FROM (SELECT t.%1$I::bigint i, t.%2$I %3$s $1 d FROM %4$s t WHERE t.%1$I = ANY (ARRAY('
      'SELECT c.%1$I FROM %7$s c WHERE %5$s ORDER BY c.%8$I <~> binary_quantize($1) LIMIT %9$s)) ORDER BY (t.%2$I %3$s $1) + 0 LIMIT %6$s) s',
      idcol, veccol, op, tab, pred, k, code_tab, code_col, rerank);
  END IF;
  EXECUTE format('EXPLAIN (FORMAT JSON) SELECT 1 FROM %s WHERE %s', coalesce(code_tab, tab), pred) INTO j; est := (j->0->'Plan'->>'Plan Rows')::float8;
  IF mode = 'list' OR (mode = 'be' AND est <= small) THEN
    EXECUTE lst INTO ids, ds USING q; RETURN QUERY SELECT x.i, x.d, lhow FROM unnest(ids, ds) x(i, d); RETURN; END IF;
  IF mode = 'be' THEN
    PERFORM set_config('hnsw.max_scan_tuples', greatest(least(est * walk_ratio, walk_cap), 100)::int::text, true);
    PERFORM set_config('enable_seqscan', 'off', true); PERFORM set_config('enable_bitmapscan', 'off', true); PERFORM set_config('enable_sort', 'off', true); END IF;
  EXECUTE walk INTO ids, ds USING q; n := coalesce(cardinality(ids), 0);
  IF n >= k THEN RETURN QUERY SELECT x.i, x.d, 'index' FROM unnest(ids, ds) x(i, d); RETURN; END IF;
  IF est > list_cap THEN RETURN QUERY SELECT x.i, x.d, 'cut off' FROM unnest(ids, ds) x(i, d); RETURN; END IF;
  PERFORM set_config('enable_seqscan', 'on', true); PERFORM set_config('enable_bitmapscan', 'on', true); PERFORM set_config('enable_sort', 'on', true);
  EXECUTE lst INTO ids, ds USING q; RETURN QUERY SELECT x.i, x.d, lhow FROM unnest(ids, ds) x(i, d);
END $$;
