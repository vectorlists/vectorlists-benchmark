-- Benchmark for tree.sql: any level of a folder tree, and nested allow / deny rules, answered from leaf runs only.
-- Rules are written twice: as path stamps (what the runs use) and as the equivalent condition on the main table (what stock pgvector and
-- ParadeDB are given, and what the exact truth and the leak check use).  Questions are held-out documents (arxiv_h): for each rule, n that
-- satisfy it ("in") and n that do not ("out").
-- Usage: CALL tree_questions(20, 10);  CALL tree_bench('tree-1m', 10, ARRAY['leaves','flat','range','dedicated','stock','pdb@100','pdb@200']);
CREATE TABLE IF NOT EXISTS arxiv_rules (rname text PRIMARY KEY, kind text, allow text[], deny text[], pred text, dedicated text, sel float8);
INSERT INTO arxiv_rules (rname, kind, allow, deny, pred, dedicated) VALUES
 ('archive q-bio',  'level', ARRAY['q-bio/q-bio/'], ARRAY[]::text[], $$archive = 'q-bio'$$, 'q-bio'),
 ('archive cs',     'level', ARRAY['cs/cs/'],       ARRAY[]::text[], $$archive = 'cs'$$,    'cs'),
 ('archive math',   'level', ARRAY['math/math/'],   ARRAY[]::text[], $$archive = 'math'$$,  'math'),
 ('group math',     'level', ARRAY['math/'],        ARRAY[]::text[], $$archive = ANY('{math,alg-geom,dg-ga,funct-an,q-alg}')$$, NULL),
 ('group physics',  'level', ARRAY['physics/'],     ARRAY[]::text[], $$archive <> ALL('{math,alg-geom,dg-ga,funct-an,q-alg,cs,cmp-lg,q-bio,q-fin,stat,eess,econ}')$$, NULL),
 ('math, not 3 big', 'nested', ARRAY['math/'], ARRAY['math/math/math.AG', 'math/math/math.NT', 'math/math/math.CO'],
    $$archive = ANY('{math,alg-geom,dg-ga,funct-an,q-alg}') AND cat <> ALL('{math.AG,math.NT,math.CO}')$$, NULL),
 ('cs, not ML',     'nested', ARRAY['cs/'], ARRAY['cs/cs/cs.LG', 'cs/cs/cs.CV', 'cs/cs/cs.CL'], $$archive = ANY('{cs,cmp-lg}') AND cat <> ALL('{cs.LG,cs.CV,cs.CL}')$$, NULL),
 ('physics, not astro, but galaxies', 'nested', ARRAY['physics/', 'physics/astro-ph/astro-ph.GA'], ARRAY['physics/astro-ph/'],
    $$(archive <> ALL('{math,alg-geom,dg-ga,funct-an,q-alg,cs,cmp-lg,q-bio,q-fin,stat,eess,econ,astro-ph}')) OR cat = 'astro-ph.GA'$$, NULL),
 ('cond-mat less one, plus quant-ph', 'nested', ARRAY['physics/cond-mat/', 'physics/quant-ph/'], ARRAY['physics/cond-mat/cond-mat.mes-hall'],
    $$(archive = 'cond-mat' AND cat <> 'cond-mat.mes-hall') OR archive = 'quant-ph'$$, NULL),
 ('stat and q-bio less one, plus cs.LG', 'nested', ARRAY['stat/', 'q-bio/', 'cs/cs/cs.LG'], ARRAY['q-bio/q-bio/q-bio.NC'],
    $$(archive IN ('stat', 'q-bio') AND cat <> 'q-bio.NC') OR cat = 'cs.LG'$$, NULL),
 ('all but physics and cs.LG', 'nested', ARRAY[''], ARRAY['physics/', 'cs/cs/cs.LG'],
    $$archive = ANY('{math,alg-geom,dg-ga,funct-an,q-alg,cs,cmp-lg,q-bio,q-fin,stat,eess,econ}') AND cat <> 'cs.LG'$$, NULL)
ON CONFLICT (rname) DO NOTHING;
DO $$ DECLARE r record; n float8; BEGIN FOR r IN SELECT * FROM arxiv_rules LOOP EXECUTE format('SELECT count(*) FROM arxiv WHERE %s', r.pred) INTO n;
  UPDATE arxiv_rules SET sel = n / (SELECT count(*) FROM arxiv) WHERE rname = r.rname; END LOOP; END $$;
-- the resolver must agree with the written condition: same number of rows
DO $$ DECLARE r record; a float8; b float8; BEGIN FOR r IN SELECT * FROM arxiv_rules LOOP
  SELECT sum(n) INTO a FROM arxiv_runs_n WHERE col = 'path' AND val = ANY (path_leaves('arxiv', r.allow, r.deny));
  EXECUTE format('SELECT count(*) FROM arxiv WHERE %s', r.pred) INTO b; IF a IS DISTINCT FROM b THEN RAISE EXCEPTION 'rule % resolves to % rows, condition gives %', r.rname, a, b; END IF; END LOOP; END $$;

CREATE TABLE IF NOT EXISTS rres_tree (run text, strat text, rname text, kind text, sel float8, place text, qid int, k int, returned int, r0 float8, r2 float8, ms float8, leaks int, how text);
CREATE TABLE IF NOT EXISTS tree_q (rname text, place text, qid int, v vector(384), tru float8, PRIMARY KEY (rname, qid));
CREATE OR REPLACE PROCEDURE tree_questions(n int, k int) LANGUAGE plpgsql AS $proc$
DECLARE r record; q record; tru float8; BEGIN
  PERFORM setseed(0.42);
  FOR r IN SELECT * FROM arxiv_rules x WHERE NOT EXISTS (SELECT 1 FROM tree_q t WHERE t.rname = x.rname) LOOP
    PERFORM bset('exact');
    FOR q IN EXECUTE format($f$(SELECT 'in' place, id, emb FROM (SELECT * FROM arxiv_h ORDER BY random()) h WHERE %1$s LIMIT %2$s) UNION ALL
                               (SELECT 'out', id, emb FROM (SELECT * FROM arxiv_h ORDER BY random()) h WHERE NOT (%1$s) LIMIT %2$s)$f$, r.pred, n) LOOP
      EXECUTE format('SELECT max(d) FROM (SELECT emb <=> $1 d FROM arxiv WHERE %s ORDER BY (emb <=> $1) + 0 LIMIT %s) s', r.pred, k) INTO tru USING q.emb;
      INSERT INTO tree_q VALUES (r.rname, q.place, q.id, q.emb, tru);
    END LOOP; COMMIT; END LOOP; END $proc$;

CREATE OR REPLACE PROCEDURE tree_bench(run text, k int, strats text[]) LANGUAGE plpgsql AS $proc$
DECLARE r record; q record; st text; b text; ids bigint[]; got float8[]; hw text; t0 timestamptz; ms float8; lk int; cats text[]; BEGIN
  FOR r IN SELECT * FROM arxiv_rules ORDER BY sel LOOP
    FOR q IN SELECT * FROM tree_q x WHERE x.rname = r.rname LOOP
      FOR st IN SELECT x FROM unnest(strats) x ORDER BY random() LOOP
        b := split_part(st, '@', 1); hw := NULL; ids := NULL;
        CONTINUE WHEN (b = 'dedicated' AND r.dedicated IS NULL) OR (b = 'range' AND (cardinality(r.allow) <> 1 OR cardinality(r.deny) <> 0));
        IF b IN ('leaves', 'flat', 'range', 'dedicated') THEN PERFORM bset('stock'); ELSE PERFORM bset(st); END IF;
        FOR i IN 1..2 LOOP t0 := clock_timestamp();
          IF b = 'leaves' THEN      -- resolve the stamps to leaves, then the prototype with its defaults (the leaf name is the category)
            SELECT array_agg(split_part(x, '/', 3)) INTO cats FROM unnest(path_leaves('arxiv', r.allow, r.deny)) x;
            SELECT array_agg(g.id), array_agg(g.dist), max(g.how) INTO ids, got, hw FROM knn_runs('arxiv', q.v, k, 'cat', cats, walk_pred => r.pred) g;
          ELSIF b = 'flat' THEN     -- the same, always comparing every allowed row's code: no index, no cells
            SELECT array_agg(split_part(x, '/', 3)) INTO cats FROM unnest(path_leaves('arxiv', r.allow, r.deny)) x;
            SELECT array_agg(g.id), array_agg(g.dist), max(g.how) INTO ids, got, hw FROM knn_runs('arxiv', q.v, k, 'cat', cats, ef_max => 0, flat_max => 2000000000) g;
          ELSIF b = 'range' THEN    -- one subtree as one range of path keys
            SELECT array_agg(g.id), array_agg(g.dist) INTO ids, got FROM knn_subtree('arxiv', q.v, k, r.allow[1]) g;
          ELSIF b = 'dedicated' THEN -- runs kept for the inner level itself, as before
            SELECT array_agg(g.id), array_agg(g.dist), max(g.how) INTO ids, got, hw FROM knn_runs('arxiv', q.v, k, 'archive', ARRAY[r.dedicated], ef_max => 0, flat_max => 2000000000) g;
          ELSE EXECUTE format('SELECT array_agg(i), array_agg(d) FROM (SELECT id::bigint i, emb <=> $1 d FROM arxiv WHERE %s ORDER BY emb <=> $1 LIMIT %s) s', r.pred, k) INTO ids, got USING q.v; END IF;
        END LOOP;
        ms := extract(epoch FROM clock_timestamp() - t0) * 1000;
        EXECUTE format('SELECT count(*) FROM arxiv WHERE id = ANY ($1) AND NOT (%s)', r.pred) INTO lk USING coalesce(ids, '{}');
        INSERT INTO rres_tree SELECT run, st, r.rname, r.kind, r.sel, q.place, q.qid, k, coalesce(cardinality(got), 0),
          count(*) FILTER (WHERE x <= q.tru + 1e-7)::float8 / k, count(*) FILTER (WHERE x <= q.tru * 1.02 ^ 2 + 1e-7)::float8 / k, ms, lk, hw FROM unnest(got) x;
      END LOOP; END LOOP; COMMIT; END LOOP; END $proc$;
