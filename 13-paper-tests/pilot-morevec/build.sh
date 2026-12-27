#!/bin/sh
# Encoder output -> database -> design tables.  usage: build.sh DIR      (DIR holds convert.py's and questions.py's output and codes12.npz)
set -e; H="$(cd "$(dirname "$0")" && pwd)"; D=$1; Q="psql -h /var/run/postgresql -p 5544 -U postgres -d more -v ON_ERROR_STOP=1 -q"
until [ -s "$D/codes12.npz" ]; do sleep 5; done; sleep 2
python3 -I "$H/load.py" "$D" "$D/codes12.npz"
$Q -c "ALTER SYSTEM SET autovacuum = off" -c "SELECT pg_reload_conf()" > /dev/null      # its snapshots stop VACUUM from marking pages visible
$Q -v part=lists -f "$H/designs.sql"
for p in codes bits runs parent; do $Q -v part=$p -f "$H/designs.sql" & done; wait
for t in bitcodes rcode acl_int acl_code acl_uid acl_bit acl_runs child_bit movie_runs movies lists reviews; do $Q -c "VACUUM (FREEZE, ANALYZE) $t"; done
$Q -At -c "SELECT relname, reltuples::bigint, round(pg_relation_size(oid) / 1048576.0) || ' MB', relallvisible, relpages FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'i') ORDER BY 1"; echo finished
