#!/bin/sh
# Many lists, each with one question (many_lists.py).   sh run_many.sh <prepared reviews folder> <out folder for the lists> <results folder> <qdrant binary> <folder for Qdrant's files>
cd "$(dirname "$0")"; R=$1; D=$2; O=$3; BIN=$4; W=$5; P="${PYTHON:-python3}"; mkdir -p "$O"
$P many_lists.py $R $D > $O/lists.txt && $P load_postgres.py $D > $O/load-postgres.txt || { echo "failed: lists or postgres"; exit 1; }
sh ../../15-faster/qdrant_up.sh $BIN $W; $P load_qdrant.py $D > $O/load-qdrant.txt 2>&1 || echo "failed: qdrant"
kill $(pgrep -x qdrant); while pgrep -x qdrant > /dev/null; do sleep 1; done; sh ../../15-faster/qdrant_up.sh $BIN $W; sleep 10      # a fresh start, so that nothing about a list is remembered
psql -X -At -d many -c "CREATE EXTENSION IF NOT EXISTS pg_prewarm" -c "SELECT sum(pg_prewarm(c.oid)) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind IN ('r', 'i') AND (n.nspname = 'vectorlists' OR c.relname IN ('docs', 'docs_pkey', 'acl_pkey'))" > /dev/null
ONCE=1 $P time_passes.py $D $O/once.npz 1 lists:16000:300:3 qdrant:64:x2 > $O/once.txt 2>&1 || echo "failed: once"
$P time_passes.py $D $O/later.npz 5 lists:8000:200:2 lists:16000:300:3 qdrant:16:x2 qdrant:32:x2 qdrant:64:x2 qdrant:128:x2 > $O/later.txt 2>&1 || echo "failed: later"
kill $(pgrep -x qdrant); while pgrep -x qdrant > /dev/null; do sleep 1; done; echo "many done $(date -u +%H:%M)"
