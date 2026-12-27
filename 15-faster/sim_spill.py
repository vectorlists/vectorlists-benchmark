"""Does storing some members under a second group cut what large lists must read?  Offline, exact similarities, no codes.

Each row keeps its own group (groups.py); with a second assignment it is also stored under one more group, so a list holds
up to twice the members.  Read in order of exact centre similarity, counting every copy read (duplicates cost the same as
any member).  Second group, two ways:
  near   the second-nearest centre
  soar   the centre c (among the 32 nearest) with the least  |x - c|^2 + l <x - c1, x - c>^2 / |x - c1|^2  (c1 the own centre):
         a second group whose error points another way than the first (spilling with orthogonality-amplified residuals,
         Sun et al., NeurIPS 2023), l = 1
Scored: members read (with copies) to find this share of the exact ten, same budget for every question.

    python sim_spill.py <data folder> <groups.npz> <min share of rows> <out.txt is stdout>
"""
import sys, time, numpy as np
D, G, MIN = sys.argv[1], sys.argv[2], float(sys.argv[3]); t0 = time.time()
V = np.load(D + '/vectors.npy', mmap_mode='r'); M = np.load(D + '/masks.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy'); N = len(V)
z = np.load(G); C = z['centres'].astype('f4'); cell = z['cell'].astype('i8'); K = len(C); REV = 'reviews' in D
g = np.random.default_rng(3); Q = A
Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:10] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]
Q = Q[Q[:, 3] >= MIN * N]
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
Hq = H[Q[:, 2].astype(int)]; S = np.zeros((len(Q), N), 'f2'); near = np.zeros(N, 'i8'); soar = np.zeros(N, 'i8'); STEP = 4000
for i in range(0, N, STEP):
    X = np.array(V[i:i + STEP], 'f4'); X = X.astype('f2').astype('f4') if REV else X; X = unit(X); S[:, i:i + STEP] = Hq @ X.T
    sc = X @ C.T; c1 = cell[i:i + STEP]; sc[np.arange(len(X)), c1] = -9; top = np.argpartition(-sc, 32, axis=1)[:, :32]
    near[i:i + STEP] = top[np.arange(len(X)), np.argmax(np.take_along_axis(sc, top, 1), 1)]
    r = X - C[c1]; rn = np.maximum((r * r).sum(1), 1e-9); Ct = C[top]                       # (n, 32, d)
    rp = X[:, None, :] - Ct; loss = (rp * rp).sum(2) + np.einsum('nd,nkd->nk', r, rp) ** 2 / rn[:, None]
    soar[i:i + STEP] = top[np.arange(len(X)), np.argmin(loss, 1)]
    if i % 200000 == 0: print(i, f'{time.time() - t0:.0f} s', flush=True)
print(f'{len(Q)} questions on lists of at least {MIN:.0%} of the rows; set-up {time.time() - t0:.0f} s', flush=True)
TG = (.9, .95, .97, .98, .99); P = {k: [] for k in ('own group', 'near', 'soar')}
for qi, a in enumerate(Q):
    mem = np.flatnonzero(M[int(a[0])]); s = S[qi, mem].astype('f4'); true = s >= a[4] - 2e-3; nt = min(10, true.sum()); rank = np.argsort(np.argsort(-(C @ Hq[qi])))
    for k, second in (('own group', None), ('near', near), ('soar', soar)):
        gr = rank[cell[mem]] if second is None else np.r_[rank[cell[mem]], rank[second[mem]]]
        who = np.arange(len(mem)) if second is None else np.r_[np.arange(len(mem)), np.arange(len(mem))]
        w = who[np.argsort(gr, kind='stable')]; tp = np.flatnonzero(true[w])          # read positions of copies of true members
        _, first = np.unique(w[tp], return_index=True)                                 # each true member's first copy read
        P[k].append((np.sort(tp[first] + 1)[:nt], nt))
    if qi % 50 == 0: print(qi, f'{time.time() - t0:.0f} s', flush=True)
share = Q[:, 3] / N
def budget(rows, t):
    # the smallest budget B, the same for every question, whose mean share of the exact ten found reaches t
    allp = np.unique(np.concatenate([p for p, _ in rows] + [[0]]))
    mf = lambda B: np.mean([np.searchsorted(p, B, side='right') / n for p, n in rows])
    lo, hi = 0, len(allp) - 1
    if mf(allp[hi]) < t: return -1
    while lo < hi:
        mid = (lo + hi) // 2
        if mf(allp[mid]) >= t: hi = mid
        else: lo = mid + 1
    return int(allp[lo])
print('\nmembers read (copies included), the same number for every question, for the mean share of the exact ten to reach:')
for name, m in (('1-10%', share < .1), ('10-30%', (share >= .1) & (share < .3)), ('over 30%', share >= .3), ('all', np.ones(len(Q), bool))):
    if not m.any(): continue
    print(f'{name} ({m.sum()} questions)')
    for k in P:
        rows = [r for r, keep in zip(P[k], m) if keep]
        print(f'  {k:10s} ' + ' | '.join(f'{t}: {budget(rows, t):7d}' for t in TG), flush=True)
