#!/bin/sh
# One data set on a fresh, private Milvus 3.0.8: start it, load, ask, stop it and delete its files.  Embedded etcd, local storage, reachable only from this machine's network namespace.
# usage: milvus.sh reviews|arxiv DIR OUTDIR WORKDIR PYTHON [engines.py options]
# Changed from the defaults: all cores may build the index, and dropped segments and old log files are deleted after minutes instead of hours (the disk here is small).
T=$1; D=$2; OUT=$3; W=$4; PY=$5; shift 5; HERE=$(cd "$(dirname "$0")" && pwd); export no_proxy=127.0.0.1 NO_PROXY=127.0.0.1
docker rm -f milvus > /dev/null 2>&1; rm -rf "$W/vol"; mkdir -p "$W/vol"; chown -R 999:999 "$W/vol"
printf 'listen-client-urls: http://127.0.0.1:2379\nadvertise-client-urls: http://127.0.0.1:2379\nquota-backend-bytes: 4294967296\nauto-compaction-mode: revision\nauto-compaction-retention: "1000"\n' > "$W/embedEtcd.yaml"
docker run -d --name milvus --network host --security-opt seccomp:unconfined -e ETCD_USE_EMBED=true -e ETCD_DATA_DIR=/var/lib/milvus/etcd -e ETCD_CONFIG_PATH=/milvus/configs/embedEtcd.yaml -e COMMON_STORAGETYPE=local -e DEPLOY_MODE=STANDALONE \
  -e COMMON_BUILDINDEXTHREADPOOLRATIO=1 -e DATACOORD_GC_DROPTOLERANCE=300 -e DATACOORD_GC_INTERVAL=120 -e ROCKSMQ_RETENTIONTIMEINMINUTES=5 -e ROCKSMQ_RETENTIONSIZEINMB=512 -e ROCKSMQ_TICKTIMEINSECONDS=60 \
  -v "$W/vol:/var/lib/milvus" -v "$W/embedEtcd.yaml:/milvus/configs/embedEtcd.yaml" milvusdb/milvus:v3.0.8 milvus run standalone > /dev/null || exit 1
for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:9091/healthz | grep -q OK && break; sleep 2; done
"$PY" -I "$HERE/engines.py" milvus load "$T" "$D" && "$PY" -I "$HERE/engines.py" milvus run "$T" "$D" "$OUT" "$@"; R=$?
sleep 420; du -sm "$W/vol" | cut -f1 | sed 's/$/ MB on disk seven minutes after the last question, when dropped segments are gone/'; docker logs milvus 2>&1 | grep -E "FATAL|panic" | head -3 | cut -c1-300; docker rm -f milvus > /dev/null; rm -rf "$W/vol"; exit $R
