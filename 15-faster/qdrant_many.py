"""Copy the many made-up lists (many_lists.py) into Qdrant: each review's 'who' becomes its old lists plus its new ones.
'remove' puts back the old lists only.

    python qdrant_many.py add|remove <reviews data folder> <many-lists folder>
"""
import sys, os, time, numpy as np
os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1'
from qdrant_client import QdrantClient, models
MODE, D, ML = sys.argv[1:4]; t0 = time.time()
qc = QdrantClient(host='127.0.0.1', port=6333, grpc_port=6334, prefer_grpc=True, timeout=600)
M = np.array(np.load(D + '/masks.npy', mmap_mode='r')); N = M.shape[1]
z = np.load(ML + '/members.npz'); keys = [k for k in z.files if k != 'kinds']
lists = np.concatenate([np.full(len(z[k]), int(k)) for k in keys]); rows = np.concatenate([z[k] for k in keys])
o = np.lexsort((lists, rows)); rows, lists = rows[o], lists[o]; cut = np.r_[0, np.flatnonzero(np.diff(rows)) + 1, len(rows)]
ops = []
for s, e in zip(cut[:-1], cut[1:]):
    r = int(rows[s]); who = np.flatnonzero(M[:, r]).tolist() + (lists[s:e].tolist() if MODE == 'add' else [])
    ops.append(models.SetPayloadOperation(set_payload=models.SetPayload(payload={'who': who}, points=[r])))
print(f'{len(ops)} reviews to change ({len(rows)} memberships); {time.time() - t0:.0f} s', flush=True)
for a in range(0, len(ops), 1000):
    qc.batch_update_points('reviews', update_operations=ops[a:a + 1000], wait=True)
    if a % 100000 == 0: print(a, f'{time.time() - t0:.0f} s', flush=True)
print(f'done, {time.time() - t0:.0f} s; collection {qc.get_collection("reviews").status}')
