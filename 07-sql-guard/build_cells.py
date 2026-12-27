"""Centres and a cell number per row for the plain-SQL cell kit (cells.sql), for the whole arXiv table (arxiv2m, bench/gen_arxiv_full.py).
k-means on a sample (a few Lloyd rounds), then every row goes to its nearest centre.  Row ids follow gen_arxiv_full.py: id j is vector pick[j].
Writes OUT/cen.csv (cell <tab> [vector]) and OUT/cell.csv (id,cell).   Usage: build_cells.py ARXIVDIR OUT [CELLS] [SEED]"""
import sys, numpy as np
src, out = sys.argv[1:3]; X = np.load(src + '/vectors.npy', mmap_mode='r'); N, d = X.shape; n = N - 4000
C = int(sys.argv[3]) if len(sys.argv) > 3 else int(2 * np.sqrt(n)); pick = np.random.default_rng(int(sys.argv[4]) if len(sys.argv) > 4 else 11).permutation(N)[:n]
g = np.random.default_rng(1); smp = np.sort(pick[g.choice(n, min(n, C * 48), replace=False)]); T = np.asarray(X[smp], 'f4'); cen = T[g.choice(len(T), C, replace=False)].copy()
def nearest(V, cen):
    a = np.empty(len(V), 'i4'); c2 = (cen * cen).sum(1)
    for i in range(0, len(V), 20000): a[i:i + 20000] = np.argmin(c2[None] - 2 * V[i:i + 20000] @ cen.T, 1)
    return a
for it in range(6):
    a = nearest(T, cen); cnt = np.bincount(a, minlength=C); s = np.zeros((C, d), 'f8'); np.add.at(s, a, T); ok = cnt > 0; cen[ok] = (s[ok] / cnt[ok, None]).astype('f4')
    if (~ok).any(): cen[~ok] = T[g.choice(len(T), int((~ok).sum()), replace=False)]
    print('round', it, 'empty', int((~ok).sum()), 'largest', int(cnt.max()), flush=True)
cell = np.empty(n, 'i4'); order = np.argsort(pick)          # read the file in order, write by id
for i in range(0, n, 100000):
    j = order[i:i + 100000]; cell[j] = nearest(np.asarray(X[pick[j]], 'f4'), cen); print('assigned', i + len(j), flush=True)
np.savetxt(out + '/cell.csv', np.c_[np.arange(n), cell], fmt='%d', delimiter=',')
with open(out + '/cen.csv', 'w') as f:
    for i, c in enumerate(cen): f.write('%d\t[%s]\n' % (i, ','.join('%.6g' % x for x in c)))
cnt = np.bincount(cell, minlength=C); print('cells', C, 'rows', n, 'largest', int(cnt.max()), 'smallest', int(cnt.min()), 'empty', int((cnt == 0).sum()))
