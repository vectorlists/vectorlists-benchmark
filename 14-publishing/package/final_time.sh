#!/bin/sh
# The final test: both servers loaded by final_load.sh, one data set in Qdrant at a time.  sh final_time.sh <folder with arxiv/ and reviews/> <results folder> <qdrant binary> <folder with Qdrant's files> [set ...]
cd "$(dirname "$0")"; F=$1; O=$2; BIN=$3; W=$4; shift 4; P="${PYTHON:-python3}"
{ grep -m1 "model name" /proc/cpuinfo; nproc; free -m | sed -n 2p; psql -X -At -d postgres -c "SELECT version()"; "$BIN" --version; grep HugePages_ /proc/meminfo; cat /sys/kernel/mm/transparent_hugepage/enabled; $P -c "import numpy, psycopg, sys; print(sys.version.split()[0], numpy.__version__, psycopg.__version__)"; } > $O/machine.txt 2>&1
for t in ${@:-arxiv reviews}; do
  sh ../../15-faster/qdrant_up.sh $BIN $W/$t; sleep 10
  psql -X -At -d $t -c "CREATE EXTENSION IF NOT EXISTS pg_prewarm" -c "SELECT sum(pg_prewarm(c.oid)) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind IN ('r', 'i') AND (n.nspname = 'vectorlists' OR c.relname IN ('docs', 'docs_pkey', 'acl_pkey'))" > /dev/null
  echo "$t $(date -u +%H:%M)"; sh run_all.sh $t $F/$t $O/$t || echo "failed: $t"
  kill $(pgrep -x qdrant); while pgrep -x qdrant > /dev/null; do sleep 1; done
done
echo "timed $(date -u +%H:%M)"
