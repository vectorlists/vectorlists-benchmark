#!/bin/bash
# passes.py on arXiv for the Qdrant build that is running.   sh passes_arxiv.sh <label, e.g. seg0> <repeats> [step...]   steps: k10 k100
cd "$(dirname "$0")"; export no_proxy=127.0.0.1 NO_PROXY=127.0.0.1
S=$WORK; P="$S/venv_more/bin/python -I"; L=$1; N=$2; shift 2; G=112; Y=c:arxiv16ks
for s in "${@:-k10 k100}"; do for step in $s; do case $step in
k10) $P passes.py arxiv $S/r1/arxiv results/passes/arxiv-$L.npz $N qdrant:32:x2 qdrant:64:x2 qdrant:128:x2 qdrant:256:x2 qdrant:512:x2 \
      ours:8000:200:$G:fAE2V:$Y ours:12000:200:$G:fAE2V:$Y ours:16000:300:$G:fAE3V:$Y ours:24000:300:$G:fAE3V:$Y > results/passes/arxiv-$L.txt 2>&1 ;;
k100) K=100 $P passes.py arxiv $S/r1/arxiv-k100 results/passes/arxiv-$L-k100.npz $N qdrant:100:x1 qdrant:100:x1.5 qdrant:200:x1 qdrant:200:x2 qdrant:400:x2 qdrant:800:x2 \
      ours:16000:600:$G:fAE2V:$Y ours:16000:1000:$G:fAE2V:$Y ours:32000:1000:$G:fAE2V:$Y ours:48000:1500:$G:fAE2.5V:$Y ours:64000:2000:$G:fAE3V:$Y > results/passes/arxiv-$L-k100.txt 2>&1 ;;
esac; done; done
