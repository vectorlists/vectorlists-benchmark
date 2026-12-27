#!/bin/sh
# Start the private Qdrant (1.21.0 Linux binary, as in ../13-paper-tests/others/qdrant.sh) on a kept storage folder, on this
# machine only, and wait until it is ready.  One data set per folder, so only that one is held in memory.
#   sh qdrant_up.sh <qdrant binary> <folder>        (stop it with: pkill -x qdrant)
B=$1; W=$2; pgrep -x qdrant > /dev/null && { echo "a Qdrant is already running"; exit 1; }
mkdir -p "$W"; (cd "$W" && ulimit -n "$(ulimit -Hn)" && QDRANT__SERVICE__HOST=127.0.0.1 QDRANT__TELEMETRY_DISABLED=true QDRANT__STORAGE__STORAGE_PATH="$W/storage" QDRANT__STORAGE__SNAPSHOTS_PATH="$W/snapshots" exec "$B" > "$W/log" 2>&1) &
for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:6333/readyz 2>/dev/null | grep -q ready && { echo ready; exit 0; }; sleep 1; done; echo "not ready"; exit 1
