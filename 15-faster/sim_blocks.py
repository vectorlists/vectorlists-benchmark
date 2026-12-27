"""Finer groups against what is really read: whole 32-member blocks and 96-member chunks.

A list's members are stored in group order (then id), in blocks of 32 and chunks of 96 (as pl2.arxiv_grouped_t). A search
takes the nearest groups (by exact centre similarity, as a stand-in for the coded centre estimate) until it has B members,
then reads every block that holds one of them. Scored: share of the exact ten in the blocks read, members in those blocks,
chunks touched, and the number of centres scored to choose. Layouts compared on the same questions:

  4096        the database's groups now (pl2.arxiv_cell; centre = normalised mean of the group's rows)
  16384       flat, groups.py K 16384
  4096x4 fine     groups.py K 4096 F 4, choosing among the 16384 fine groups
  4096x4 coarse   the same stored order, choosing among the 4096 coarse groups (fine // 4)

    python sim_blocks.py <data folder> <db group csv> <16384 npz> <4096x4 npz>
"""
import sys, time, numpy as np
D, CSV, G16, G4x4 = sys.argv[1:5]; t0 = time.time()
V = np.load(D + '/vectors.npy', mmap_mode='r'); M = np.load(D + '/masks.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy'); N = len(V)
g = np.random.default_rng(3); Q = A
Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:10] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]
Q = Q[Q[:, 3] >= .01 * N]
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
Hq = unit(H[Q[:, 2].astype(int)]); S = np.zeros((len(Q), N), 'f2')
cells = {'4096': np.loadtxt(CSV, delimiter=',', dtype='i8')[:, 1], '16384': np.load(G16)['cell'].astype('i8'), '4096x4 fine': np.load(G4x4)['cell'].astype('i8')}
cells['4096x4 coarse'] = cells['4096x4 fine'] // 4
cent = {k: np.zeros((c.max() + 1, V.shape[1]), 'f4') for k, c in cells.items()}
for i in range(0, N, 100000):
    X = unit(np.array(V[i:i + 100000], 'f4')); S[:, i:i + 100000] = Hq @ X.T
    for k, c in cells.items(): np.add.at(cent[k], c[i:i + 100000], X)
cent = {k: unit(c) for k, c in cent.items()}; print(f'{len(Q)} questions; set-up {time.time() - t0:.0f} s', flush=True)
BS = (2000, 4000, 8000, 12000, 16000, 24000, 32000, 48000); R = {k: np.zeros((len(Q), len(BS), 3)) for k in cells}
for qi, a in enumerate(Q):
    mem = np.flatnonzero(M[int(a[0])]); s = S[qi, mem].astype('f4'); true = s >= a[4] - 2e-3; nt = min(10, true.sum())
    for k, c in cells.items():
        gm = c[mem]; o = np.lexsort((mem, gm)); pos = np.empty(len(mem), 'i8'); pos[o] = np.arange(len(mem))
        rank = np.argsort(np.argsort(-(cent[k] @ Hq[qi]))); cnt = np.bincount(rank[gm], minlength=len(cent[k])); cum = np.cumsum(cnt)
        for bi, B in enumerate(BS):
            p = min(np.searchsorted(cum, B) + 1, len(cum)); chosen = rank[gm] < p
            blk = np.zeros(len(mem) // 32 + 1, bool); blk[pos[chosen] // 32] = True; read = blk[pos // 32]
            ch = np.unique(pos[read] // 96).size
            R[k][qi, bi] = (min(10, (read & true).sum()) / nt, read.sum(), ch)
    if qi % 100 == 0: print(qi, f'{time.time() - t0:.0f} s', flush=True)
share = Q[:, 3] / N; bands = (('1-10%', (share < .1)), ('10-30%', (share >= .1) & (share < .3)), ('over 30%', share >= .3))
print('\nshare of the exact ten in the blocks read / members read / chunks touched, mean over questions; centres scored to choose in brackets')
for name, m in bands:
    print(f'{name} ({m.sum()} questions)')
    for k in cells:
        print(f'  {k:14s} [{len(cent[k]):5d}] ' + ' | '.join(f'B {B // 1000:2d}k {R[k][m, bi, 0].mean():.3f} {R[k][m, bi, 1].mean():6.0f} {R[k][m, bi, 2].mean():4.0f}' for bi, B in enumerate(BS)))
np.savez('$WORK/sim/sim-blocks.npz', asked=Q, BS=BS, **{k.replace(' ', '_'): v for k, v in R.items()})
