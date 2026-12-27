#!/bin/sh
# Our own settings on one of the wider sets, on its tuning lists only: 30 for 10 answers and 21 for 100, against 57 for Qdrant (wide_tune.sh).   sh wide_ours.sh <folder> <set> <results folder>
# SMALL="1000 2000 4000" adds these budgets, for tables much smaller than the others: 6 settings each for 10 answers and for 100.
cd "$(dirname "$0")"; F=$1; T=$2; O=$3; P="${PYTHON:-python3}"; A=""; B=""
for b in 8000 16000 32000 64000; do for p in 300 1000 2000; do for m in 2 3; do A="$A lists:$b:$p:$m"; done; done; done
A="$A lists:32000:4000:3 lists:64000:4000:3 lists:128000:2000:3 lists:128000:4000:3 lists:128000:8000:3 lists:256000:8000:3"
for b in 16000 32000 64000 128000; do for p in 1000 3000; do for m in 2 3; do B="$B lists:$b:$p:$m"; done; done; done
B="$B lists:64000:6000:3 lists:128000:6000:3 lists:128000:12000:3 lists:256000:12000:3 lists:256000:24000:3"
for b in $SMALL; do for p in 100 300 1000; do for m in 2 3; do A="$A lists:$b:$p:$m"; done; done; for p in 300 1000 3000; do for m in 2 3; do B="$B lists:$((2 * b)):$p:$m"; done; done; done
psql -X -At -d $T -c "CREATE EXTENSION IF NOT EXISTS pg_prewarm" -c "SELECT sum(pg_prewarm(c.oid)) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind IN ('r', 'i') AND (n.nspname = 'vectorlists' OR c.relname IN ('docs', 'docs_pkey', 'acl_pkey'))" > /dev/null
$P time_passes.py $F/$T-tune "$O/tune-ours.npz" 3 $A > "$O/tune-ours.txt" 2>&1 || echo "failed: ours, 10"
K=100 $P time_passes.py $F/$T-tune "$O/tune-ours-100.npz" 3 $B > "$O/tune-ours-100.txt" 2>&1 || echo "failed: ours, 100"
echo "ours tuned $T $(date -u +%H:%M)"
