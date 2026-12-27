#!/bin/sh
# Other forms of Qdrant's data on the lists of the final test: one segment, and one segment with the denser graph that was fastest on GloVe (64 links, construction depth 800). Asked with one client and with 1, 4 and 8.
# Choosing Qdrant's form on the test lists themselves can only favour Qdrant.   sh run_builds.sh <arxiv|reviews> <data folder> <results folder> <qdrant binary> <folder for Qdrant's files>
cd "$(dirname "$0")"; T=$1; D=$2; O=$(realpath -m "$3"); BIN=$4; W=$5; P="${PYTHON:-python3}"
if [ "$T" = arxiv ]; then A=lists:12000:200:2; B=lists:16000:300:3; TEN="lists:8000:200:2 $A $B lists:24000:300:3"; HUN="lists:16000:1000:2 lists:32000:1000:2 lists:48000:1500:2.5 lists:64000:2000:3"
else A=lists:24000:300:2; B=lists:48000:400:3; TEN="lists:16000:200:2 $A lists:32000:300:3 $B lists:64000:500:3 lists:128000:1000:3 lists:256000:2000:3"; HUN="lists:24000:1000:2 lists:32000:1000:2 lists:64000:1500:2.5 lists:96000:2000:3"; fi
for f in one-segment:16:200 one-segment-dense:64:800; do
  n=${f%%:*}; r=${f#*:}; o=$O/$n/$T; mkdir -p "$o"; rm -rf "$W/$T-$n"; sh ../../15-faster/qdrant_up.sh "$BIN" "$W/$T-$n"
  LINKS=${r%:*} EFC=${r#*:} $P load_qdrant.py "$D" int8 1 > "$o/load-qdrant.txt" 2>&1 || { echo "failed: load $T $n"; continue; }
  du -sb "$W/$T-$n/storage" >> "$o/load-qdrant.txt"
  $P time_passes.py "$D" "$o/ten.npz" 5 $TEN qdrant:16:x2 qdrant:32:x2 qdrant:64:x2 qdrant:128:x2 qdrant:256:x2 qdrant:512:x2 > "$o/ten.txt" 2>&1 || echo "failed: ten $T $n"
  K=100 $P time_passes.py "$D" "$o/hundred.npz" 5 $HUN qdrant:100:x1 qdrant:128:x2 qdrant:200:x2 qdrant:400:x2 qdrant:800:x2 > "$o/hundred.txt" 2>&1 || echo "failed: hundred $T $n"
  $P time_load.py "$D" "$o/load" 20 1,4,8 $A $B qdrant:64:x2 qdrant:128:x2 qdrant:256:x2 > "$o/load.txt" 2>&1 || echo "failed: load $T $n"
  # again, because Qdrant can get faster in the first half hour after a build
  $P time_passes.py "$D" "$o/ten-later.npz" 5 $TEN qdrant:16:x2 qdrant:32:x2 qdrant:64:x2 qdrant:128:x2 qdrant:256:x2 qdrant:512:x2 > "$o/ten-later.txt" 2>&1 || echo "failed: ten again $T $n"
  K=100 $P time_passes.py "$D" "$o/hundred-later.npz" 5 $HUN qdrant:100:x1 qdrant:128:x2 qdrant:200:x2 qdrant:400:x2 qdrant:800:x2 > "$o/hundred-later.txt" 2>&1 || echo "failed: hundred again $T $n"
  kill $(pgrep -x qdrant); while pgrep -x qdrant > /dev/null; do sleep 1; done; rm -rf "$W/$T-$n"
done
echo "builds done $T $(date -u +%H:%M)"
