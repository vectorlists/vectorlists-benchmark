#!/bin/sh
# One data set on a fresh, private Qdrant 1.21.0 (its Linux binary, no container): start it, load, ask, stop it and delete its files.  Listens on this machine only.
# usage: qdrant.sh reviews|arxiv DIR OUTDIR WORKDIR PYTHON [engines.py options]            WORKDIR holds the qdrant binary
T=$1; D=$2; OUT=$3; W=$4; PY=$5; shift 5; HERE=$(cd "$(dirname "$0")" && pwd); export no_proxy=127.0.0.1 NO_PROXY=127.0.0.1; LOADOPT=$(for a in "$@"; do case $a in n=*) echo "$a";; esac; done)
pgrep -x qdrant > /dev/null && { echo "a Qdrant is already running"; exit 1; }
rm -rf "$W/vol"; mkdir -p "$W/vol"; (cd "$W/vol" && ulimit -n "$(ulimit -Hn)" && QDRANT__SERVICE__HOST=127.0.0.1 QDRANT__TELEMETRY_DISABLED=true QDRANT__STORAGE__STORAGE_PATH="$W/vol/storage" QDRANT__STORAGE__SNAPSHOTS_PATH="$W/vol/snapshots" exec "$W/qdrant" > "$W/log" 2>&1) &
for i in $(seq 1 30); do curl -s -m 2 http://127.0.0.1:6333/readyz | grep -q ready && break; sleep 1; done
"$PY" -I "$HERE/engines.py" qdrant load "$T" "$D" $LOADOPT && "$PY" -I "$HERE/engines.py" qdrant run "$T" "$D" "$OUT" "$@"; R=$?
du -sm "$W/vol" | cut -f1 | sed 's/$/ MB on disk at the end/'; [ $R = 0 ] || tail -5 "$W/log" | cut -c1-300; pkill -x qdrant; sleep 2; [ -n "$KEEP" ] || rm -rf "$W/vol"; exit $R
