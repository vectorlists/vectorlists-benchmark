#!/bin/sh
# Qdrant with the speed options from its own documentation, on a copy of its storage (the default build stays in vol/).
# For each build: rebuild, wait for green, then ask the usual 574 questions with every setting.  Development questions.
#   sh screen_tuned.sh        run after rerun_arxiv.sh has finished
cd "$(dirname "$0")"
export no_proxy=127.0.0.1 NO_PROXY=127.0.0.1
S=$WORK; W=$S/qdrant_run; P="$S/venv_more/bin/python -I"; mkdir -p results/tuned
stop() { p=$(pgrep -x qdrant); [ -n "$p" ] && readlink /proc/$p/cwd | grep -q "^$W/" && kill $p; while pgrep -x qdrant > /dev/null; do sleep 1; done; }
stop; [ -d $W/vol_tuned ] || cp -r $W/vol $W/vol_tuned; sh qdrant_up.sh $W/qdrant $W/vol_tuned
for b in "1 none" "1 int8" "1 turbo4" "0 int8"; do
  set -- $b; n=seg$1-$2; echo "$n $(date -u +%H:%M)"
  [ "$n" = seg0-int8 ] && { stop; rm -rf $W/vol_tuned; cp -r $W/vol $W/vol_tuned; sh qdrant_up.sh $W/qdrant $W/vol_tuned; }
  timeout 5400 $P qdrant_tuned.py arxiv $1 $2 > results/tuned/build-arxiv-$n.txt 2>&1 || { echo "build failed"; tail -2 results/tuned/build-arxiv-$n.txt; continue; }
  if [ $2 = none ]; then g="qdrant:32 qdrant:64 qdrant:128 qdrant:256 qdrant:512 qdrant:64:acorn qdrant:128:acorn"
  else g=""; for e in 32 64 128 256 512; do for o in n x1 x2; do g="$g qdrant:$e:$o"; done; done; g="$g qdrant:64:x4 qdrant:64:x1+acorn"; fi
  timeout 3000 $P paired.py arxiv $S/r1/arxiv results/tuned/screen-arxiv-$n.npz $g > results/tuned/screen-arxiv-$n.txt 2>&1
done
echo "done $(date -u +%H:%M)"
