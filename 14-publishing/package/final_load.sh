#!/bin/sh
# Loads and builds for the final test, one after the other so that the build times are clean.  sh final_load.sh <folder with arxiv/ and reviews/> <results folder> <qdrant binary> <folder for Qdrant's files>
cd "$(dirname "$0")"; F=$1; O=$2; BIN=$3; W=$4; P="${PYTHON:-python3}"; mkdir -p "$O"
for t in arxiv reviews; do $P load_postgres.py $F/$t > $O/load-postgres-$t.txt 2>&1 || echo "failed: postgres $t"; done
for t in arxiv reviews; do
  sh ../../15-faster/qdrant_up.sh $BIN $W/$t; $P load_qdrant.py $F/$t > $O/load-qdrant-$t.txt 2>&1 || echo "failed: qdrant $t"
  du -sb $W/$t/storage >> $O/load-qdrant-$t.txt; kill $(pgrep -x qdrant); while pgrep -x qdrant > /dev/null; do sleep 1; done
done
# for the comparisons inside PostgreSQL: pgvector's own index, and on arXiv one index per list of up to 120,000 rows
$P load_postgres.py $F/arxiv stock each:120000 > $O/load-stock-arxiv.txt 2>&1 || echo "failed: stock arxiv"
$P load_postgres.py $F/reviews stock > $O/load-stock-reviews.txt 2>&1 || echo "failed: stock reviews"
echo "loaded $(date -u +%H:%M)"
