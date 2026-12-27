"""Median server-side execution time of a few statements, from EXPLAIN (ANALYZE, TIMING OFF), repeated.
Usage: server_ms.py dbname reps 'label=SQL' ...   (SQL may use :q for a prepared question bytea from setup)"""
import sys, json, statistics, psycopg
db, reps = sys.argv[1], int(sys.argv[2])
with psycopg.connect(f"host=/var/run/postgresql port=5544 user=postgres dbname={db}", autocommit=True,
                     options="-c paradedb.enable_custom_scan=off -c max_parallel_workers_per_gather=0 -c jit=off") as c:
    for arg in sys.argv[3:]:
        label, sql = arg.split('=', 1)
        ts = []
        for _ in range(reps):
            plan = c.execute("EXPLAIN (ANALYZE, TIMING OFF, FORMAT JSON) " + sql).fetchone()[0]
            ts.append(plan[0]['Execution Time'])
        ts.sort()
        print(f"{label:40s} median {statistics.median(ts):7.3f} ms   best {ts[0]:7.3f}   90th {ts[int(.9 * len(ts))]:7.3f}")
