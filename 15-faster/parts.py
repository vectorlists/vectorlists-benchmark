"""Server time of each step of the grouped search, per list, over that list's tuning questions (EXPLAIN ANALYZE, TIMING OFF):
pick_ranges alone; pick plus reading and scanning the ranges; and the whole statement.  Also counts ranges and chunks.
    python parts.py <arxiv|reviews> <data folder> BUDGET RERANK WIDE GAP LIST ..."""
import sys, time, struct, statistics, numpy as np, psycopg
from psycopg.adapt import Dumper
from psycopg.pq import Format
sys.argv, lists = sys.argv[:8], [int(x) for x in sys.argv[8:]]
T, D, b, r, w, g = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]), int(sys.argv[6]) if len(sys.argv) > 6 else 4
src = open('<repository>/15-faster/try_pick2.py').read()
sys.argv = ['x', T, D, '/dev/null']; exec(src[src.index('V = np.load'):src.index('ms = np.zeros')])
PICK = f"SELECT pl2.pick_ranges('{T}', 1, l.dir, %(q)b::real[], %(b)s::int, {per}, %(w)s::real, %(g)s::int) p FROM pl2.{T}_dir l WHERE l.key = %(p)s::int"
SCAN = SQL[:SQL.index('SELECT d.id')] + SQL[SQL.index('    SELECT pl2.top_int4'):SQL.index(')::int[])')] .replace('    SELECT pl2.top_int4', 'SELECT pl2.top_int4')
def server(sql, arg):
    return cur.execute('EXPLAIN (ANALYZE, TIMING OFF, FORMAT JSON) ' + sql, arg).fetchone()[0][0]['Execution Time']
print(f'{T} budget {b} rerank {r} wide {w} gap {g}: median server ms per list')
print('list  members  pick   pick+scan  whole   ranges  chunks')
for p in lists:
    qs = A[A[:, 0] == p][:30]; t1, t2, t3, nr, nc = [], [], [], [], []
    for a in qs:
        arg = {'p': p, 'q': H[int(a[2])], 'r': r, 'b': b, 'w': w, 'g': g}
        t1.append(server(PICK, arg)); t2.append(server(SCAN, arg)); t3.append(server(SQL, arg))
        rg = cur.execute(PICK, arg).fetchone()[0]; nr.append(len(rg) // 2); nc.append(sum(rg[i + 1] - rg[i] + 1 for i in range(0, len(rg), 2)))
    print(f'{p:4d} {int(qs[0][3]):8d}  {statistics.median(t1):5.2f}   {statistics.median(t2):5.2f}    {statistics.median(t3):5.2f}   {statistics.median(nr):5.0f}  {statistics.median(nc):6.0f}')
