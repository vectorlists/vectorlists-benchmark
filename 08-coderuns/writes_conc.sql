-- Several writers at once against the write path of writes.sql (E80).  Driven by writes_conc.sh with pgbench.
-- Table: arxiv_w.  Writers insert, move, move back, relabel and delete rows while a fold runs every second.
-- Checkers run knn_runs(loose => true) and an exact search inside one REPEATABLE READ snapshot, so any difference is the method's
-- fault and not a race between the two statements.  w_missing() checks the invariant directly in one snapshot:
--   every (row, key value) of the main table has an entry in the packed runs or among the loose rows.
CREATE SEQUENCE IF NOT EXISTS w_seq;
CREATE TABLE IF NOT EXISTS w_cases (i int PRIMARY KEY, fname text, shape text, pred text, keycol name, vals text[], place text, qid int, v vector(384));
TRUNCATE w_cases;
INSERT INTO w_cases SELECT row_number() OVER (ORDER BY f.fname, q.qid), f.fname, f.shape, f.pred,
    CASE WHEN f.pred ~ '^cat = ' THEN 'cat' WHEN f.pred ~ '^archive = ' THEN 'archive' ELSE 'label' END,
    ARRAY[coalesce((regexp_match(f.pred, $r$^(?:cat|archive) = '([^']*)'$$r$))[1], (regexp_match(f.pred, $r$^labels @> '\{(.*)\}'$$r$))[1])], q.place, q.qid, q.v
  FROM arxiv_f f JOIN arxiv_fq q USING (fname) WHERE f.shape IN ('category', 'label', 'archive');
CREATE TABLE IF NOT EXISTS rres_wc (phase text, at timestamptz, fname text, shape text, place text, qid int, returned int, r0 float8, r2 float8, ms float8, leaks int, short int);
CREATE TABLE IF NOT EXISTS w_inv (phase text, at timestamptz, col text, entries bigint, missing bigint, loose_rows bigint, ms float8);

-- one check: the method and the exact answer in the caller's snapshot (call it inside BEGIN ISOLATION LEVEL REPEATABLE READ)
CREATE OR REPLACE FUNCTION w_check(ci int, phase text, k int DEFAULT 10) RETURNS void LANGUAGE plpgsql AS $$
DECLARE c w_cases; tru float8; ntrue int; ids bigint[]; got float8[]; t0 timestamptz; ms float8; lk int; BEGIN
  SELECT * INTO c FROM w_cases WHERE i = ci;
  PERFORM set_config('max_parallel_workers_per_gather', '0', true);
  t0 := clock_timestamp();
  SELECT array_agg(g.id), array_agg(g.dist) INTO ids, got FROM knn_runs('arxiv_w', c.v, k, c.keycol, c.vals, walk_pred => c.pred, ef_max => 0, loose => true) g;
  ms := extract(epoch FROM clock_timestamp() - t0) * 1000;
  EXECUTE format('SELECT max(d), count(*) FROM (SELECT emb <=> $1 d FROM arxiv_w WHERE %s ORDER BY (emb <=> $1) + 0 LIMIT %s) s', c.pred, k) INTO tru, ntrue USING c.v;
  EXECUTE format('SELECT count(*) FROM unnest($1) i WHERE NOT EXISTS (SELECT 1 FROM arxiv_w WHERE id = i AND (%s))', c.pred) INTO lk USING coalesce(ids, '{}');
  INSERT INTO rres_wc SELECT phase, clock_timestamp(), c.fname, c.shape, c.place, c.qid, coalesce(cardinality(got), 0),
    count(*) FILTER (WHERE x <= tru + 1e-7)::float8 / ntrue, count(*) FILTER (WHERE x <= tru * 1.02 ^ 2 + 1e-7)::float8 / ntrue, ms, lk,
    (coalesce(cardinality(got), 0) < ntrue)::int FROM unnest(got) x;
END $$;

CREATE OR REPLACE FUNCTION runs_unpack(ids bytea) RETURNS SETOF int LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT ('x' || encode(substring(ids FROM g * 4 + 1 FOR 4), 'hex'))::bit(32)::int FROM generate_series(0, length(ids) / 4 - 1) g $$;

-- the invariant, in one statement and so in one snapshot
CREATE OR REPLACE PROCEDURE w_missing(phase text) LANGUAGE plpgsql AS $$
DECLARE t0 timestamptz := clock_timestamp(); nl bigint; BEGIN
  SELECT count(*) INTO nl FROM arxiv_w_runs_new;
  INSERT INTO w_inv
  WITH e AS (SELECT col, val, runs_unpack(ids) id FROM arxiv_w_runs UNION SELECT col, val, id FROM arxiv_w_runs_new),
       t AS (SELECT 'cat' col, cat val, id FROM arxiv_w UNION ALL SELECT 'archive', archive, id FROM arxiv_w
             UNION ALL SELECT 'label', l, id FROM arxiv_w, unnest(labels) l UNION ALL SELECT 'tb', (ts / 2592000)::text, id FROM arxiv_w)
  SELECT phase, t0, t.col, count(*), count(*) FILTER (WHERE e.id IS NULL), nl, 0 FROM t LEFT JOIN e USING (col, val, id) GROUP BY t.col;
  UPDATE w_inv SET ms = extract(epoch FROM clock_timestamp() - t0) * 1000 WHERE at = t0;
END $$;

-- The fold as first written (E75), kept under another name to show what goes wrong with writers running: its three statements
-- each see a later moment, so a loose row committed after the first and before the last is deleted without ever being packed.
CREATE OR REPLACE PROCEDURE runs_fold_v1(prefix text) LANGUAGE plpgsql AS $$ BEGIN
  EXECUTE format($f$INSERT INTO %1$I SELECT s.col, s.val, s.base + s.chunk, count(*), string_agg(int4send(s.id), ''::bytea ORDER BY s.id), string_agg(s.code, ''::bytea ORDER BY s.id),
        string_agg(int4send(s.ts), ''::bytea ORDER BY s.id), string_agg(int2send(0::int2), ''::bytea ORDER BY s.id)
      FROM (SELECT w.col, w.val, w.id, w.code, w.ts, (row_number() OVER (PARTITION BY w.col, w.val ORDER BY w.id) - 1) / 128 AS chunk,
                   coalesce((SELECT max(r.chunk) + 1 FROM %1$I r WHERE r.col = w.col AND r.val = w.val), 0) AS base FROM %2$I w) s
      GROUP BY s.col, s.val, s.base, s.chunk$f$, prefix || '_runs', prefix || '_runs_new');
  EXECUTE format($f$INSERT INTO %1$I SELECT col, val, count(*) FROM %2$I GROUP BY col, val ON CONFLICT (col, val) DO UPDATE SET n = %1$I.n + excluded.n$f$, prefix || '_runs_n', prefix || '_runs_new');
  EXECUTE format('DELETE FROM %I', prefix || '_runs_new');
END $$;
