"""Time for Postgres to hand over the allowed movies of each list, which the 'sent' route to another engine needs first.   usage: time_lookup.py lists.npz OUT.npy
Written into the repository after the run, from the shell script that ran it on 24 December; the rows it made then are results/lookup.npy (list, movies in it, median ms of five)."""
import sys, time, numpy as np, psycopg
c = psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=more', autocommit=True); L = np.load(sys.argv[1])['movies']; o = []
for p in range(len(L)):
    t = []
    for _ in range(6): t0 = time.perf_counter(); r = c.execute('SELECT movie FROM lists WHERE principal = %s', (p,), binary=True).fetchall(); t.append((time.perf_counter() - t0) * 1e3)
    assert len(r) == L[p].sum(); o.append((p, len(r), np.median(t[1:])))
np.save(sys.argv[2], np.array(o)); [print(int(a), int(b), round(m, 2)) for a, b, m in o]
