#!/bin/sh
# Everything timed in the paper for one data set, on lists and questions no setting was chosen on.   sh run_all.sh <arxiv|reviews> <data folder> <results folder>
# Both servers must be running and loaded (README.md). The settings below were fixed on the development lists on 25 Dec 2026.
set -e; cd "$(dirname "$0")"; T=$1; D=$2; O=$3; P="${PYTHON:-python3}"; mkdir -p "$O"
if [ "$T" = arxiv ]; then TEN="8000:200:2 12000:200:2 16000:300:3 24000:300:3"; HUNDRED="16000:600:2 16000:1000:2 32000:1000:2 48000:1500:2.5 64000:2000:3"; A=12000:200:2; B=16000:300:3
else TEN="16000:200:2 24000:300:2 32000:300:3 48000:400:3 64000:500:3"; HUNDRED="24000:1000:2 32000:1000:2 64000:1500:2.5 96000:2000:3"; A=24000:300:2; B=48000:400:3; DEEP="128000:1000:3 256000:2000:3"; fi          # DEEP: added on 26 Dec, before the run, so that ours is also asked at 0.99 on the longest lists
ours() { for s in $1; do printf 'lists:%s ' "$s"; done; }
$P time_passes.py "$D" "$O/ten.npz" 7 $(ours "$TEN $DEEP") qdrant:32:x2 qdrant:64:x2 qdrant:128:x2 qdrant:256:x2 qdrant:512:x2 > "$O/ten.txt"
K=100 $P time_passes.py "$D" "$O/hundred.npz" 7 $(ours "$HUNDRED") qdrant:100:x1 qdrant:100:x1.5 qdrant:128:x2 qdrant:200:x2 qdrant:400:x2 qdrant:800:x2 > "$O/hundred.txt"
$P time_load.py "$D" "$O/load" 30 1,4,8 qdrant:128:x2 lists:$A qdrant:256:x2 lists:$B > "$O/load.txt"
$P change_lists.py apply "$D" "$D-changed" 1000 > "$O/changes.txt"
$P time_passes.py "$D-changed" "$O/changed.npz" 7 lists:$A lists:$B $(ours "$DEEP") qdrant:32:x2 qdrant:64:x2 qdrant:128:x2 qdrant:256:x2 qdrant:512:x2 > "$O/changed.txt"
$P change_lists.py undo "$D" "$D-changed" 1000 >> "$O/changes.txt"
