#!/bin/sh
# The test on one of the wider sets: its test lists, asked once, on two builds of Qdrant's data. The settings of ours come from the tuning lists (checks/wide_tuned.py).
# sh wide_test.sh <folder> <set> <results folder> <qdrant binary> <folder for Qdrant's files> "<build> <build>" "<ours, 10 answers>" "<ours, 100 answers>" <ours, fast> <ours, careful>
# ACORN="<depths>" adds Qdrant's second way of walking its graph at those depths, wherever Qdrant is asked in passes. Needed when it was the fastest in any group on the tuning lists.
# SKIP=2 numbers the builds from 3, to go on after an interruption.
# A build is COPY[:SEGMENTS[:LINKS:DEPTH]], the last two being the graph's links per row and its construction depth. Both systems hold the tuning lists and the test lists all the time.
cd "$(dirname "$0")"; F=$1; T=$2; O=$(realpath -m "$3"); BIN=$4; W=$5; BUILDS=$6; TEN=$7; HUN=$8; A=$9; shift; B=$9; P="${PYTHON:-python3}"; n=${SKIP:-0}
for b in $BUILDS; do
  n=$((n+1)); D=$O/test-$n; mkdir -p "$D"; IFS=: read c s l e <<END
$b
END
  export LINKS=${l:-16} EFC=${e:-200}
  if [ $c = none ]; then x=""; R10="16 32 64 128 256 512 1024 2048"; R100="100 200 400 800 1600 3200"; else x=":x2"; R10="16 32 64 128 256 512 1024 2048"; R100="100 200 400 800 1600 3200"; fi
  rm -rf "$W/$T-$n"; sh ../../15-faster/qdrant_up.sh "$BIN" "$W/$T-$n"; $P load_qdrant.py $F/$T $c ${s:-0} > "$D/load-qdrant.txt" 2>&1 || { echo "failed: qdrant $b"; kill $(pgrep -x qdrant); sleep 5; continue; }
  du -sb "$W/$T-$n/storage" >> "$D/load-qdrant.txt"
  $P time_passes.py $F/$T-test "$D/ten.npz" 7 $TEN $(for d in $R10; do echo qdrant:$d$x; done) $(for d in $ACORN; do echo qdrant:$d$x:acorn; done) > "$D/ten.txt" 2>&1 || echo "failed: ten $b"
  K=100 $P time_passes.py $F/$T-test "$D/hundred.npz" 5 $HUN $(for d in $R100; do echo qdrant:$d$x; done) $(for d in $ACORN; do [ $d -ge 100 ] && echo qdrant:$d$x:acorn; done) > "$D/hundred.txt" 2>&1 || echo "failed: hundred $b"
  $P time_load.py $F/$T-test "$D/load" 20 1,4,8 $A $B qdrant:256$x qdrant:512$x > "$D/load.txt" 2>&1 || echo "failed: load $b"
  rm -rf "$F/$T-test-changed"; ALL=$F/$T $P change_lists.py apply $F/$T-test "$F/$T-test-changed" 1000 > "$D/changes.txt" 2>&1 || echo "failed: changes $b"
  $P time_passes.py "$F/$T-test-changed" "$D/changed.npz" 5 $A $B $(for d in 64 128 256 512 1024 2048; do echo qdrant:$d$x; done) $(for d in $ACORN; do echo qdrant:$d$x:acorn; done) > "$D/changed.txt" 2>&1 || echo "failed: changed $b"
  ALL=$F/$T $P change_lists.py undo $F/$T-test "$F/$T-test-changed" 1000 >> "$D/changes.txt" 2>&1 || echo "failed: undo $b"
  kill $(pgrep -x qdrant); while pgrep -x qdrant > /dev/null; do sleep 1; done; rm -rf "$W/$T-$n"
done
echo "tested $T $(date -u +%H:%M)"
