"""Time for Postgres to hand over a list, which every 'sent' route needs first: the allowed movies (reviews) or papers (arXiv), read by the same one client.   usage: lookup.py reviews|arxiv DIR OUT.npy
Rows: list, values in it, median ms of five after one unscored read.  The values arrive as Python numbers; packing them for an engine is inside that engine's own time."""
import sys, time, numpy as np, psycopg
T, D, OUT = sys.argv[1:4]; rev = T == 'reviews'; c = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={"more" if rev else "postgres"}', autocommit=True)
want = np.load(D + '/lists.npz')['movies'].sum(1) if rev else np.load(D + '/masks.npy', mmap_mode='r').sum(1); q = 'SELECT movie FROM lists WHERE principal = %s' if rev else 'SELECT doc_id FROM acl_int WHERE principal = %s'; o = []
for p in range(len(want)):
    t = []
    for _ in range(6): t0 = time.perf_counter(); r = c.execute(q, (p,), binary=True).fetchall(); t.append((time.perf_counter() - t0) * 1e3)
    assert len(r) == want[p], (p, len(r), want[p]); o.append((p, len(r), np.median(t[1:])))
o = np.array(o); np.save(OUT, o); print(T, len(o), 'lists, mean', o[:, 2].mean().round(1), 'ms, smallest', o[o[:, 1].argmin()], 'largest', o[o[:, 1].argmax()])
