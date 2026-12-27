-- General test of filtervec: one coded index for every filter shape of the arXiv benchmark (29 filters, 1,415 questions), no WHERE
-- clause in the search.  Blocks: category one-hot (172), labels multi-hot (176 + 1), date thermometer (61 distinct equal-count edges).
-- Archive filters are asked as "category IN (the archive's categories)", so the archive needs no block of its own.
CREATE TABLE IF NOT EXISTS fv_vocab (name text PRIMARY KEY, vals text[], edges float8[]);
INSERT INTO fv_vocab VALUES
  ('cat',    (SELECT array_agg(cat ORDER BY cat) FROM tc_node), NULL),
  ('labels', (SELECT array_agg(l ORDER BY l) FROM (SELECT DISTINCT unnest(labels) l FROM arxiv) z), NULL),
  ('ts',     NULL, (SELECT array_agg(DISTINCT e ORDER BY e) FROM (SELECT percentile_disc(i / 64.0) WITHIN GROUP (ORDER BY ts)::float8 e FROM arxiv, generate_series(1, 63) i GROUP BY i) z))
ON CONFLICT (name) DO NOTHING;

-- build (scales s_cat, s_lab, s_ts):
--   CREATE TABLE arxiv_g AS SELECT id, archive, cat, labels, ts,
--     (l2_normalize(emb) || fv_onehot(cat, CATS, s_cat) || fv_tags(labels, LABELS, s_lab, 11) || fv_range(ts, EDGES, s_ts))::vector(794) v FROM arxiv;

CREATE OR REPLACE PROCEDURE gbench(run text, tab text, b_cat real, b_lab real, b_ts real, knob text, vals text[], shapes text[] DEFAULT NULL, overfetch int DEFAULT 30) LANGUAGE plpgsql AS $$
DECLARE f record; q record; val_ text; sql text; tru float8; d float8[]; ok bool[]; t0 timestamptz; ms float8; cats text[]; labs text[]; edges float8[];
  wc vector; wl vector; wt vector; lo float8; m text[]; lim int; n int; hits int; i int; BEGIN
  SELECT v.vals INTO cats FROM fv_vocab v WHERE name = 'cat'; SELECT v.vals INTO labs FROM fv_vocab v WHERE name = 'labels'; SELECT v.edges INTO edges FROM fv_vocab v WHERE name = 'ts';
  PERFORM set_config('max_parallel_workers_per_gather', '0', false);
  FOR f IN SELECT * FROM arxiv_f WHERE shapes IS NULL OR shape = ANY (shapes) ORDER BY shape, sel LOOP
    wc := array_fill(0::real, ARRAY[cardinality(cats)])::vector; wl := array_fill(0::real, ARRAY[cardinality(labs) + 1])::vector; wt := array_fill(0::real, ARRAY[cardinality(edges)])::vector; lo := NULL;
    m := regexp_match(f.pred, 'archive = ''([^'']*)''');  IF m IS NOT NULL THEN wc := fv_ask_in((SELECT array_agg(cat) FROM tc_node WHERE archive = m[1]), cats, b_cat); END IF;
    m := regexp_match(f.pred, 'cat = ''([^'']*)''');      IF m IS NOT NULL THEN wc := fv_ask_in(ARRAY[m[1]], cats, b_cat); END IF;
    m := regexp_match(f.pred, 'cat = ANY\(''(\{[^'']*\})''');  IF m IS NOT NULL THEN wc := fv_ask_in(m[1]::text[], cats, b_cat); END IF;
    m := regexp_match(f.pred, 'labels @> ''(\{[^'']*\})''');   IF m IS NOT NULL THEN wl := fv_ask_tags(m[1]::text[], labs, b_lab); END IF;
    m := regexp_match(f.pred, 'ts >= ([0-9]+)');          IF m IS NOT NULL THEN lo := m[1]::float8; wt := fv_ask_range(lo, NULL, edges, b_ts); END IF;
    -- a range that does not sit on a bucket edge is asked as the next wider one, and the true condition is applied to the rows that come back
    lim := CASE WHEN lo IS NULL OR fv_range_is_exact(lo, NULL, edges) THEN 10 ELSE overfetch END;
    FOR q IN SELECT * FROM arxiv_fq x WHERE x.fname = f.fname LOOP
      SELECT x.d INTO STRICT tru FROM rtruth x WHERE x.tab = 'arxiv' AND x.fname = f.fname AND x.qid = q.qid AND x.k = 10;
      PERFORM bset('exact'); PERFORM set_config('enable_seqscan', 'off', false); PERFORM set_config('enable_indexscan', 'on', false); PERFORM set_config('vchordrq.enable_scan', 'on', false);
      sql := format('SELECT array_agg(d), array_agg(ok) FROM (SELECT subvector(v, 1, 384) <=> %2$L::vector d, (%3$s) ok FROM %4$I ORDER BY v <-> %1$L::vector LIMIT %5$s) z',
                    l2_normalize(q.v) || wc || wl || wt, q.v, f.pred, tab, lim);
      FOREACH val_ IN ARRAY vals LOOP
        PERFORM set_config(knob, val_, false);
        EXECUTE sql INTO d, ok; t0 := clock_timestamp(); EXECUTE sql INTO d, ok; ms := extract(epoch FROM clock_timestamp() - t0) * 1000;
        n := 0; hits := 0;   -- the first 10 rows that pass the true filter, in the order returned
        FOR i IN 1 .. coalesce(cardinality(d), 0) LOOP IF ok[i] AND n < 10 THEN n := n + 1; IF d[i] <= tru + 1e-6 THEN hits := hits + 1; END IF; END IF; END LOOP;
        INSERT INTO rres VALUES (run, val_, f.fname, f.shape, f.sel, q.place, q.qid, 10, n, hits / 10.0, ms);
      END LOOP; END LOOP; COMMIT; END LOOP; END $$;

-- Exact check: the same coded questions answered by a full scan of the coded vectors (no index).  If the encoding is right, the
-- rows returned are the filtered answer.  nq questions per filter.
CREATE OR REPLACE PROCEDURE gexact(run text, tab text, b_cat real, b_lab real, b_ts real, nq int DEFAULT 2) LANGUAGE plpgsql AS $$
DECLARE f record; q record; sql text; tru float8; d float8[]; ok bool[]; t0 timestamptz; ms float8; cats text[]; labs text[]; edges float8[];
  wc vector; wl vector; wt vector; lo float8; m text[]; lim int; n int; hits int; i int; BEGIN
  SELECT v.vals INTO cats FROM fv_vocab v WHERE name = 'cat'; SELECT v.vals INTO labs FROM fv_vocab v WHERE name = 'labels'; SELECT v.edges INTO edges FROM fv_vocab v WHERE name = 'ts';
  FOR f IN SELECT * FROM arxiv_f ORDER BY shape, sel LOOP
    wc := array_fill(0::real, ARRAY[cardinality(cats)])::vector; wl := array_fill(0::real, ARRAY[cardinality(labs) + 1])::vector; wt := array_fill(0::real, ARRAY[cardinality(edges)])::vector; lo := NULL;
    m := regexp_match(f.pred, 'archive = ''([^'']*)''');  IF m IS NOT NULL THEN wc := fv_ask_in((SELECT array_agg(cat) FROM tc_node WHERE archive = m[1]), cats, b_cat); END IF;
    m := regexp_match(f.pred, 'cat = ''([^'']*)''');      IF m IS NOT NULL THEN wc := fv_ask_in(ARRAY[m[1]], cats, b_cat); END IF;
    m := regexp_match(f.pred, 'cat = ANY\(''(\{[^'']*\})''');  IF m IS NOT NULL THEN wc := fv_ask_in(m[1]::text[], cats, b_cat); END IF;
    m := regexp_match(f.pred, 'labels @> ''(\{[^'']*\})''');   IF m IS NOT NULL THEN wl := fv_ask_tags(m[1]::text[], labs, b_lab); END IF;
    m := regexp_match(f.pred, 'ts >= ([0-9]+)');          IF m IS NOT NULL THEN lo := m[1]::float8; wt := fv_ask_range(lo, NULL, edges, b_ts); END IF;
    lim := CASE WHEN lo IS NULL OR fv_range_is_exact(lo, NULL, edges) THEN 10 ELSE 60 END;
    FOR q IN SELECT * FROM arxiv_fq x WHERE x.fname = f.fname ORDER BY qid LIMIT nq LOOP
      SELECT x.d INTO STRICT tru FROM rtruth x WHERE x.tab = 'arxiv' AND x.fname = f.fname AND x.qid = q.qid AND x.k = 10;
      PERFORM bset('exact'); PERFORM set_config('max_parallel_workers_per_gather', '4', false);
      sql := format('SELECT array_agg(d), array_agg(ok) FROM (SELECT subvector(v, 1, 384) <=> %2$L::vector d, (%3$s) ok FROM %4$I ORDER BY v <-> %1$L::vector LIMIT %5$s) z',
                    l2_normalize(q.v) || wc || wl || wt, q.v, f.pred, tab, lim);
      t0 := clock_timestamp(); EXECUTE sql INTO d, ok; ms := extract(epoch FROM clock_timestamp() - t0) * 1000;
      n := 0; hits := 0;
      FOR i IN 1 .. coalesce(cardinality(d), 0) LOOP IF ok[i] AND n < 10 THEN n := n + 1; IF d[i] <= tru + 1e-6 THEN hits := hits + 1; END IF; END IF; END LOOP;
      -- strat records how many of the rows that came back failed the true filter (only a misaligned range may have any)
      INSERT INTO rres VALUES (run, (SELECT count(*) FROM unnest(ok) o WHERE NOT o)::text, f.fname, f.shape, f.sel, q.place, q.qid, 10, n, hits / 10.0, ms);
    END LOOP; COMMIT; END LOOP; END $$;
