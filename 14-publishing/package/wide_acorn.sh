#!/bin/sh
# The test lists of one of the wider sets once more, with Qdrant's second way of walking its graph (ACORN) beside the usual one. For sets where ACORN was Qdrant's fastest in some group while tuning.
# sh wide_acorn.sh <folder> <set> <results folder> <qdrant binary> <folder for Qdrant's files> "<build> ..." "<ours, 10 answers>" "<ours, 100 answers>" ["<ours, after changes>"]      Builds as in wide_test.sh.
# With the last argument, only the lists after changes are asked (acorn-<n>/changed.npz), nothing else is repeated.
cd "$(dirname "$0")"; F=$1; T=$2; O=$(realpath -m "$3"); BIN=$4; W=$5; P="${PYTHON:-python3}"; n=0; BUILDS=$6; TEN=$7; HUN=$8; shift; CH=$8
for b in $BUILDS; do
  n=$((n+1)); D=$O/acorn-$n; mkdir -p "$D"; IFS=: read c s l e <<END
$b
END
  export LINKS=${l:-16} EFC=${e:-200}; rm -rf "$W/$T-$n"; sh ../../15-faster/qdrant_up.sh "$BIN" "$W/$T-$n"; $P load_qdrant.py $F/$T $c ${s:-0} > "$D/load-qdrant${CH:+-changed}.txt" 2>&1 || { echo "failed: qdrant $b"; kill $(pgrep -x qdrant); sleep 5; continue; }
  if [ -n "$CH" ]; then
    rm -rf "$F/$T-test-changed"; ALL=$F/$T $P change_lists.py apply $F/$T-test "$F/$T-test-changed" 1000 > "$D/changes.txt" 2>&1 || echo "failed: changes $b"
    $P time_passes.py "$F/$T-test-changed" "$D/changed.npz" 5 $CH $(for d in 32 64 128 256 512 1024; do echo qdrant:$d:x2; done) $(for d in 16 32 64 128 256; do echo qdrant:$d:x2:acorn; done) > "$D/changed.txt" 2>&1 || echo "failed: changed $b"
    ALL=$F/$T $P change_lists.py undo $F/$T-test "$F/$T-test-changed" 1000 >> "$D/changes.txt" 2>&1 || echo "failed: undo $b"
  else
  $P time_passes.py $F/$T-test "$D/ten.npz" 5 $TEN $(for d in 32 64 128 256 512 1024; do echo qdrant:$d:x2; done) $(for d in 16 32 64 128 256; do echo qdrant:$d:x2:acorn; done) > "$D/ten.txt" 2>&1 || echo "failed: ten $b"
  K=100 $P time_passes.py $F/$T-test "$D/hundred.npz" 3 $HUN $(for d in 100 400 800 1600; do echo qdrant:$d:x2; done) $(for d in 100 200 400; do echo qdrant:$d:x2:acorn; done) > "$D/hundred.txt" 2>&1 || echo "failed: hundred $b"
  fi
  kill $(pgrep -x qdrant); while pgrep -x qdrant > /dev/null; do sleep 1; done; rm -rf "$W/$T-$n"; echo "acorn $b $(date -u +%H:%M)"
done
