#!/bin/sh
# Every arXiv comparison: Qdrant through its raw gRPC stub (results/client-cost.txt), large memory pages for both systems
# (README, "Large memory pages"), ours with prefetching without pins (gap 112) and the 8-bit copy of the small lists (V).
# Two alternating rounds; Qdrant must be green before each step.
cd "$(dirname "$0")"
R=$WORK/r1; P=$WORK/venv_more/bin/python
green() { for i in $(seq 1 360); do s=$(curl -s -m 5 http://127.0.0.1:6333/collections/arxiv | $P -I -c "import json,sys; print(json.load(sys.stdin)['result']['status'])" 2>/dev/null); [ "$s" = green ] && return; sleep 10; done; echo "Qdrant not green"; }
rounds() {  # <data folder> <out folder> <systems...>
  D=$1; O=$2; shift 2; mkdir -p $O
  for rep in 1 2; do for s in "$@"; do timeout 1500 $P -I paired.py arxiv $D $O/$(echo $s | tr ":" "-")-r$rep.npz $s > /dev/null 2>&1; done; done
}
green; echo "rounds $(date -u +%H:%M)"
rounds $R/arxiv results/rounds-arxiv-6 qdrant:32 ours:8000:200:112:fAE2V:c:arxiv16ks qdrant:64 ours:12000:200:112:fAE2V:c:arxiv16ks qdrant:128 ours:16000:300:112:fAE3V:c:arxiv16ks qdrant:256 ours:24000:300:112:fAE3V:c:arxiv16ks qdrant:512
echo "100 answers $(date -u +%H:%M)"; export K=100
rounds $R/arxiv-k100 results/k100-arxiv-3 qdrant:100 ours:16000:600:112:fAE2V:c:arxiv16ks qdrant:128 ours:16000:1000:112:fAE2V:c:arxiv16ks qdrant:256 ours:32000:1000:112:fAE2V:c:arxiv16ks qdrant:512 ours:48000:1500:112:fAE2.5V:c:arxiv16ks qdrant:1024 ours:64000:2000:112:fAE3V:c:arxiv16ks
export K=10; echo "load $(date -u +%H:%M)"; mkdir -p results/load-arxiv-3; rm -f results/load-arxiv-3.txt
for c in 1 4 8; do for s in qdrant:128 ours:12000:200:112:fAE2V:c:arxiv16ks qdrant:256 ours:16000:300:112:fAE3V:c:arxiv16ks; do
  timeout 600 $P -I load.py arxiv $R/arxiv results/load-arxiv-3/$(echo $s | tr ":" "-")-c$c.npz $c 30 $s >> results/load-arxiv-3.txt 2>&1; done; done
echo "updates $(date -u +%H:%M)"
timeout 1800 $P -I updates.py apply arxiv $R/arxiv arxiv16ks 1000 $R/arxiv-changed > results/updates-arxiv-3-apply.txt 2>&1
sh build/delta.sh postgres arxiv16ks arxiv16k_cell arxiv > /dev/null 2>&1; green
rounds $R/arxiv-changed results/updates-arxiv-3 qdrant:32 ours:12000:200:112:fAE2DV:c:arxiv16ks qdrant:64 ours:16000:300:112:fAE3DV:c:arxiv16ks qdrant:128 ours:24000:300:112:fAE3DV:c:arxiv16ks qdrant:256 qdrant:512
timeout 1800 $P -I updates.py revert arxiv $R/arxiv arxiv16ks 1000 $R/arxiv-changed >> results/updates-arxiv-3-apply.txt 2>&1
sh build/delta.sh postgres arxiv16ks arxiv16k_cell arxiv > /dev/null 2>&1; green
echo "done $(date -u +%H:%M)"
