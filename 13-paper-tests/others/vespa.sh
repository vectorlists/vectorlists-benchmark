#!/bin/sh
# One data set on a fresh, private Vespa 8.806.16: start it, deploy the application, load, ask, stop it and delete its files.
# usage: vespa.sh reviews|arxiv DIR OUTDIR WORKDIR PYTHON [engines.py options]
# Changed from the defaults: all cores may index, a smaller transaction log and higher disk and memory limits (the disk and memory here are small).
T=$1; D=$2; OUT=$3; W=$4; PY=$5; shift 5; HERE=$(cd "$(dirname "$0")" && pwd); export no_proxy=127.0.0.1,localhost NO_PROXY=127.0.0.1,localhost; LOADOPT=$(for a in "$@"; do case $a in n=*) echo "$a";; esac; done)
[ "$(sysctl -n vm.max_map_count)" -ge 262144 ] || sysctl -q -w vm.max_map_count=262144
docker rm -f vespa > /dev/null 2>&1; rm -rf "$W/vol" "$W/app"; mkdir -p "$W/vol/var" "$W/vol/logs"; chown -R 1000:1000 "$W/vol"; "$PY" -I "$HERE/engines.py" vespa app "$T" "$D" "$W/app" || exit 1
docker run -d --name vespa --network host -e VESPA_CONFIGSERVERS=localhost -e VESPA_HOSTNAME=localhost -v "$W/vol/var:/opt/vespa/var" -v "$W/vol/logs:/opt/vespa/logs" vespaengine/vespa:8.806.16 > /dev/null || exit 1
for i in $(seq 1 60); do curl -s -m 2 http://localhost:19071/state/v1/health | grep -q '"up"' && break; sleep 2; done
docker cp -q "$W/app" vespa:/tmp/app; docker exec -e HTTPS_PROXY= -e HTTP_PROXY= vespa /opt/vespa/bin/vespa deploy --wait 300 /tmp/app 2>&1 | grep -vE "^$" | tail -6 | cut -c1-400
for i in $(seq 1 60); do curl -s -m 2 http://localhost:8080/state/v1/health | grep -q '"up"' && break; sleep 2; done; sleep 5
"$PY" -I "$HERE/engines.py" vespa load "$T" "$D" $LOADOPT && "$PY" -I "$HERE/engines.py" vespa run "$T" "$D" "$OUT" "$@"; R=$?
du -sm "$W/vol" | cut -f1 | sed 's/$/ MB on disk at the end/'; [ $R = 0 ] || docker logs vespa 2>&1 | grep -iE "error|fatal|blocked" | tail -5 | cut -c1-300; [ -n "$KEEP" ] || { docker rm -f vespa > /dev/null; rm -rf "$W/vol" "$W/app"; }; exit $R
