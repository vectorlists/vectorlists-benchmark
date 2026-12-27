-- Held-out check: the 300 questions and filters written by the data set's authors (given_q: 150 labels, 150 two-sided date ranges).
-- Nothing in knn_filtered was chosen on them.  Truth is an exact scan per question; answers are scored as in bench.sql.
-- Usage: CALL held_out('held-1m', 10, ARRAY['kita','pdb@200','pdb@100','auto@0.9','stock']);
CREATE TABLE IF NOT EXISTS rres_held (run text, kind text, k int, strat text, qid int, returned int, want int, r0 float8, r2 float8, ms float8, how text);
DROP PROCEDURE IF EXISTS held_out(text, int, text[]);
CREATE OR REPLACE PROCEDURE held_out(run text, k int, strats text[], qtab text DEFAULT 'given_q') LANGUAGE plpgsql AS $proc$
DECLARE q record; st text; b text; p text; sql text; tru float8[]; got float8[]; hw text; t0 timestamptz; ms float8; w int; m text[]; kc name; kv text[]; kt text; rl int; rh int; BEGIN
  PERFORM set_config('max_parallel_workers_per_gather', '0', false);
  FOR q IN EXECUTE format('SELECT * FROM %I ORDER BY qid', qtab) LOOP
    PERFORM bset('exact');
    EXECUTE format('SELECT array_agg(d) FROM (SELECT emb <=> %1$L::vector d FROM arxiv WHERE %2$s ORDER BY (emb <=> %1$L::vector) + 0 LIMIT %3$s) s', q.v, q.pred, k) INTO tru;
    w := coalesce(cardinality(tru), 0); CONTINUE WHEN w = 0;
    m := regexp_match(q.pred, $r$^labels @> '\{(.*)\}'$$r$);
    rl := NULL; rh := NULL;   -- bounds on ts for 'runs' (08-coderuns)
    IF m IS NOT NULL THEN kc := 'label'; kt := 'arxiv_kitl'; kv := ARRAY[m[1]];
    ELSE m := regexp_match(q.pred, '^ts > ([0-9]+) AND ts < ([0-9]+)$'); IF m IS NULL THEN RAISE EXCEPTION 'unknown filter %', q.pred; END IF;
      kc := 'tb'; kt := 'arxiv_kitt'; rl := m[1]::int + 1; rh := m[2]::int - 1;     -- a two-sided range becomes the 30-day buckets it touches; the exact condition is applied to the rows read
      SELECT array_agg(DISTINCT val) INTO kv FROM arxiv_kit_n WHERE col = 'tb' AND val::int BETWEEN m[1]::bigint / 2592000 AND m[2]::bigint / 2592000; END IF;
    FOR st IN SELECT x FROM unnest(strats) x ORDER BY random() LOOP
      b := split_part(st, '@', 1); p := split_part(st, '@', 2); hw := NULL;
      IF b IN ('kita', 'kitr', 'runs') THEN PERFORM bset('stock'); ELSE PERFORM bset(st); END IF;
      sql := format('SELECT array_agg(d) FROM (SELECT emb <=> %1$L::vector d FROM arxiv WHERE %2$s ORDER BY emb <=> %1$L::vector LIMIT %3$s) s', q.v,
                    CASE WHEN b LIKE 'pdb%' THEN regexp_replace(q.pred, $r$^labels @> '\{(.*)\}'$$r$, $r$labels === '\1'$r$) ELSE q.pred END, k);
      FOR i IN 1..2 LOOP t0 := clock_timestamp();
        IF b = 'kita' THEN   -- kita (all defaults) or kita@BUDGET#RERANK
          SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_filtered('arxiv', q.v, k, kc, coalesce(kv, '{}'), CASE WHEN kc = 'tb' THEN q.pred ELSE 'true' END,
            budget => CASE WHEN p <> '' THEN split_part(p, '#', 1)::int ELSE 10000 END, rerank => CASE WHEN split_part(p, '#', 2) <> '' THEN split_part(p, '#', 2)::int ELSE 300 END,
            kit => kt, walk_pred => q.pred) g;
        ELSIF b = 'kitr' THEN   -- kitr (all defaults) or kitr@C#EFMAX
          SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_routed('arxiv', q.v, k, kc, coalesce(kv, '{}'), CASE WHEN kc = 'tb' THEN q.pred ELSE 'true' END,
            kit => kt, walk_pred => q.pred, c => CASE WHEN p <> '' THEN split_part(p, '#', 1)::float8 ELSE 3 END,
            ef_max => CASE WHEN split_part(p, '#', 2) <> '' THEN split_part(p, '#', 2)::int ELSE 600 END) g;
        ELSIF b = 'runs' THEN   -- packed code runs (08-coderuns): runs (all defaults) or runs@RERANK
          SELECT array_agg(g.dist), max(g.how) INTO got, hw FROM knn_runs('arxiv', q.v, k, kc, coalesce(kv, '{}'), lo => rl, hi => rh, walk_pred => q.pred,
            rerank => CASE WHEN p <> '' THEN p::int ELSE 300 END) g;
        ELSE EXECUTE sql INTO got; END IF;
        ms := extract(epoch FROM clock_timestamp() - t0) * 1000; END LOOP;
      INSERT INTO rres_held SELECT run, q.kind, k, st, q.qid, coalesce(cardinality(got), 0), w,
        count(*) FILTER (WHERE x <= tru[w] + 1e-7)::float8 / w, count(*) FILTER (WHERE x <= tru[w] * 1.0404 + 1e-7)::float8 / w, ms, hw FROM unnest(coalesce(got, '{}')) x;
    END LOOP; COMMIT; END LOOP; END $proc$;
