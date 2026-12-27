"""Lists that changed since they were packed: the same membership changes in both systems, then timed by paired.py.

For every list: n rows that were not on it are added, n of its rows are removed (n capped at a tenth of the list), chosen at
random (seed 11). Ours records them in pl2.<layout>_changes ('+' added, '-' removed; the packed copy is left as it was);
Qdrant gets each changed row's new list numbers ('who'). The exact ten of every question is computed again for the changed
lists, and a data folder is written for paired.py (links to the vectors and questions, the new asked.npy).

    python updates.py apply  <arxiv|reviews> <data folder> <layout> <n> <new data folder>
    python updates.py revert <arxiv|reviews> <data folder> <layout> <n> <new data folder>     (undo both, from the saved changes)
"""
import sys, os, time, numpy as np, psycopg
os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1'
MODE, T, D, L, n, OUT = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), sys.argv[6]
from qdrant_client import QdrantClient, models
qc = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600)
V = np.load(D + '/vectors.npy', mmap_mode='r'); M = np.load(D + '/masks.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy'); N = len(V)
db = {'arxiv': 'postgres', 'reviews': 'more'}[T]; REV = T == 'reviews'
con = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={db}', autocommit=True); cur = con.cursor()
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
CH = OUT + '/changes.npz'
if MODE == 'apply':
    os.makedirs(OUT, exist_ok=True); g = np.random.default_rng(11); add, rem = {}, {}
    for l in range(len(M)):
        m = np.array(M[l]); k = min(n, m.sum() // 10); add[l] = np.sort(g.choice(np.flatnonzero(~m), k, replace=False)); rem[l] = np.sort(g.choice(np.flatnonzero(m), k, replace=False))
    np.savez(CH, **{f'add{l}': add[l] for l in add}, **{f'rem{l}': rem[l] for l in rem})
else:
    z = np.load(CH); add = {l: z[f'add{l}'] for l in range(len(M))}; rem = {l: z[f'rem{l}'] for l in range(len(M))}
t0 = time.time()
# ours: the change table
if MODE == 'apply':
    with cur.copy(f"COPY pl2.{L}_changes (key, id, op) FROM STDIN") as cp:
        for l in add:
            for i in add[l]: cp.write_row((l, int(i), '+'))
            for i in rem[l]: cp.write_row((l, int(i), '-'))
else:
    cur.execute(f"TRUNCATE pl2.{L}_changes")
cur.execute(f"VACUUM ANALYZE pl2.{L}_changes")
print(f'ours: {cur.execute(f"SELECT count(*) FROM pl2.{L}_changes").fetchone()[0]} changes in pl2.{L}_changes ({time.time() - t0:.0f} s)', flush=True)
# Qdrant: every changed row's new list numbers
changed = np.unique(np.concatenate([add[l] for l in add] + [rem[l] for l in rem]))
who = {int(i): set(np.flatnonzero(np.asarray(M[:, i])).tolist()) for i in changed}
if MODE == 'apply':
    for l in add:
        for i in add[l]: who[int(i)].add(l)
        for i in rem[l]: who[int(i)].discard(l)
ops = [models.SetPayloadOperation(set_payload=models.SetPayload(payload={'who': sorted(who[i])}, points=[i])) for i in who]
for a in range(0, len(ops), 500): qc.batch_update_points(T, update_operations=ops[a:a + 500], wait=True)
print(f'Qdrant: {len(ops)} rows given new list numbers ({time.time() - t0:.0f} s)', flush=True)
if MODE == 'revert': sys.exit(0)
# the exact ten again, for the changed lists
A2 = A.copy()
for l in np.unique(A[:, 0]).astype(int):
    m = np.array(M[l]); m[add[l]] = True; m[rem[l]] = False; mem = np.flatnonzero(m); r = np.flatnonzero(A[:, 0] == l)
    best = np.full((len(r), 10), -9.0, 'f4')
    for a in range(0, len(mem), 200000):
        X = np.array(V[mem[a:a + 200000]], 'f4'); X = unit(X.astype('f2').astype('f4') if REV else X); s = H[A[r, 2].astype(int)] @ X.T
        best = -np.sort(-np.concatenate([best, s], 1), 1)[:, :10]
    A2[r, 3] = len(mem); A2[r, 4] = best[:, min(9, len(mem) - 1)]
for f in ('vectors.npy', 'questions.npy', 'masks.npy', 'lists.npz'):
    if os.path.exists(D + '/' + f) and not os.path.exists(OUT + '/' + f): os.symlink(os.path.realpath(D + '/' + f), OUT + '/' + f)
np.save(OUT + '/asked.npy', A2)
print(f'exact ten computed again for {len(A2)} questions; tenth similarity moved for {(np.abs(A2[:, 4] - A[:, 4]) > 1e-6).sum()} ({time.time() - t0:.0f} s)')
