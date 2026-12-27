#!/bin/sh
# Every comparison on the reviews: same rules as rerun_arxiv.sh (raw gRPC, large pages for both, gap 112, V).
# Qdrant's reviews collection starts with the 10,000 made-up lists in it, so those are timed first and then taken out.
#   sh rerun_reviews.sh <step>...      steps: many10000 clean rounds k100 load updates many1000
cd "$(dirname "$0")"
export no_proxy=127.0.0.1 NO_PROXY=127.0.0.1
S=$WORK; R=$S/r1; P=$S/venv_more/bin/python
green() { sleep 5; for i in $(seq 1 720); do s=$(curl -s -m 5 http://127.0.0.1:6333/collections/reviews | $P -I -c "import json,sys; print(json.load(sys.stdin)['result']['status'])" 2>/dev/null); [ "$s" = green ] && return; [ "$s" = red ] && break; sleep 10; done; echo "Qdrant not green: $s"; }
rounds() {  # <data folder> <out folder> <systems...>
  D=$1; O=$2; shift 2; mkdir -p $O
  for rep in 1 2; do for s in "$@"; do timeout 1800 $P -I paired.py reviews $D $O/$(echo $s | tr ":" "-")-r$rep.npz $s > /dev/null 2>&1; done; done
}
many() {  # <n lists>: our layout for the made-up lists, two rounds, then drop it
  M=$R/reviews-many$1; Q="psql -h /var/run/postgresql -p 5544 -U postgres -d more -q"
  $Q -c "CREATE TABLE public.acl_many$1 (principal int, doc_id int)" -c "\copy public.acl_many$1 FROM '$M/acl.csv' CSV" -c "ANALYZE public.acl_many$1"
  sh build/grouped_layout_second.sh more many$1 reviews16k reviews acl_many$1 64 $S/sim/second-reviews16k.csv 999999999 > results/build-many$1-2.txt 2>&1
  $Q -c "DROP TABLE public.acl_many$1"
  export WARM_ASKED=$R/reviews/asked.npy; shift 0
  rounds $M results/many-reviews-$1-2 qdrant:16 ours:8000:100:112:fAE2:c:many$1 qdrant:32 ours:16000:200:112:fAE2:c:many$1 qdrant:64 ours:16000:300:112:fAE3:c:many$1 qdrant:128
  unset WARM_ASKED
  $Q -c "DROP TABLE pl2.many$1_grouped_t, pl2.many$1_dir_t, pl2.many$1_changes"
}
for step in "$@"; do
  green; echo "$step $(date -u +%H:%M)"
  case $step in
  many10000) many 10000 ;;
  many1000) $P -I qdrant_many.py add $R/reviews $R/reviews-many1000 > results/qdrant-many1000-add-2.txt 2>&1; green; many 1000 ;;
  clean) $P -I qdrant_many.py remove $R/reviews $R/reviews-many10000 > results/qdrant-many10000-remove.txt 2>&1
         $P -I updates.py revert reviews $R/reviews reviews16ks 1000 $R/reviews-changed > results/updates-reviews-revert.txt 2>&1
         sh build/delta.sh more reviews16ks reviews16k_cell reviews > /dev/null 2>&1 ;;
  rounds) rounds $R/reviews results/rounds-reviews-2 qdrant:32 ours:16000:200:112:fAE2V:c:reviews16ks qdrant:64 ours:24000:300:112:fAE2V:c:reviews16ks qdrant:128 ours:32000:300:112:fAE3V:c:reviews16ks qdrant:256 ours:48000:400:112:fAE3V:c:reviews16ks qdrant:512 ours:64000:500:112:fAE3V:c:reviews16ks ;;
  k100) [ -f $R/reviews-k100/asked.npy ] || $P -I exact_k.py reviews $R/reviews 100 $R/reviews-k100; export K=100
        rounds $R/reviews-k100 results/k100-reviews-1 qdrant:100 ours:24000:1000:112:fAE2V:c:reviews16ks qdrant:128 ours:32000:1000:112:fAE2V:c:reviews16ks qdrant:256 ours:64000:1500:112:fAE2.5V:c:reviews16ks qdrant:512 ours:96000:2000:112:fAE3V:c:reviews16ks qdrant:1024; export K=10 ;;
  load) mkdir -p results/load-reviews-2; rm -f results/load-reviews-2.txt
        for c in 1 4 8; do for s in qdrant:128 ours:24000:300:112:fAE2V:c:reviews16ks qdrant:256 ours:48000:400:112:fAE3V:c:reviews16ks; do
          timeout 600 $P -I load.py reviews $R/reviews results/load-reviews-2/$(echo $s | tr ":" "-")-c$c.npz $c 30 $s >> results/load-reviews-2.txt 2>&1; done; done ;;
  updates) $P -I updates.py apply reviews $R/reviews reviews16ks 1000 $R/reviews-changed > results/updates-reviews-3-apply.txt 2>&1
        sh build/delta.sh more reviews16ks reviews16k_cell reviews > /dev/null 2>&1; green
        rounds $R/reviews-changed results/updates-reviews-3 qdrant:32 ours:16000:200:112:fAE2DV:c:reviews16ks qdrant:64 ours:32000:300:112:fAE3DV:c:reviews16ks qdrant:128 ours:48000:400:112:fAE3DV:c:reviews16ks qdrant:256 qdrant:512
        $P -I updates.py revert reviews $R/reviews reviews16ks 1000 $R/reviews-changed >> results/updates-reviews-3-apply.txt 2>&1
        sh build/delta.sh more reviews16ks reviews16k_cell reviews > /dev/null 2>&1 ;;
  esac
done
green; echo "done $(date -u +%H:%M)"
