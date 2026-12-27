-- knn_cells: filtered nearest-neighbour search in plain SQL whose work does not grow with the table or with the filter.
-- Needs pgvector for its types and distance operators only; it does not use a vector index.
--
-- Tables (PREFIX is the name of the table that holds the vectors, with columns id and emb):
--   PREFIX_cells (cell, centre)                 k-means centres, about 2 * sqrt(rows) of them
--   PREFIX_kit   (id, <filter columns>, cell, b) one narrow row per vector: its nearest centre and its sign bits, binary_quantize(emb)
--                                                with a B-tree on (<filter column>, cell) INCLUDE (id, <other filter columns>, b) per filter column
--   PREFIX_kit_n (col, val, cell, n)            how many rows each filter value has in each cell
-- A query (1) ranks the cells that hold rows of the wanted filter values by the distance from the question to their centre,
-- (2) takes cells from the nearest until they hold `budget` allowed rows, (3) reads only those (value, cell) ranges through the B-tree and ranks the rows by
-- Hamming distance on the sign bits, (4) fetches the `rerank` best and sorts them by true distance.
-- Every row read is an allowed row.  Moving a row to another filter value is an ordinary B-tree update plus two counter updates.
DROP FUNCTION IF EXISTS knn_cells(text, vector, int, name, text[], text, int, int);
DROP FUNCTION IF EXISTS knn_cells(text, vector, int, name, text[], text, int, int, text);
DROP FUNCTION IF EXISTS knn_filtered(text, vector, int, name, text[], text, int, int, float8, int);
DROP FUNCTION IF EXISTS knn_filtered(text, vector, int, name, text[], text, int, int, float8, int, text, text);
-- key_in_read => false leaves the key condition out of the read of the kit table.  Use it ONLY when a row-level security policy on the kit
-- table already limits the key column to exactly `vals` (see rls.sql).  With the policy and the same list both present, Postgres 16 stops
-- using the cell part of the index and checks every allowed row against the list of cells (E67).
-- `kit` names the narrow table when a key has its own (PREFIX_kit by default): one row per (row, tag) for an array column, or a table
-- keyed by a time bucket for ranges.
CREATE OR REPLACE FUNCTION knn_cells(prefix text, q vector, k int, keycol name, vals text[], extra text DEFAULT 'true', budget int DEFAULT 10000, rerank int DEFAULT 300,
                                     kit text DEFAULT NULL, key_in_read boolean DEFAULT true)
RETURNS TABLE (id bigint, dist float8, how text) LANGUAGE plpgsql AS $$
DECLARE ids bigint[]; ds float8[]; BEGIN
  EXECUTE format($f$
    WITH pick AS MATERIALIZED (
      SELECT z.cell FROM (SELECT s.cell, s.n, sum(s.n) OVER (ORDER BY c.centre <-> $1) AS run
          FROM (SELECT cell, sum(n) AS n FROM %1$I WHERE col = %4$L AND val = ANY ($2) GROUP BY cell) s JOIN %2$I c USING (cell)) z
      WHERE z.run - z.n < $3),
    cand AS MATERIALIZED (
      SELECT t.id FROM %3$I t WHERE %7$s t.cell = ANY (ARRAY(SELECT cell FROM pick)) AND (%5$s) ORDER BY t.b <~> binary_quantize($1) LIMIT $4)
    SELECT array_agg(i), array_agg(d) FROM (SELECT a.id::bigint AS i, a.emb <=> $1 AS d FROM %6$I a WHERE a.id = ANY (ARRAY(SELECT id FROM cand)) ORDER BY (a.emb <=> $1) + 0 LIMIT $5) s
  $f$, prefix||'_kit_n', prefix||'_cells', coalesce(kit, prefix||'_kit'), keycol, extra, prefix,
            CASE WHEN key_in_read THEN format('t.%I = ANY ($2) AND', keycol) ELSE '' END) INTO ids, ds USING q, vals, budget, rerank, k;
  RETURN QUERY SELECT x.i, x.d, 'cells'::text FROM unnest(ids, ds) x(i, d);
END $$;

-- knn_filtered: one entry point.  A filter that allows more than `broad` of the table is first tried on the HNSW index of the main table,
-- for at most `walk` index rows: broad filters with near answers finish there in a few milliseconds.  Everything else, and every walk that
-- comes back short, goes to knn_cells.  Set walk => 0 if the main table has no HNSW index.  `ef` widens pgvector's search (hnsw.ef_search) for the walk only.
CREATE OR REPLACE FUNCTION knn_filtered(prefix text, q vector, k int, keycol name, vals text[], extra text DEFAULT 'true', budget int DEFAULT 10000, rerank int DEFAULT 300,
                                        broad float8 DEFAULT 0.3, walk int DEFAULT 2000, kit text DEFAULT NULL, walk_pred text DEFAULT NULL, ef int DEFAULT 200)
RETURNS TABLE (id bigint, dist float8, how text) LANGUAGE plpgsql
SET hnsw.max_scan_tuples = 20000 SET hnsw.iterative_scan = strict_order SET enable_seqscan = on SET enable_bitmapscan = on SET enable_sort = on AS $$
DECLARE j json; est float8; n float8; ids bigint[]; ds float8[]; ef0 text := current_setting('hnsw.ef_search'); BEGIN
  IF walk > 0 THEN
    -- the planner's estimate of the allowed rows, on the main table when its own predicate is given
    IF walk_pred IS NOT NULL THEN EXECUTE format('EXPLAIN (FORMAT JSON) SELECT 1 FROM %I WHERE %s', prefix, walk_pred) INTO j;
    ELSE EXECUTE format('EXPLAIN (FORMAT JSON) SELECT 1 FROM %I WHERE %I = ANY (%L) AND (%s)', prefix||'_kit', keycol, vals, extra) INTO j; END IF;
    est := (j->0->'Plan'->>'Plan Rows')::float8;
    SELECT c.reltuples INTO n FROM pg_class c WHERE c.oid = (quote_ident(prefix))::regclass;
    IF est > broad * n THEN
      PERFORM set_config('hnsw.max_scan_tuples', walk::text, true);
      IF ef > 0 THEN PERFORM set_config('hnsw.ef_search', ef::text, false); END IF;   -- a wider search for the walk only; put back below
      PERFORM set_config('enable_seqscan', 'off', true); PERFORM set_config('enable_bitmapscan', 'off', true); PERFORM set_config('enable_sort', 'off', true);
      EXECUTE format('SELECT array_agg(i), array_agg(d) FROM (SELECT id::bigint i, emb <=> $1 d FROM %I WHERE %s ORDER BY emb <=> $1 LIMIT %s) s', prefix,
                     coalesce(walk_pred, format('%I = ANY (%L) AND (%s)', keycol, vals, extra)), k) INTO ids, ds USING q;
      PERFORM set_config('enable_seqscan', 'on', true); PERFORM set_config('enable_bitmapscan', 'on', true); PERFORM set_config('enable_sort', 'on', true);
      IF ef > 0 THEN PERFORM set_config('hnsw.ef_search', ef0, false); END IF;
      IF coalesce(cardinality(ids), 0) >= k THEN RETURN QUERY SELECT x.i, x.d, 'index'::text FROM unnest(ids, ds) x(i, d); RETURN; END IF;
    END IF;
  END IF;
  RETURN QUERY SELECT * FROM knn_cells(prefix, q, k, keycol, vals, extra, budget, rerank, kit);
END $$;

-- The entry point, second version: route by the share of allowed rows AROUND THE QUESTION, read from the kit's own counters.
-- The `near` nearest cells to the question hold `tot` rows, of which `hits` carry a wanted value.  If the filter is as common along the walk
-- as it is there, the k nearest allowed rows sit among the nearest k * tot / hits rows of the table ("need").  pgvector's first search round
-- returns hnsw.ef_search rows in exact order, so the walk is given ef_search = c * need, and is tried only when that is at most ef_max.
-- The walk is ONE search round (iterative scan off): its answer is accepted only if that round holds k allowed rows.  If it comes back
-- short, or is not tried, the cells are read.  No planner estimate is used.
-- (Two earlier versions let the walk continue past its first round.  Their answers were less accurate, some badly: results/route-v1-dev-1m.csv,
-- route-v2-dev-1m.csv.)
-- walk_pred is the filter as written for the main table; it is needed when the key is not a column there (a label, a time bucket).
-- policy_key => true is passed on to knn_cells as key_in_read => false: only under a row-level security policy on the kit table.
DROP FUNCTION IF EXISTS knn_routed(text, vector, int, name, text[], text, int, int, text, text, int, float8, float8, int);
DROP FUNCTION IF EXISTS knn_routed(text, vector, int, name, text[], text, int, int, text, text, int, float8, int);
DROP FUNCTION IF EXISTS knn_routed(text, vector, int, name, text[], text, int, int, text, text, int, float8, int, int);
CREATE OR REPLACE FUNCTION knn_routed(prefix text, q vector, k int, keycol name, vals text[], extra text DEFAULT 'true', budget int DEFAULT 10000, rerank int DEFAULT 300,
                                      kit text DEFAULT NULL, walk_pred text DEFAULT NULL, near int DEFAULT 8, c float8 DEFAULT 3, ef_max int DEFAULT 600, ef_min int DEFAULT 200,
                                      policy_key boolean DEFAULT false)
RETURNS TABLE (id bigint, dist float8, how text) LANGUAGE plpgsql
SET hnsw.iterative_scan = off SET enable_seqscan = on SET enable_bitmapscan = on SET enable_sort = on AS $$
DECLARE cs int[]; tot float8; hits float8; ef int; ids bigint[]; ds float8[]; ef0 text := current_setting('hnsw.ef_search'); BEGIN
  IF ef_max > 0 THEN
    EXECUTE format('SELECT array_agg(cell), sum(n) FROM (SELECT cell, n FROM %I ORDER BY centre <-> $1 LIMIT $2) s', prefix||'_cells') INTO cs, tot USING q, near;
    EXECUTE format('SELECT sum(n) FROM %I WHERE col = %L AND cell = ANY ($1) AND val = ANY ($2)', prefix||'_kit_n', keycol) INTO hits USING cs, vals;
    IF hits > 0 AND c * k * tot / hits <= ef_max THEN
      ef := greatest(ef_min, ceil(c * k * tot / hits))::int;   -- never below ef_min: at 40 the index alone misses whole neighbourhoods (E66)
      PERFORM set_config('hnsw.ef_search', ef::text, false);      -- sized for this question; put back below
      PERFORM set_config('enable_seqscan', 'off', true); PERFORM set_config('enable_bitmapscan', 'off', true); PERFORM set_config('enable_sort', 'off', true);
      EXECUTE format('SELECT array_agg(i), array_agg(d) FROM (SELECT id::bigint i, emb <=> $1 d FROM %I WHERE %s ORDER BY emb <=> $1 LIMIT %s) s', prefix,
                     coalesce(walk_pred, format('%I = ANY (%L) AND (%s)', keycol, vals, extra)), k) INTO ids, ds USING q;
      PERFORM set_config('enable_seqscan', 'on', true); PERFORM set_config('enable_bitmapscan', 'on', true); PERFORM set_config('enable_sort', 'on', true);
      PERFORM set_config('hnsw.ef_search', ef0, false);
      IF coalesce(cardinality(ids), 0) >= k THEN RETURN QUERY SELECT x.i, x.d, 'index'::text FROM unnest(ids, ds) x(i, d); RETURN; END IF;
      RETURN QUERY SELECT g.id, g.dist, 'cells after walk'::text FROM knn_cells(prefix, q, k, keycol, vals, extra, budget, rerank, kit, NOT policy_key) g; RETURN;
    END IF;
  END IF;
  RETURN QUERY SELECT * FROM knn_cells(prefix, q, k, keycol, vals, extra, budget, rerank, kit, NOT policy_key);
END $$;
