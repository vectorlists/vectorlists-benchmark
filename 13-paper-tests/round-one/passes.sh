#!/bin/bash
# The timed passes, one after another with nothing else running.   passes.sh grid|final DIR          DIR holds reviews/ and arxiv/ with the files build.py and run.py read
# grid: every setting in grid.json once, then the two settings per design are chosen.   final: only those, twice, designs in a new random order each time.
cd "$(dirname "$0")" && export OMP_NUM_THREADS=1 && mkdir -p results
if [ "$1" = grid ]; then
  python3 -I run.py reviews $2/reviews results/grid-reviews all seed=1 resume && python3 -I score.py reviews $2/reviews results/grid-reviews sizes=1 choose=results/chosen-reviews.json > results/grid-reviews.txt
  python3 -I run.py arxiv $2/arxiv results/grid-arxiv all per=10 seed=2 resume && python3 -I score.py arxiv $2/arxiv results/grid-arxiv sizes=1 choose=results/chosen-arxiv.json > results/grid-arxiv.txt
else
  for i in 1 2; do for t in reviews arxiv; do python3 -I run.py $t $2/$t results/final-$t-$i all pick=results/chosen-$t.json seed=1$i resume || exit 1; done; done
  for t in reviews arxiv; do python3 -I score.py $t $2/$t results/final-$t-1,results/final-$t-2 sizes=1 > results/final-$t.txt; done
  python3 -I compare.py results/chosen-reviews.json,results/final-reviews-1,results/final-reviews-2 results/chosen-arxiv.json,results/final-arxiv-1,results/final-arxiv-2 > results/who-goes-on.txt
fi
