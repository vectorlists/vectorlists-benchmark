#!/bin/sh
# What follows rerun_tuned.sh on arXiv: load on Qdrant's one-segment build, then every comparison on the reviews, with
# Qdrant's 8-bit build throughout.  The reviews collection starts with the 10,000 made-up lists and the update round's
# changes in it, so those lists are timed first and then both are taken out.
#   sh rerun_rest.sh <step>...     steps: load1seg pg5gb reviews-build many10000 clean main many1000
cd "$(dirname "$0")"
export no_proxy=127.0.0.1 NO_PROXY=127.0.0.1
S=$WORK; R=$S/r1; W=$S/qdrant_run; P="$S/venv_more/bin/python -I"; Q="psql -h /var/run/postgresql -p 5544 -U postgres -d more -q"
stop() { p=$(pgrep -x qdrant); [ -n "$p" ] && readlink /proc/$p/cwd | grep -q "^$W/" && kill $p; while pgrep -x qdrant > /dev/null; do sleep 1; done; }
green() { sleep 5; for i in $(seq 1 720); do s=$(curl -s -m 5 http://127.0.0.1:6333/collections/$1 | $P -c "import json,sys; print(json.load(sys.stdin)['result']['status'])" 2>/dev/null); [ "$s" = green ] && return; [ "$s" = red ] && break; sleep 10; done; echo "Qdrant not green: $s"; }
many() {  # <n lists>: our layout for them, two alternating rounds, then drop it
  M=$R/reviews-many$1; O=results/many-reviews-$1-2; mkdir -p $O
  $Q -c "CREATE TABLE public.acl_many$1 (principal int, doc_id int)" -c "\copy public.acl_many$1 FROM '$M/acl.csv' CSV" -c "ANALYZE public.acl_many$1"
  sh build/grouped_layout_second.sh more many$1 reviews16k reviews acl_many$1 64 $S/sim/second-reviews16k.csv 999999999 > results/build-many$1-2.txt 2>&1
  $Q -c "DROP TABLE public.acl_many$1"
  export WARM_ASKED=$R/reviews/asked.npy
  for rep in 1 2; do for s in qdrant:16:x2 ours:8000:100:112:fAE2:c:many$1 qdrant:32:x2 ours:16000:200:112:fAE2:c:many$1 qdrant:64:x2 ours:16000:300:112:fAE3:c:many$1 qdrant:128:x2; do
    timeout 1800 $P paired.py reviews $M $O/$(echo $s | tr ":" "-")-r$rep.npz $s > /dev/null 2>&1 || echo "failed: $s"; done; done
  unset WARM_ASKED; $Q -c "DROP TABLE pl2.many$1_grouped_t, pl2.many$1_dir_t, pl2.many$1_changes"
}
for step in "$@"; do
  echo "$step $(date -u +%H:%M)"
  case $step in
  load1seg) # first: is a question faster when it was asked just before?  (the screens ask it once per setting in a row)
        K=100 $P paired.py arxiv $R/arxiv-k100 results/tuned/repeat-k100-arxiv.npz qdrant:200:x2 ours:16000:1000:112:fAE2V:c:arxiv16ks > results/tuned/repeat-k100-arxiv-once.txt 2>&1
        K=100 $P paired.py arxiv $R/arxiv-k100 results/tuned/repeat-k100-arxiv-4.npz qdrant:200:x2 qdrant:200:x2 qdrant:200:x2 qdrant:200:x2 > results/tuned/repeat-k100-arxiv-4.txt 2>&1
        $P qdrant_tuned.py arxiv 1 int8 > results/tuned/build-arxiv-seg1-int8-again.txt 2>&1; O=results/load-arxiv-1segment; mkdir -p $O; rm -f $O.txt
        for c in 1 4 8; do for s in qdrant:128:x2 qdrant:256:x2; do timeout 600 $P load.py arxiv $R/arxiv $O/$(echo $s | tr ":" "-")-c$c.npz $c 30 $s >> $O.txt 2>&1; done; done ;;
  pg5gb)  # Postgres down from 8 to 5 GB of shared memory (all it needs for the reviews), so that Qdrant's 6.5 GB fit beside it
        G=/usr/lib/postgresql/16/bin/pg_ctl; A=/var/lib/postgresql/steer
        su postgres -c "$G -D $A -m fast -w stop" > /dev/null; echo 2750 > /proc/sys/vm/nr_hugepages; grep HugePages_Total /proc/meminfo
        su postgres -c "$G -D $A -l $A/server.log -w -o '-c huge_pages=on -c shared_buffers=5GB' start" > /dev/null 2>&1 < /dev/null; $Q -At -c "SHOW shared_buffers" -c "SHOW huge_pages"
        $Q -At -c "CREATE EXTENSION IF NOT EXISTS pg_prewarm" -c "SELECT relname, pg_size_pretty(pg_relation_size(oid)), pg_prewarm(oid) FROM pg_class WHERE oid IN ('reviews'::regclass, 'pl2.reviews16ks_grouped_t'::regclass, 'pl2.reviews16ks_dir_t'::regclass)" ;;
  reviews-build) stop; rm -rf $W/vol_tuned; sh qdrant_up.sh $W/qdrant $W/vol_reviews; green reviews; timeout 7200 $P qdrant_tuned.py reviews 0 int8 > results/tuned/build-reviews-seg0-int8.txt 2>&1 || echo "build failed"
        [ -n "$($Q -At -c "SELECT to_regclass('pl2.reviews16ks_v8l')")" ] || $P build/v8lists.py more reviews16ks $R/reviews cosine 5000 half > results/build-v8lists-reviews.txt 2>&1 ;;
  many10000) green reviews; many 10000 ;;
  many1000) $P qdrant_many.py add $R/reviews $R/reviews-many1000 > results/qdrant-many1000-add-2.txt 2>&1; green reviews; many 1000 ;;
  clean) $P qdrant_many.py remove $R/reviews $R/reviews-many10000 > results/qdrant-many10000-remove.txt 2>&1
        $P updates.py revert reviews $R/reviews reviews16ks 1000 $R/reviews-changed > results/updates-reviews-revert.txt 2>&1
        sh build/delta.sh more reviews16ks reviews16k_cell reviews > /dev/null 2>&1; green reviews ;;
  main) PASSES=7 sh rerun_tuned.sh reviews 3 rounds screen100 k100 load updates ;;
  esac
done
echo "all done $(date -u +%H:%M)"
