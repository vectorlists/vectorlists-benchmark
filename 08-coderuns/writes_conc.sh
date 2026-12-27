#!/bin/sh
# Several writers at once against the write path (E80).  Usage: writes_conc.sh PHASE FOLD_PROCEDURE SECONDS [WRITERS] [CHECKERS]
#   PHASE            a label for the result rows, for example v1 or v2
#   FOLD_PROCEDURE   runs_fold_v1 (as first written) or runs_fold (as fixed)
# Needs arxiv_w with its runs and trigger (direct.sql, writes.sql), writes_conc.sql, and the benchmark tables arxiv, arxiv_f, arxiv_fq.
PH=$1; FOLD=$2; T=$3; W=${4:-6}; R=${5:-2}
B=/usr/lib/postgresql/16/bin; H="-h /var/tmp/prf -p 55416 -U postgres"; C="psql -X -A -q -t $H"
D=$(mktemp -d)
# writers: rows come from the benchmark table, so they are real documents with real folders and labels
printf '%s\n' "WITH n AS MATERIALIZED (SELECT nextval('w_seq') AS id) INSERT INTO arxiv_w SELECT a.id, a.archive, a.cat, a.labels, a.ts, a.emb FROM arxiv a JOIN n ON a.id = n.id;" > $D/ins.sql
printf '%s\n' '\set r random(0, 269999)' '\set o random(0, 999999)' "UPDATE arxiv_w w SET cat = s.cat, archive = s.archive FROM (SELECT cat, archive FROM arxiv WHERE id = :o) s WHERE w.id = :r;" > $D/move.sql
printf '%s\n' '\set r random(0, 269999)' "UPDATE arxiv_w w SET cat = a.cat, archive = a.archive FROM arxiv a WHERE a.id = w.id AND w.id = :r;" > $D/back.sql
printf '%s\n' '\set r random(0, 269999)' '\set o random(0, 999999)' "UPDATE arxiv_w w SET labels = s.labels FROM (SELECT labels FROM arxiv WHERE id = :o) s WHERE w.id = :r;" > $D/label.sql
printf '%s\n' '\set r random(0, 269999)' "DELETE FROM arxiv_w WHERE id = :r;" > $D/del.sql
printf '%s\n' '\set i random(1, 715)' 'BEGIN ISOLATION LEVEL REPEATABLE READ;' "SELECT w_check(:i, '$PH');" 'COMMIT;' > $D/check.sql

$C -c "CALL w_missing('$PH before')"
touch $D/running
( while [ -f $D/running ]; do $C -c "CALL $FOLD('arxiv_w')" 2>> $D/fold.err; echo x >> $D/folds; sleep 1; done ) &
# REPACK=1 also rebuilds one randomly chosen folder's or archive's runs every second
[ -n "$REPACK" ] && ( while [ -f $D/running ]; do $C -c "DO \$\$ DECLARE r record; BEGIN SELECT col, val INTO r FROM arxiv_w_runs_n WHERE col IN ('cat', 'archive') ORDER BY random() LIMIT 1; CALL runs_repack('arxiv_w', r.col, r.val); END \$\$" 2>> $D/fold.err; echo x >> $D/repacks; sleep 1; done ) &
( while [ -f $D/running ]; do sleep 12; [ -f $D/running ] && $C -c "CALL w_missing('$PH during')"; done ) &
$B/pgbench -n $H -c $R -j 1 -T $T -f $D/check.sql postgres > $D/check.out 2>&1 &
$B/pgbench -n $H -c $W -j 2 -T $T --max-tries=1 --failures-detailed -f $D/ins.sql@50 -f $D/move.sql@25 -f $D/back.sql@10 -f $D/label.sql@5 -f $D/del.sql@10 postgres > $D/write.out 2>&1
rm $D/running; wait
$C -c "CALL $FOLD('arxiv_w')"
$C -c "CALL w_missing('$PH after')"
echo "== writers"; grep -E "number of|tps|latency average|failed|deadlock|serialization|^SQL script|transactions" $D/write.out
echo "== checkers"; grep -E "number of transactions|tps|latency average|failed" $D/check.out; grep -i -E "error|abort" $D/check.out $D/write.out | sort | uniq -c | sort -rn | head -5
[ -n "$REPACK" ] && echo "== repacks: $(wc -l < $D/repacks)"
echo "== folds: $(wc -l < $D/folds)  fold errors: $(grep -c ERROR $D/fold.err)"; sort $D/fold.err | uniq -c | sort -rn | head -5
rm -r $D
