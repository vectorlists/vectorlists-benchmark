"""Group all rows by similarity (k-means on unit vectors), for the grouped layout of the packed lists.

Writes <out>.npz with the K group centres (unit length), the group of every row, and every list's member count per group.
Groups are numbered so that similar groups get near numbers (the centres are themselves grouped into 64, then numbered in that order).

    python groups.py <folder with vectors.npy masks.npy> <K> <out.npz> [F]

With F, each of the K groups is split into F (k-means on its own sampled rows), giving K x F groups numbered
group * F + part: a list's members sorted by the fine group are then also sorted by the coarse group, so one stored order
serves a search that chooses fine groups and one that chooses coarse groups (coarse group = fine group // F).
"""
import sys, time, numpy as np
D, K, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]; F = int(sys.argv[4]) if len(sys.argv) > 4 else 1; t0 = time.time()
V = np.load(D + '/vectors.npy', mmap_mode='r'); M = np.load(D + '/masks.npy', mmap_mode='r'); N, dim = V.shape; g = np.random.default_rng(5); STEP = min(50000, int(5e7 // (K * F)))   # rows x groups per block under 200 MB
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
def kmeans(S, K, it):
    C = S[g.choice(len(S), K, replace=False)].copy()
    for _ in range(it):
        a = np.concatenate([(S[i:i + STEP] @ C.T).argmax(1) for i in range(0, len(S), STEP)]); n = np.bincount(a, minlength=K); o = np.argsort(a, kind='stable'); full = n > 0
        C[full] = np.add.reduceat(S[o], np.concatenate([[0], np.cumsum(n[full])[:-1]]), axis=0); C[~full] = S[g.choice(len(S), (~full).sum())]; C = unit(C)
    return C
S = unit(np.array(V[np.sort(g.choice(N, min(N, 40 * K * F), replace=False))], 'f4')); C = kmeans(S, K, 10)
top = kmeans(C, 64, 20); C = C[np.argsort((C @ top.T).argmax(1), kind='stable')]                  # near numbers for similar groups
if F > 1:
    a = np.concatenate([(S[i:i + STEP] @ C.T).argmax(1) for i in range(0, len(S), STEP)]); Cf = np.repeat(C, F, axis=0)
    for k in range(K):
        Sk = S[a == k]
        if len(Sk) >= F:
            Ck = Sk[g.choice(len(Sk), F, replace=False)].copy()
            for _ in range(10):
                b = (Sk @ Ck.T).argmax(1)
                for j in range(F):
                    if (b == j).any(): Ck[j] = Sk[b == j].sum(0)
                Ck = unit(Ck)
            Cf[k * F:(k + 1) * F] = Ck
    def assign(X):
        k = (X @ C.T).argmax(1); sub = np.einsum('nfd,nd->nf', Cf.reshape(K, F, -1)[k], X).argmax(1); return k * F + sub
    cell = np.concatenate([assign(unit(np.array(V[i:i + STEP], 'f4'))) for i in range(0, N, STEP)]).astype('i4'); C = Cf; K = K * F
else:
    cell = np.concatenate([(unit(np.array(V[i:i + STEP], 'f4')) @ C.T).argmax(1) for i in range(0, N, STEP)]).astype('i4')
counts = np.stack([np.bincount(cell[np.array(M[l])], minlength=K) for l in range(len(M))]).astype('i4')
np.savez(out, centres=C.astype('f4'), cell=cell, counts=counts)
n = np.bincount(cell, minlength=K); print(f'{D.split("/")[-1]}: {K} groups of {N} rows in {time.time() - t0:.0f} s; rows per group: median {np.median(n):.0f}, smallest {n.min()}, largest {n.max()}')
