#!/bin/sh
# Drives the write-path test of writes_test.sql on arxiv_w.  Stages are run once, in order; each is benchmarked with and without the loose rows.
# Usage: writes_run.sh   (needs arxiv_w, its runs from direct.sql, writes.sql, writes_test.sql and the benchmark tables arxiv, arxiv_f, arxiv_fq)
C="psql -X -A -q -t -h /var/tmp/prf -p 55416 -U postgres"
S="ARRAY['runs','loose']"
$C -c "CREATE TRIGGER arxiv_w_runs AFTER INSERT OR UPDATE OR DELETE ON arxiv_w FOR EACH ROW EXECUTE FUNCTION runs_sync()"
$C -c "select sum(pg_prewarm(x)) from unnest(array['arxiv_w','arxiv_w_pkey','arxiv_w_hnsw','arxiv_w_runs','arxiv_w_runs_pkey','arxiv_w_cat','arxiv_w_archive']) x"
$C -c "CALL w_bench('warmup', $S)"
$C -c "CALL w_bench('0 as built', $S)"

$C -c "CALL w_insert('insert 2,000 rows, trigger on', 250000, 252000)"
$C -c "ALTER TABLE arxiv_w DISABLE TRIGGER arxiv_w_runs" -c "CALL w_insert('insert 2,000 rows, trigger off', 252000, 254000)" -c "ALTER TABLE arxiv_w ENABLE TRIGGER arxiv_w_runs"
$C <<'E'
DO $$ DECLARE t0 timestamptz := clock_timestamp(); n int; BEGIN
  INSERT INTO arxiv_w_runs_new SELECT k.col, k.v, a.id, substring(bit_send(binary_quantize(a.emb)) FROM 5), a.ts FROM arxiv_w a
    CROSS JOIN LATERAL (SELECT 'cat' col, a.cat v UNION ALL SELECT 'archive', a.archive UNION ALL SELECT 'tb', (a.ts / 2592000)::text UNION ALL SELECT 'label', l FROM unnest(a.labels) l) k
    WHERE a.id >= 252000 AND a.id < 254000;
  GET DIAGNOSTICS n = ROW_COUNT; INSERT INTO w_log VALUES ('backfill loose rows for 2,000 table rows', n, extract(epoch FROM clock_timestamp() - t0) * 1000, 'one statement'); END $$;
E
$C -c "CALL w_bench('1 +4,000 rows', $S)"

$C -c "CALL w_insert('insert 16,000 rows, trigger on', 254000, 270000)"
$C -c "CALL w_bench('2 +20,000 rows', $S)"

$C <<'E'
DO $$ DECLARE t0 timestamptz := clock_timestamp(); n int; BEGIN SELECT count(*) INTO n FROM arxiv_w_runs_new; CALL runs_fold('arxiv_w');
  INSERT INTO w_log VALUES ('fold', n, extract(epoch FROM clock_timestamp() - t0) * 1000, 'loose rows packed'); END $$;
E
$C -c "VACUUM ANALYZE arxiv_w_runs" -c "VACUUM arxiv_w_runs_new"
$C -c "CALL w_bench('3 folded', $S)"

# moves between two benchmark folders, and deletes inside three others
$C <<'E'
SELECT setseed(0.7);
DO $$ DECLARE t0 timestamptz; n int; BEGIN
  CREATE TEMP TABLE mv AS (SELECT id, 'math.AG' AS cat, 'math' AS archive FROM (SELECT id FROM arxiv_w WHERE cat = 'cs.LG' ORDER BY random() LIMIT 1000) a)
                    UNION ALL (SELECT id, 'cs.LG', 'cs' FROM (SELECT id FROM arxiv_w WHERE cat = 'math.AG' ORDER BY random() LIMIT 1000) b);
  t0 := clock_timestamp(); UPDATE arxiv_w a SET cat = mv.cat, archive = mv.archive FROM mv WHERE a.id = mv.id; GET DIAGNOSTICS n = ROW_COUNT;
  INSERT INTO w_log VALUES ('move rows to another folder, trigger on', n, extract(epoch FROM clock_timestamp() - t0) * 1000, '1,000 cs.LG to math.AG and 1,000 back');
  CREATE TEMP TABLE dl AS SELECT id FROM arxiv_w WHERE cat IN ('cs.CL', 'hep-th', 'astro-ph.GA') ORDER BY random() LIMIT 2000;
  t0 := clock_timestamp(); DELETE FROM arxiv_w a USING dl WHERE a.id = dl.id; GET DIAGNOSTICS n = ROW_COUNT;
  INSERT INTO w_log VALUES ('delete rows, trigger on', n, extract(epoch FROM clock_timestamp() - t0) * 1000, 'from cs.CL, hep-th, astro-ph.GA'); END $$;
E
$C -c "CALL w_bench('4 after 2,000 moves and 2,000 deletes', $S)"

$C <<'E'
DO $$ DECLARE t0 timestamptz := clock_timestamp(); r record; n int := 0; BEGIN
  FOR r IN SELECT col, val FROM arxiv_w_runs_n WHERE (col = 'cat' AND val IN ('cs.LG', 'math.AG', 'cs.CL', 'hep-th', 'astro-ph.GA')) OR (col = 'archive' AND val IN ('cs', 'math', 'hep-th', 'astro-ph')) LOOP
    CALL runs_repack('arxiv_w', r.col, r.val); n := n + 1; END LOOP;
  INSERT INTO w_log VALUES ('repack the touched values', n, extract(epoch FROM clock_timestamp() - t0) * 1000, 'values rebuilt from the main table'); END $$;
E
$C -c "VACUUM ANALYZE arxiv_w_runs"
$C -c "CALL w_bench('5 repacked', $S)"
echo DONE
