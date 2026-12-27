#!/bin/sh
# Tuning on one of the wider sets, on its tuning lists only.  sh wide_tune.sh <folder with SET, SET-tune, SET-test> <set> <results folder> <qdrant binary> <folder for Qdrant's files> [build ...]
# A build is COPY[:SEGMENTS[:LINKS:DEPTH]] (segments 0: Qdrant's own choice; links per row and construction depth of the graph, 16 and 200 if not given). Every build is asked with and without re-ranking more candidates and with ACORN. Three passes each: a screen, the finalists are timed again.
cd "$(dirname "$0")"; F=$1; T=$2; O=$3; BIN=$4; W=$5; shift 5; P="${PYTHON:-python3}"; mkdir -p "$O"
[ -s "$O/load-postgres.txt" ] || $P load_postgres.py $F/$T > "$O/load-postgres.txt" 2>&1 || echo "failed: postgres"
sh ../../15-faster/qdrant_up.sh "$BIN" "$W/$T"
for b in ${@:-int8 none int8:1 int8:1:64:800 int8:0:64:800}; do
  IFS=: read c s l e <<END
$b
END
  export LINKS=${l:-16} EFC=${e:-200}; n=$(echo "$b" | tr ':' '-')
  $P load_qdrant.py $F/$T $c ${s:-0} > "$O/load-qdrant-$n.txt" 2>&1 || { echo "failed: qdrant $b"; continue; }
  du -sb "$W/$T/storage" >> "$O/load-qdrant-$n.txt"
  if [ $c = none ]; then A="qdrant:16 qdrant:32 qdrant:64 qdrant:128 qdrant:256 qdrant:512 qdrant:1024 qdrant:2048 qdrant:128:acorn"
  else A="qdrant:64:x1 qdrant:16:x2 qdrant:32:x2 qdrant:64:x2 qdrant:128:x2 qdrant:256:x2 qdrant:512:x2 qdrant:1024:x2 qdrant:2048:x2 qdrant:128:x4 qdrant:512:x4 qdrant:128:x2:acorn"; fi
  $P time_passes.py $F/$T-tune "$O/tune-qdrant-$n.npz" 3 $A > "$O/tune-qdrant-$n.txt" 2>&1 || echo "failed: timing $b"
done
kill $(pgrep -x qdrant); echo "tuned $T $(date -u +%H:%M)"
