#!/bin/sh
# One data set on a fresh, private OpenSearch 3.10.1: start it, load, ask, stop it and delete its files.  Listens on this machine only, so its security plugin is off.  4 GB for Java, the rest for the graph.
# usage: opensearch.sh reviews|arxiv DIR OUTDIR WORKDIR PYTHON [engines.py options]
T=$1; D=$2; OUT=$3; W=$4; PY=$5; shift 5; HERE=$(cd "$(dirname "$0")" && pwd); export no_proxy=127.0.0.1 NO_PROXY=127.0.0.1; LOADOPT=$(for a in "$@"; do case $a in n=*) echo "$a";; esac; done)
[ "$(sysctl -n vm.max_map_count)" -ge 262144 ] || sysctl -q -w vm.max_map_count=262144
docker rm -f opensearch > /dev/null 2>&1; rm -rf "$W/vol"; mkdir -p "$W/vol"; chown -R 1000:1000 "$W/vol"
docker run -d --name opensearch --network host -e discovery.type=single-node -e network.host=127.0.0.1 -e DISABLE_SECURITY_PLUGIN=true -e DISABLE_INSTALL_DEMO_CONFIG=true -e "OPENSEARCH_JAVA_OPTS=-Xms4g -Xmx4g" -v "$W/vol:/usr/share/opensearch/data" opensearchproject/opensearch:3.10.1 > /dev/null || exit 1
for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:9200/_cluster/health | grep -qE 'green|yellow' && break; sleep 2; done
"$PY" -I "$HERE/engines.py" opensearch load "$T" "$D" $LOADOPT && "$PY" -I "$HERE/engines.py" opensearch run "$T" "$D" "$OUT" "$@"; R=$?
du -sm "$W/vol" | cut -f1 | sed 's/$/ MB on disk at the end/'; [ $R = 0 ] || docker logs opensearch 2>&1 | grep -E "ERROR|fatal|Exception" | tail -4 | cut -c1-300; [ -n "$KEEP" ] || { docker rm -f opensearch > /dev/null; rm -rf "$W/vol"; }; exit $R
