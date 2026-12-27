"""A second group for every row, chosen so that its error points another way than the first's (as sim_spill.py 'soar':
among the 32 nearest other centres, the least |x - c|^2 + l <x - c1, x - c>^2 / |x - c1|^2, l = 1; Sun et al., NeurIPS 2023).
Writes (id, second group) in the numbering stored by load_groups.py, read off its cells csv (id, own group).

    python second_groups.py <data folder> <groups.npz> <cells.csv from load_groups.py> <out.csv>
"""
import sys, time, numpy as np
D, G, CELLS, out = sys.argv[1:5]; t0 = time.time()
V = np.load(D + '/vectors.npy', mmap_mode='r'); N = len(V); REV = 'reviews' in D
z = np.load(G); C = z['centres'].astype('f4'); cell = z['cell'].astype('i8'); K = len(C)
stored = np.loadtxt(CELLS, delimiter=',', dtype='i8')[:, 1]; perm = np.full(K, -1); perm[cell] = stored
assert (perm[cell] == stored).all(), 'the cells csv does not match the groups'
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9); soar = np.zeros(N, 'i8'); STEP = 4000
for i in range(0, N, STEP):
    X = np.array(V[i:i + STEP], 'f4'); X = unit(X.astype('f2').astype('f4') if REV else X)
    sc = X @ C.T; c1 = cell[i:i + STEP]; sc[np.arange(len(X)), c1] = -9; top = np.argpartition(-sc, 32, axis=1)[:, :32]
    r = X - C[c1]; rn = np.maximum((r * r).sum(1), 1e-9); rp = X[:, None, :] - C[top]
    soar[i:i + STEP] = top[np.arange(len(X)), np.argmin((rp * rp).sum(2) + np.einsum('nd,nkd->nk', r, rp) ** 2 / rn[:, None], 1)]
np.savetxt(out, np.c_[np.arange(N), perm[soar]], fmt='%d', delimiter=',')
print(f'{out}: {N} rows, second group differs from the own one for all: {bool((perm[soar] != stored).all())}; {time.time() - t0:.0f} s')
