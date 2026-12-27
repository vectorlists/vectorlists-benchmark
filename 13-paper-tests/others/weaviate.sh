#!/bin/sh
# One data set on a fresh, private Weaviate 1.41.3 (its Linux binary, no container): start it, load, ask, stop it and delete its files.  Listens on this machine only.
# usage: weaviate.sh reviews|arxiv DIR OUTDIR WORKDIR PYTHON [engines.py options]            WORKDIR holds the weaviate binary
T=$1; D=$2; OUT=$3; W=$4; PY=$5; shift 5; HERE=$(cd "$(dirname "$0")" && pwd); export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost; LOADOPT=$(for a in "$@"; do case $a in n=*) echo "$a";; esac; done)
pgrep -x weaviate > /dev/null && { echo "a Weaviate is already running"; exit 1; }
rm -rf "$W/vol"; mkdir -p "$W/vol"; (cd "$W/vol" && ulimit -n "$(ulimit -Hn)" && PERSISTENCE_DATA_PATH="$W/vol/data" AUTHENTICATION_ANONYMOUS_ACCESS_ENABLED=true DEFAULT_VECTORIZER_MODULE=none CLUSTER_HOSTNAME=node1 CLUSTER_ADVERTISE_ADDR=127.0.0.1 DISABLE_TELEMETRY=true DISK_USE_READONLY_PERCENTAGE=0 DISK_USE_WARNING_PERCENTAGE=0 exec "$W/weaviate" --host 127.0.0.1 --port 8080 --scheme http > "$W/log" 2>&1) &
for i in $(seq 1 30); do curl -s -m 2 -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/v1/.well-known/ready | grep -q 200 && break; sleep 1; done
"$PY" -I "$HERE/engines.py" weaviate load "$T" "$D" $LOADOPT && "$PY" -I "$HERE/engines.py" weaviate run "$T" "$D" "$OUT" "$@"; R=$?
[ -z "$AFTER" ] || eval "$AFTER"                                  # a second run on the same server, if asked for
du -sm "$W/vol" | cut -f1 | sed 's/$/ MB on disk at the end/'; [ $R = 0 ] || tail -5 "$W/log" | cut -c1-300; pkill -x weaviate; sleep 2; [ -n "$KEEP" ] || rm -rf "$W/vol"; exit $R
