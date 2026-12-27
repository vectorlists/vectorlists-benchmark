"""Simulation: which members must be read, when each list is stored in group order in chunks of PER members, and the chunks are
chosen (a) by the group centres, as pick_ranges() does, or (b) by each chunk's own mean vector.  Counts members read until the
exact ten are all inside (scored as the share found if reading stops at a budget), over the tuning questions.  No codes: this
measures the choice of chunks only.      python sim_chunks.py <data folder> <cell.csv> <groups.npz> PER"""
import sys, numpy as np
D, cellf, G, PER = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy'); M = np.load(D + '/masks.npy', mmap_mode='r')
cell = np.loadtxt(cellf, delimiter=',', dtype=np.int64)[:, 1]
C = np.load(G)['centres'].astype('f4')
# the bytea numbering: groups ordered by super group (as load_groups.py), recomputed here the same way
K = len(C); S = int(round(K ** .5)); rng = np.random.default_rng(0); sc = C[rng.choice(K, S, replace=False)].copy()
for _ in range(20):
    a = np.argmax(C @ sc.T, 1)
    for s in range(S):
        m = C[a == s]; sc[s] = m.mean(0) if len(m) else C[rng.integers(K)]
    sc /= np.linalg.norm(sc, axis=1, keepdims=True)
order = np.argsort(np.argmax(C @ sc.T, 1), kind='stable'); Cn = C[order]          # Cn[g] is the centre of group g as numbered in the db
budgets = (4000, 8000, 12000, 16000, 24000, 32000)
res = {b: {'grp': [], 'chunk': []} for b in budgets}; size = []
for p in np.unique(A[:, 0]).astype(int):
    ids = np.flatnonzero(M[p]); ids = ids[np.lexsort((ids, cell[ids]))]            # storage order: (group, id)
    X = np.asarray(V[ids], 'f4'); n = len(ids); nch = (n + PER - 1) // PER
    ch = np.arange(n) // PER
    cm = np.zeros((nch, X.shape[1]), 'f4'); np.add.at(cm, ch, X); cm /= np.linalg.norm(cm, axis=1, keepdims=True)
    g = cell[ids]; ug, gstart = np.unique(g, return_index=True); gend = np.append(gstart[1:], n)
    for a in A[A[:, 0] == p]:
        q = H[int(a[2])]; s = X @ q; good = s >= a[4] - 1e-6; need = min(10, int(a[3]))
        # (a) groups by centre, then the chunks that hold them
        go = np.argsort(-(Cn[ug] @ q)); cs = np.cumsum(gend[go] - gstart[go])
        # (b) chunks by their mean
        co = np.argsort(-(cm @ q))
        for b in budgets:
            if n <= b: res[b]['grp'].append((1.0, n)); res[b]['chunk'].append((1.0, n)); continue
            k = np.searchsorted(cs, b) + 1; take = np.zeros(nch, bool)
            for gi in go[:k]: take[gstart[gi] // PER: (gend[gi] - 1) // PER + 1] = True
            rd = take[ch]; res[b]['grp'].append(((good & rd).sum() / need, rd.sum()))
            take = np.zeros(nch, bool); take[co[:(b + PER - 1) // PER]] = True; rd = take[ch]
            res[b]['chunk'].append(((good & rd).sum() / need, rd.sum()))
        size.append(n)
size = np.array(size); bands = ((0, 1e4), (1e4, 1e5), (1e5, 3e5), (3e5, 2e6))
print(f'chunks of {PER}; share of the exact ten inside the members read (members actually read), by list size; all {len(size)} questions')
for b in budgets:
    for k in ('grp', 'chunk'):
        r = np.array(res[b][k])
        print(f'budget {b:6d} {k:6s} all {r[:, 0].mean():.3f} ({r[:, 1].mean():7.0f})  ' + '  '.join(f'{int(lo):>7d}+: {r[(size >= lo) & (size < hi), 0].mean():.3f} ({r[(size >= lo) & (size < hi), 1].mean():6.0f})' for lo, hi in bands))
