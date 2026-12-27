-- The cell kit under row-level security: the permissions test of 05-cellmap E18 (20 users, 1 to 60 folders each, 15 held-out questions per
-- user), with the plain-SQL kit added.  Needs 05-cellmap/bench/rls_setup.sql (grants_t, role app_user), paradedb.sql (bset), cells.sql.
--
-- How the kit is used under a policy:
--   * the same policy goes on the main table AND on the kit table, so the role can read neither a row nor its sign bits outside its folders;
--   * knn_for_me() looks up the caller's folders and passes them to knn_routed as the filter;
--   * the folder list is only an accelerator: if it were wrong, the policies would still hide every row the caller may not see.
--   * policy_key => true: the read of the kit table carries no folder condition of its own, the policy supplies it.  With both present
--     Postgres 16 drops the cell condition out of the index and the search took 36 ms instead of 10 (results/rls-1m-first.csv).
-- Row-level security is switched off again at the end.
\set ON_ERROR_STOP on
DROP POLICY IF EXISTS p ON arxiv; DROP POLICY IF EXISTS p ON arxiv_kit;
CREATE POLICY p ON arxiv USING (cat = ANY (ARRAY(SELECT folder FROM grants_t WHERE usr = current_setting('app.usr'))));
CREATE POLICY p ON arxiv_kit USING (cat = ANY (ARRAY(SELECT folder FROM grants_t WHERE usr = current_setting('app.usr'))));
ALTER TABLE arxiv ENABLE ROW LEVEL SECURITY; ALTER TABLE arxiv_kit ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON arxiv_cells, arxiv_kit, arxiv_kit_n TO app_user;
CREATE OR REPLACE FUNCTION knn_for_me(q vector, k int) RETURNS TABLE (id bigint, dist float8, how text) LANGUAGE sql AS
$$ SELECT * FROM knn_routed('arxiv', q, k, 'cat', ARRAY(SELECT folder FROM grants_t WHERE usr = current_setting('app.usr')), policy_key => true) $$;
DROP TABLE IF EXISTS pres_kit;
CREATE TABLE pres_kit (strat text, usr text, folders int, qid int, returned int, want int, r0 float8, r2 float8, ms float8, how text, ids bigint[]);
GRANT INSERT, SELECT ON pres_kit TO app_user;
SET ROLE app_user;
DO $$ DECLARE u record; q record; st text; sql text; tru float8[]; ds float8[]; ids bigint[]; hw text; t0 timestamptz; ms float8; w int; BEGIN
  PERFORM set_config('max_parallel_workers_per_gather', '0', false);
  FOR u IN SELECT usr, count(*)::int nf FROM grants_t GROUP BY 1 LOOP
    PERFORM set_config('app.usr', u.usr, false);
    FOR q IN SELECT id, emb FROM arxiv_h ORDER BY md5(id||u.usr) LIMIT 15 LOOP
      -- no WHERE clause anywhere: the policy is the only filter
      sql := format('SELECT array_agg(d), array_agg(i) FROM (SELECT id::bigint i, emb <=> %1$L::vector d FROM arxiv ORDER BY emb <=> %1$L::vector LIMIT 10) s', q.emb);
      PERFORM bset('exact'); EXECUTE replace(sql, 'ORDER BY emb <=> ' || quote_literal(q.emb) || '::vector', 'ORDER BY (emb <=> ' || quote_literal(q.emb) || '::vector) + 0') INTO tru, ids;
      w := coalesce(cardinality(tru), 0); CONTINUE WHEN w = 0;
      FOR st IN SELECT x FROM unnest('{kit,stock,auto@0.9,auto,pdb@100,pdb@400}'::text[]) x ORDER BY random() LOOP
        hw := NULL; IF st = 'kit' THEN PERFORM bset('stock'); ELSE PERFORM bset(st); END IF;
        FOR i IN 1..2 LOOP t0 := clock_timestamp();
          IF st = 'kit' THEN SELECT array_agg(g.dist), array_agg(g.id), max(g.how) INTO ds, ids, hw FROM knn_for_me(q.emb, 10) g;
          ELSE EXECUTE sql INTO ds, ids; END IF;
          ms := extract(epoch FROM clock_timestamp() - t0) * 1000; END LOOP;
        INSERT INTO pres_kit SELECT st, u.usr, u.nf, q.id, coalesce(cardinality(ds), 0), w, count(*) FILTER (WHERE x <= tru[w] + 1e-7)::float8 / w,
          count(*) FILTER (WHERE x <= tru[w] * 1.0404 + 1e-7)::float8 / w, ms, hw, ids FROM unnest(coalesce(ds, '{}')) x;
      END LOOP; END LOOP; END LOOP; END $$;
RESET ROLE;
ALTER TABLE arxiv DISABLE ROW LEVEL SECURITY; ALTER TABLE arxiv_kit DISABLE ROW LEVEL SECURITY; DROP POLICY p ON arxiv; DROP POLICY p ON arxiv_kit;
-- checked as the owner, with the policies off: did any answer hold a row outside the user's folders?
SELECT p.strat, count(*) searches, round(avg(p.ms)::numeric, 1) mean_ms, round(percentile_cont(.5) WITHIN GROUP (ORDER BY p.ms)::numeric, 1) p50,
       round(percentile_cont(.95) WITHIN GROUP (ORDER BY p.ms)::numeric, 1) p95, round(max(p.ms)::numeric) max_ms, sum((p.returned < p.want)::int) short,
       round(avg(p.r0)::numeric, 3) exact, round(avg(p.r2)::numeric, 3) within2, round(min(p.r2)::numeric, 2) worst_q,
       sum((SELECT count(*) FROM unnest(p.ids) i JOIN arxiv a ON a.id = i WHERE NOT EXISTS (SELECT 1 FROM grants_t g WHERE g.usr = p.usr AND g.folder = a.cat))) leaked
FROM pres_kit p GROUP BY 1 ORDER BY 1;
SELECT p.folders, p.strat, count(*) n, round(avg(p.ms)::numeric, 1) mean_ms, round(max(p.ms)::numeric) max_ms, round(avg(p.r2)::numeric, 3) within2, sum((p.returned < p.want)::int) short
FROM pres_kit p WHERE p.strat IN ('kit', 'stock', 'pdb@400', 'auto@0.9') GROUP BY 1, 2 ORDER BY 1, 2;
SELECT how, count(*), round(avg(ms)::numeric, 1) ms, round(avg(r2)::numeric, 3) within2 FROM pres_kit WHERE strat = 'kit' GROUP BY 1;
\copy (SELECT strat, usr, folders, qid, returned, want, r0, r2, ms, how FROM pres_kit ORDER BY usr, qid, strat) TO 'results/rls-1m.csv' CSV HEADER
