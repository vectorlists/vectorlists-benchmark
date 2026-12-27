-- Runs knn_guard and knn_cells, and any strategy bset() knows, over the benchmark's questions in one loop (random order per question),
-- and scores every answer as 05-cellmap/bench/eps_recall.sql does.
-- Needs bset() from 05-cellmap/bench/paradedb.sql and the true k-th distances in rtruth.
-- Usage: CALL rbench_guard('arxiv', 'kit-1m', 10, ARRAY['stock','naive','be','bec@300','kit@10000','auto','pdb@100']);
CREATE TABLE IF NOT EXISTS rres_guard (run text, tab text, strat text, fname text, shape text, sel float8, place text, qid int, k int, returned int,
  r0 float8, r1 float8, r2 float8, r5 float8, r10 float8, worst float8, ms float8, how text);
CREATE OR REPLACE PROCEDURE rbench_guard(tab text, run text, k int, strats text[]) LANGUAGE plpgsql AS $proc$
DECLARE f record; q record; st text; b text; p text; tru float8; got float8[]; hw text; t0 timestamptz; ms float8; sql text; m text[]; kc name; kv text[]; ex text; kt text; wp text; rl int; BEGIN
  FOR f IN EXECUTE format('SELECT * FROM %I ORDER BY sel', tab||'_f') LOOP
    -- the cell kit reads by one filter column: equality or a list on cat or archive, with anything else as a residual condition
    kc := NULL; kt := NULL; wp := NULL; m := regexp_match(f.pred, $r$^(cat|archive) = '([^']*)'( AND (.*))?$$r$);
    IF m IS NOT NULL THEN kc := m[1]; kv := ARRAY[m[2]]; ex := coalesce(m[4], 'true');
    ELSE m := regexp_match(f.pred, $r$^(cat|archive) = ANY\('\{(.*)\}'\)( AND (.*))?$$r$);
      IF m IS NOT NULL THEN kc := m[1]; kv := string_to_array(m[2], ','); ex := coalesce(m[4], 'true'); END IF; END IF;
    -- a date range reads by 30-day bucket (table TAB_kitt), a label by one row per label (table TAB_kitl); both only through the entry point
    IF kc IS NULL AND f.pred ~ '^ts >= [0-9]+$' THEN kc := 'tb'; kt := tab||'_kitt'; ex := f.pred; wp := f.pred;
      EXECUTE format('SELECT array_agg(DISTINCT val) FROM %I WHERE col = ''tb'' AND val::int >= %s', tab||'_kit_n', split_part(f.pred, ' ', 3)::bigint / 2592000) INTO kv; END IF;
    m := regexp_match(f.pred, $r$^labels @> '\{(.*)\}'$$r$);
    IF kc IS NULL AND m IS NOT NULL THEN kc := 'label'; kt := tab||'_kitl'; kv := ARRAY[m[1]]; ex := 'true'; wp := f.pred; END IF;
    rl := CASE WHEN kc IS NOT NULL AND ex ~ '^ts >= [0-9]+$' THEN split_part(ex, ' ', 3)::int END;   -- for 'runs' (08-coderuns): the residual date bound
    FOR q IN EXECUTE format('SELECT * FROM %I x WHERE x.fname = %L', tab||'_fq', f.fname) LOOP
      SELECT x.d INTO tru FROM rtruth x WHERE x.tab = rbench_guard.tab AND x.fname = f.fname AND x.qid = q.qid AND x.k = rbench_guard.k;
      IF NOT FOUND THEN RAISE EXCEPTION 'no stored truth for % %', f.fname, q.qid; END IF;
      FOR st IN SELECT x FROM unnest(strats) x ORDER BY random() LOOP
        b := split_part(st, '@', 1); p := split_part(st, '@', 2); hw := NULL;
        CONTINUE WHEN (b IN ('kit', 'kita', 'kitr', 'runs') AND kc IS NULL) OR (b = 'kit' AND kt IS NOT NULL);
        IF b IN ('kit', 'kita', 'kitr', 'runs', 'naive', 'be', 'bec') THEN PERFORM bset('stock'); ELSE PERFORM bset(st); END IF;
        sql := format('SELECT array_agg(d) FROM (SELECT emb <=> %1$L::vector d FROM %4$I WHERE %2$s ORDER BY emb <=> %1$L::vector LIMIT %3$s) s', q.v,
                      CASE WHEN b LIKE 'pdb%' THEN regexp_replace(f.pred, $r$^labels @> '\{(.*)\}'$$r$, $r$labels === '\1'$r$) ELSE f.pred END, k, tab);
        FOR i IN 1..2 LOOP t0 := clock_timestamp();
          IF b = 'kit' THEN   -- kit@BUDGET or kit@BUDGET#RERANK
            SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_cells(tab, q.v::vector, k, kc, kv, ex, split_part(p, '#', 1)::int,
              CASE WHEN split_part(p, '#', 2) <> '' THEN split_part(p, '#', 2)::int ELSE 300 END) g;
          ELSIF b = 'kita' THEN   -- the single entry point: kita@BUDGET, kita@BUDGET#WALK or kita@BUDGET#WALK#EF
            SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_filtered(tab, q.v::vector, k, kc, kv, ex, split_part(p, '#', 1)::int, kit => kt, walk_pred => wp,
              walk => CASE WHEN split_part(p, '#', 2) <> '' THEN split_part(p, '#', 2)::int ELSE 2000 END,
              ef => CASE WHEN split_part(p, '#', 3) <> '' THEN split_part(p, '#', 3)::int ELSE 0 END) g;
          ELSIF b = 'kitr' THEN   -- the routed entry point: kitr@BUDGET or kitr@BUDGET#C#EFMAX#EFMIN
            SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_routed(tab, q.v::vector, k, kc, kv, ex, split_part(p, '#', 1)::int, kit => kt, walk_pred => wp,
              c => CASE WHEN split_part(p, '#', 2) <> '' THEN split_part(p, '#', 2)::float8 ELSE 3 END,
              ef_max => CASE WHEN split_part(p, '#', 3) <> '' THEN split_part(p, '#', 3)::int ELSE 600 END,
              ef_min => CASE WHEN split_part(p, '#', 4) <> '' THEN split_part(p, '#', 4)::int ELSE 200 END) g;
          ELSIF b = 'runs' THEN   -- packed code runs (08-coderuns): runs@RERANK or runs@RERANK#SMALLMAX#FLATMAX#EFMAX
            SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_runs(tab, q.v::vector, k, kc, kv, lo => rl, walk_pred => f.pred,
              rerank => CASE WHEN split_part(p, '#', 1) <> '' THEN split_part(p, '#', 1)::int ELSE 300 END,
              small_max => CASE WHEN split_part(p, '#', 2) <> '' THEN split_part(p, '#', 2)::int ELSE 100000 END,
              flat_max => CASE WHEN split_part(p, '#', 3) <> '' THEN split_part(p, '#', 3)::int ELSE 300000 END,
              ef_max => CASE WHEN split_part(p, '#', 4) <> '' THEN split_part(p, '#', 4)::int ELSE 600 END) g;
          ELSIF b IN ('naive', 'be') THEN
            SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_guard(tab::regclass, 'id', 'emb', '<=>', q.v::vector, f.pred, k, mode => b,
              small => CASE WHEN p <> '' THEN p::float8 ELSE 5000 END) g;
          ELSIF b = 'bec' THEN   -- break-even guard that lists through the narrow table of 1-bit codes; bec@RERANK
            SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_guard(tab::regclass, 'id', 'emb', '<=>', q.v::vector, f.pred, k, mode => 'be', small => 20000,
              code_tab => (tab||'_bits')::regclass, rerank => CASE WHEN p <> '' THEN p::int ELSE 300 END, walk_ratio => 0.1) g;
          ELSE EXECUTE sql INTO got; END IF;
        END LOOP;
        ms := extract(epoch FROM clock_timestamp()-t0)*1000;
        INSERT INTO rres_guard SELECT run, tab, st, f.fname, f.shape, f.sel, q.place, q.qid, k, coalesce(cardinality(got),0),
          count(*) FILTER (WHERE x <= tru+1e-7)::float8/k, count(*) FILTER (WHERE x <= tru*1.01^2+1e-7)::float8/k, count(*) FILTER (WHERE x <= tru*1.02^2+1e-7)::float8/k,
          count(*) FILTER (WHERE x <= tru*1.05^2+1e-7)::float8/k, count(*) FILTER (WHERE x <= tru*1.10^2+1e-7)::float8/k, sqrt(max(x)/tru), ms, hw FROM unnest(got) x;
      END LOOP; END LOOP; COMMIT; END LOOP; END $proc$;
