DROP FUNCTION IF EXISTS knn_runs(text, vector, int, name, text[], int, int, int, text, int, int, int, int, float8, int, int);
DROP FUNCTION IF EXISTS knn_runs(text, vector, int, name, text[], int, int, int, text, int, int, int, int, float8, int, int, bool);
-- knn_runs: the same router as knn_routed (07-sql-guard/cells.sql), but everything that does not go to the HNSW index is answered by
-- one pass over the packed code runs of the wanted values.  No cells are opened in order and nothing is stopped early:
-- every allowed row's code is compared, the best `rerank` are re-ranked by true distance.
-- Up to small_max allowed rows nothing else is consulted.  Above it the router of knn_routed may send the question to the HNSW index.
-- Above flat_max allowed rows only the rows in the cells nearest the question are compared (a budget of rows, as knn_cells picks them).
-- Defaults since E76: small_max 300,000 and the near-cells path off (flat_max unlimited).  E70 was run with 100,000 and 300,000.
-- walk_pred is the filter as written for the main table.  lo and hi bound the integer attribute stored in the runs (here: ts).
-- loose => true also reads the unpacked rows written since the last fold (PREFIX_runs_new, see writes.sql) and re-checks walk_pred on the
-- main table when re-ranking, so an entry whose row has since moved, changed or gone is never returned.  It needs walk_pred.
-- The table and column names are fixed to this prototype's layout.  Never build walk_pred from user input.
CREATE OR REPLACE FUNCTION knn_runs(prefix text, q vector, k int, keycol name, vals text[], lo int DEFAULT NULL, hi int DEFAULT NULL, rerank int DEFAULT 300,
                                    walk_pred text DEFAULT NULL, small_max int DEFAULT 300000, flat_max int DEFAULT 2000000000, budget int DEFAULT 10000,
                                    near int DEFAULT 8, c float8 DEFAULT 3, ef_max int DEFAULT 600, ef_min int DEFAULT 200, loose bool DEFAULT false)
RETURNS TABLE (id bigint, dist float8, how text) LANGUAGE plpgsql
SET hnsw.iterative_scan = off SET enable_seqscan = on SET enable_bitmapscan = on SET enable_sort = on AS $$
DECLARE cs int[]; tot float8; hits float8; ef int; ids bigint[]; ds float8[]; ef0 text := coalesce(current_setting('hnsw.ef_search', true), '40'); best int4[]; qc bytea; a float8; mask bytea; BEGIN
  -- how many rows carry a wanted value: a tiny table.  Up to small_max the runs are simply read; the router is asked only above that.
  EXECUTE format('SELECT sum(n) FROM %I WHERE col = %L AND val = ANY ($1)', prefix||'_runs_n', keycol) INTO a USING vals;
  IF loose AND walk_pred IS NULL THEN RAISE EXCEPTION 'knn_runs: loose => true needs walk_pred, the filter as written for the main table'; END IF;
  IF a IS NULL AND NOT loose THEN RETURN; END IF;
  a := coalesce(a, 0);
  IF a > small_max AND ef_max > 0 AND walk_pred IS NOT NULL THEN
    EXECUTE format('SELECT array_agg(cell), sum(n) FROM (SELECT cell, n FROM %I ORDER BY centre <-> $1 LIMIT $2) s', prefix||'_cells') INTO cs, tot USING q, near;
    EXECUTE format('SELECT sum(n) FROM %I WHERE col = %L AND cell = ANY ($1) AND val = ANY ($2)', prefix||'_kit_n', keycol) INTO hits USING cs, vals;
    IF hits > 0 AND c * k * tot / hits <= ef_max THEN
      ef := greatest(ef_min, ceil(c * k * tot / hits))::int;
      PERFORM set_config('hnsw.ef_search', ef::text, false);
      PERFORM set_config('enable_seqscan', 'off', true); PERFORM set_config('enable_bitmapscan', 'off', true); PERFORM set_config('enable_sort', 'off', true);
      EXECUTE format('SELECT array_agg(i), array_agg(d) FROM (SELECT id::bigint i, emb <=> $1 d FROM %I WHERE %s ORDER BY emb <=> $1 LIMIT %s) s', prefix, walk_pred, k) INTO ids, ds USING q;
      PERFORM set_config('enable_seqscan', 'on', true); PERFORM set_config('enable_bitmapscan', 'on', true); PERFORM set_config('enable_sort', 'on', true);
      PERFORM set_config('hnsw.ef_search', ef0, false);
      IF coalesce(cardinality(ids), 0) >= k THEN RETURN QUERY SELECT x.i, x.d, 'index'::text FROM unnest(ids, ds) x(i, d); RETURN; END IF;
    END IF;
  END IF;
  qc := substring(bit_send(binary_quantize(q)) FROM 5);
  IF a > flat_max THEN
      EXECUTE format($f$SELECT cellmask(array_agg(z.cell)) FROM (SELECT s.cell, s.n, sum(s.n) OVER (ORDER BY c.centre <-> $1) AS run
          FROM (SELECT cell, sum(n)::bigint AS n FROM %1$I WHERE col = %3$L AND val = ANY ($2) GROUP BY cell) s JOIN %2$I c USING (cell)) z WHERE z.run - z.n < $3$f$,
        prefix||'_kit_n', prefix||'_cells', keycol) INTO mask USING q, vals, budget;
  END IF;
  IF loose THEN      -- packed runs and loose rows in one pass; a loose row is a run of one, and is never skipped by the cell bitmap
    EXECUTE format($f$SELECT hamtop(s.ids, s.codes, $1, $2, CASE WHEN $4 THEN s.tss END, $5, $6, CASE WHEN $7 IS NOT NULL THEN s.cells END, $7)
        FROM (SELECT ids, codes, tss, cells FROM %1$I WHERE col = %3$L AND val = ANY ($3)
              UNION ALL SELECT int4send(w.id), w.code, int4send(w.ts), NULL::bytea FROM %2$I w WHERE w.col = %3$L AND w.val = ANY ($3)) s$f$, prefix||'_runs', prefix||'_runs_new', keycol)
      INTO best USING qc, rerank, vals, (lo IS NOT NULL OR hi IS NOT NULL), coalesce(lo, -2147483648), coalesce(hi, 2147483647), mask;
    RETURN QUERY EXECUTE format('SELECT a.id::bigint, a.emb <=> $1, $4 FROM %I a WHERE a.id = ANY ($2) AND (%s) ORDER BY (a.emb <=> $1) + 0 LIMIT $3', prefix, walk_pred)
      USING q, best, k, CASE WHEN mask IS NULL THEN 'runs' ELSE 'runs in near cells' END;
    RETURN;
  END IF;
  EXECUTE format('SELECT hamtop(ids, codes, $1, $2, CASE WHEN $4 THEN tss END, $5, $6, CASE WHEN $7 IS NOT NULL THEN cells END, $7) FROM %I WHERE col = %L AND val = ANY ($3)',
                 prefix||'_runs', keycol) INTO best USING qc, rerank, vals, (lo IS NOT NULL OR hi IS NOT NULL), coalesce(lo, -2147483648), coalesce(hi, 2147483647), mask;
  RETURN QUERY EXECUTE format('SELECT a.id::bigint, a.emb <=> $1, $4 FROM %I a WHERE a.id = ANY ($2) ORDER BY (a.emb <=> $1) + 0 LIMIT $3', prefix)
    USING q, best, k, CASE WHEN mask IS NULL THEN 'runs' ELSE 'runs in near cells' END;
END $$;
