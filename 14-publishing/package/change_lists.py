"""The same changes to the lists in both systems.   python change_lists.py apply|undo <data folder> <changed data folder> <n>
Every list gets n random rows it did not have and loses n of its own (n at most a tenth of the list). Postgres: INSERT and DELETE on acl, one transaction per list, so that the triggers of the packed lists note them
and automatic upkeep does what it does by default. Qdrant: the changed rows get their new list numbers. 'apply' writes a data folder with the new lists and the exact answers for them.
With more than 1,000 lists (YFCC's tags) only those that a question names are changed. A question on two lists that have no row in common any more is dropped."""
import sys, os, json, time, numpy as np
from common import Data, postgres, both
from qdrant_client import QdrantClient, models as m
mode, D, OUT, n = sys.argv[1], Data(sys.argv[2]), sys.argv[3], int(sys.argv[4]); g = np.random.default_rng(11); c = postgres(D.name); t0 = time.time(); say = lambda *x: print(f'{time.time() - t0:6.0f} s ', *x, flush=True)
if mode == 'apply':
    os.makedirs(OUT, exist_ok=True); new = dict(D.members); add = {}; rem = {}; named = sorted({x for l in np.unique(D.asked[:, 0]) for x in both(l) if x})
    for l in new if len(new) <= 1000 else named: r = D.members[l]; on = np.zeros(D.N, bool); on[r] = True; k = min(n, len(r) // 10); add[l] = np.sort(g.choice(np.flatnonzero(~on), k, replace=False)); rem[l] = np.sort(g.choice(r, k, replace=False)); on[add[l]] = True; on[rem[l]] = False; new[l] = np.flatnonzero(on)
    np.savez(OUT + '/members.npz', **{str(l): r for l, r in new.items()}); np.savez(OUT + '/changes.npz', **{f'add{l}': add[l] for l in add}, **{f'rem{l}': rem[l] for l in rem})
    A = D.asked.copy(); D._m = new
    for l in np.unique(A[:, 0]): r = np.flatnonzero(A[:, 0] == l); w = D.of(l); A[r, 3] = len(w); A[r, 4] = D.exact(w, A[r, 2].astype(int), 10)[:, min(10, len(w)) - 1] if len(w) else 0
    np.save(OUT + '/asked.npy', A[A[:, 3] > 0]); json.dump(D.info, open(OUT + '/info.json', 'w'))
    for f in ('vectors.npy', 'questions.npy'):
        if not os.path.exists(OUT + '/' + f): os.symlink(os.path.realpath(D.folder + '/' + f), OUT + '/' + f)
else: z = np.load(OUT + '/changes.npz'); new = D.members; L = [int(f[3:]) for f in z.files if f.startswith('add')]; add = {l: z[f'rem{l}'] for l in L}; rem = {l: z[f'add{l}'] for l in L}
ms = []
for l in add:
    t = time.perf_counter()
    with c.transaction(): c.execute('INSERT INTO acl SELECT %s, unnest(%s::int[])', (l, add[l].tolist())); c.execute('DELETE FROM acl WHERE list = %s AND doc = ANY(%s::int[])', (l, rem[l].tolist()))
    ms.append((time.perf_counter() - t) * 1e3)
say(f'Postgres: {2 * sum(map(len, add.values()))} changes, {sum(ms) / (2 * sum(map(len, add.values()))):.3f} ms each')
rows = np.unique(np.concatenate(list(add.values()) + list(rem.values()))); on = {int(i): [] for i in rows}; hit = np.zeros(D.N, bool); hit[rows] = True
for l, r in {**(Data(os.environ['ALL']).members if 'ALL' in os.environ else {}), **new}.items():          # ALL=<data folder>: lists that are loaded too but do not change, so that the changed rows keep them
    for i in r[hit[r]]: on[int(i)].append(int(l))
q = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600); ops = [m.SetPayloadOperation(set_payload=m.SetPayload(payload={'lists': on[i]}, points=[i])) for i in on]; t = time.time()
for a in range(0, len(ops), 500): q.batch_update_points(D.name, update_operations=ops[a:a + 500], wait=True)
say(f'Qdrant: {len(ops)} rows changed, {(time.time() - t) * 1e3 / len(ops):.3f} ms each')
t = time.time(); ok = 0                                    # Qdrant may reorganise its data after so many changes: wait until it says that it is done, 5 times in a row, so that this work is not in anyone's times
while mode == 'apply' and ok < 5 and time.time() - t < 3600: time.sleep(4); ok = ok + 1 if str(q.get_collection(D.name).status).lower().endswith('green') else 0
mode == 'apply' and say(f'Qdrant: settled after {time.time() - t:.0f} s' if ok == 5 else 'Qdrant: not settled after an hour')
if mode == 'undo': c.execute("SELECT vectorlists.maintain('bench')")
