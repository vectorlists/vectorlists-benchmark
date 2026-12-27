#!/bin/sh
# Inside PostgreSQL, on the same unseen lists: pgvector untouched and tuned, one index per list, packed lists.   sh run_inside.sh <folder with arxiv/ and reviews/> <results folder>
# Stock settings were chosen in round one on the development lists: the fastest that found 0.95 on average, and the one that met it on every list. One index per list (arXiv, up to 120,000 rows)
# is the fastest end of the range that partitioning by role can reach, at the highest cost in space.
cd "$(dirname "$0")"; F=$1; O=$2; P="${PYTHON:-python3}"
$P time_passes.py $F/arxiv $O/arxiv/inside.npz 3 stock:untouched stock:400:25000 stock:200:100000 exact lists:12000:200:2 lists:16000:300:3 > $O/arxiv/inside.txt 2>&1 || echo "failed: inside arxiv"
UPTO=120000 $P time_passes.py $F/arxiv $O/arxiv/each.npz 5 each:10 each:20 each:40 each:80 each:160 lists:8000:200:2 lists:12000:200:2 lists:16000:300:3 > $O/arxiv/each.txt 2>&1 || echo "failed: each arxiv"
$P time_passes.py $F/reviews $O/reviews/inside.npz 3 stock:untouched stock:400:100000 stock:1000:100000 exact lists:24000:300:2 lists:48000:400:3 > $O/reviews/inside.txt 2>&1 || echo "failed: inside reviews"
echo "inside done $(date -u +%H:%M)"
