#!/bin/bash
# Marks the committed raw rows again and compares the output with the committed text.  usage: mark_again.sh DIR OUTDIR      DIR holds reviews/ and arxiv/; writes only to OUTDIR
D=$(realpath "$1"); O=$(realpath "$2"); cd "$(dirname "$0")/.."; export OMP_NUM_THREADS=1
( python3 -I score.py reviews $D/reviews results/grid-reviews sizes=1 choose=$O/chosen-reviews.json > $O/grid-reviews.txt 2>$O/e1; python3 -I score.py reviews $D/reviews results/final-reviews-1,results/final-reviews-2 sizes=1 > $O/final-reviews.txt 2>$O/e2 ) &
( python3 -I score.py arxiv $D/arxiv results/grid-arxiv sizes=1 choose=$O/chosen-arxiv.json > $O/grid-arxiv.txt 2>$O/e3; python3 -I score.py arxiv $D/arxiv results/final-arxiv-1,results/final-arxiv-2 sizes=1 > $O/final-arxiv.txt 2>$O/e4 ) &
( (python3 -I crossing.py arxiv $D/arxiv; python3 -I crossing.py reviews $D/reviews) > $O/crossing.txt 2>$O/e5; python3 -I compare.py results/chosen-reviews.json,results/final-reviews-1,results/final-reviews-2 results/chosen-arxiv.json,results/final-arxiv-1,results/final-arxiv-2 > $O/who-goes-on.txt 2>$O/e6 ) &
wait
for f in grid-reviews.txt grid-arxiv.txt final-reviews.txt final-arxiv.txt who-goes-on.txt chosen-reviews.json chosen-arxiv.json; do cmp -s $O/$f results/$f && echo "same: $f" || echo "DIFFERENT: $f ($(diff $O/$f results/$f | grep -c '^[<>]') lines)"; done
diff $O/crossing.txt results/crossing.txt > /dev/null && echo "same: crossing.txt" || echo "crossing.txt: $(diff $O/crossing.txt results/crossing.txt | grep -c '^[<>]') lines differ"
cat $O/e? | tail -5; echo finished
