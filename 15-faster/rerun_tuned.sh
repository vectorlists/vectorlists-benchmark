#!/bin/sh
# Every comparison against the best Qdrant build found (screen_tuned.sh, results/tuned): an 8-bit copy of the vectors kept in
# memory, twice as many candidates as answers fetched from it and re-scored at full precision (x2).
# Two alternating rounds, or with PASSES=<n> in the environment n short passes (passes.py); Qdrant must be green before each step; raw gRPC; large memory pages for both systems.
#   sh rerun_tuned.sh <arxiv|reviews> <run number> <step>...      steps: rounds screen100 k100 load updates
cd "$(dirname "$0")"
export no_proxy=127.0.0.1 NO_PROXY=127.0.0.1
S=$WORK; R=$S/r1; P="$S/venv_more/bin/python -I"; T=$1; V=$2; shift 2
if [ $T = arxiv ]; then DB=postgres; L=arxiv16ks; C=arxiv16k_cell; A="8000:200:112:fAE2V 12000:200:112:fAE2V 16000:300:112:fAE3V 24000:300:112:fAE3V"
  H="16000:600:112:fAE2V 16000:1000:112:fAE2V 32000:1000:112:fAE2V 48000:1500:112:fAE2.5V 64000:2000:112:fAE3V"; U="12000:200:112:fAE2DV 16000:300:112:fAE3DV 24000:300:112:fAE3DV"; B1=12000:200:112:fAE2V; B2=16000:300:112:fAE3V
else DB=more; L=reviews16ks; C=reviews16k_cell; A="16000:200:112:fAE2V 24000:300:112:fAE2V 32000:300:112:fAE3V 48000:400:112:fAE3V 64000:500:112:fAE3V"
  H="24000:1000:112:fAE2V 32000:1000:112:fAE2V 64000:1500:112:fAE2.5V 96000:2000:112:fAE3V"; U="16000:200:112:fAE2DV 32000:300:112:fAE3DV 48000:400:112:fAE3DV"; B1=24000:300:112:fAE2V; B2=48000:400:112:fAE3V; fi
green() { sleep 5; for i in $(seq 1 720); do s=$(curl -s -m 5 http://127.0.0.1:6333/collections/$T | $P -c "import json,sys; print(json.load(sys.stdin)['result']['status'])" 2>/dev/null); [ "$s" = green ] && return; [ "$s" = red ] && break; sleep 10; done; echo "Qdrant not green: $s"; }
rounds() {  # <data folder> <out folder> <systems...>
  D=$1; O=$2; shift 2
  if [ -n "$PASSES" ]; then $P passes.py $T $D $O.npz $PASSES "$@" > $O.txt 2>&1 || echo "failed: $O"; return; fi   # short passes, all systems together
  mkdir -p $O
  for rep in 1 2; do for s in "$@"; do timeout 1800 $P paired.py $T $D $O/$(echo $s | tr ":" "-")-r$rep.npz $s > /dev/null 2>&1 || echo "failed: $s"; done; done
}
mix() {  # <ours settings> -- <qdrant settings>: alternate the two
  a=$1; b=$2; out=""; for q in $b; do o=${a%% *}; [ -n "$o" ] && out="$out ours:$o:c:$L"; out="$out qdrant:$q"; case "$a" in *" "*) a=${a#* } ;; *) a="" ;; esac; done; echo $out; }
for step in "$@"; do
  green; echo "$T $step $(date -u +%H:%M)"; export K=10
  case $step in
  rounds) rounds $R/$T results/rounds-$T-$V $(mix "$A" "32:x2 64:x2 128:x2 256:x2 512:x2") ;;
  screen100) [ -f $R/$T-k100/asked.npy ] || $P exact_k.py $T $R/$T 100 $R/$T-k100
        export K=100; timeout 3000 $P paired.py $T $R/$T-k100 results/tuned/screen100-$T.npz qdrant:100:n qdrant:100:x1 qdrant:100:x1.5 qdrant:100:x2 qdrant:200:x1 qdrant:200:x1.5 qdrant:200:x2 qdrant:400:x2 qdrant:800:x2 qdrant:100 qdrant:256 > results/tuned/screen100-$T.txt 2>&1 ;;
  k100) export K=100; rounds $R/$T-k100 results/k100-$T-$V $(mix "$H" "100:x1.5 128:x2 200:x2 400:x2 800:x2") ;;
  load) O=results/load-$T-$V; mkdir -p $O; rm -f $O.txt
        for c in 1 4 8; do for s in qdrant:128:x2 ours:$B1:c:$L qdrant:256:x2 ours:$B2:c:$L; do timeout 600 $P load.py $T $R/$T $O/$(echo $s | tr ":" "-")-c$c.npz $c 30 $s >> $O.txt 2>&1; done; done ;;
  updates) O=results/updates-$T-$V; $P updates.py apply $T $R/$T $L 1000 $R/$T-changed > $O-apply.txt 2>&1
        sh build/delta.sh $DB $L $C $T > /dev/null 2>&1; green
        rounds $R/$T-changed $O $(mix "$U" "32:x2 64:x2 128:x2 256:x2 512:x2")
        $P updates.py revert $T $R/$T $L 1000 $R/$T-changed >> $O-apply.txt 2>&1; sh build/delta.sh $DB $L $C $T > /dev/null 2>&1 ;;
  esac
done
green; echo "done $(date -u +%H:%M)"
