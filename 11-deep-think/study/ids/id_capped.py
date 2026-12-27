"""Ids sort by their first code byte, so (anything, id) indexes are already grouped by cluster.  Visit the 256 id ranges nearest first,
score allowed ids until CAP were scored, fetch the best R rows.  usage: id_capped.py SIMDIR CODES.npz OUT.npy"""
import sys, numpy as np
SIM, CO, OUT = sys.argv[1:4]; z = np.load(CO); codes, CB = z['codes'], z['books']; L = CB.shape[0]
V = np.load(SIM + '/V.npy', mmap_mode='r'); H = np.load(SIM + '/H.npy'); M = np.load(SIM + '/M.npy', mmap_mode='r'); Q = np.load(SIM + '/Q.npy'); n = len(V)
cen = CB[0]; CAPS = (10000, 20000, 50000, 100000, 200000); RS = (100, 300, 1000); rows = []
def one(S, X, f, side, qid):
    q = H[qid]; s = X @ q; C = codes[S]; T = CB @ q; e = np.zeros(len(S), np.float32)
    for l in range(L): e += T[l][C[:, l]]
    k = min(10, len(S)); t10 = np.partition(-s, k - 1)[k - 1] * -1; acc = 1 - 1.0404 * (1 - t10)
    rk = np.empty(256, int); rk[np.argsort(-(cen @ q))] = np.arange(256); cr = rk[C[:, 0]]; o = np.argsort(cr, kind='stable'); r = [f, side, qid, len(S)]
    for cap in CAPS:
        sub = o[:cap]; r.append(int(cr[sub[-1]]) + 1); b = sub[np.argsort(-e[sub], kind='stable')[:max(RS)]]
        for R in RS:
            g = np.sort(s[b[:R]])[::-1][:k]; r += [float((g >= t10 - 1e-7).mean()), float((g >= acc).mean())]
    rows.append(r)
for f in np.unique(Q[:, 0]):
    S = np.flatnonzero(M[f]); X = np.array(V[S])
    for _, side, qid in Q[Q[:, 0] == f]: one(S, X, int(f), int(side), int(qid))
S = np.arange(n); X = np.array(V)
for qid in np.unique(Q[:, 2])[:200]: one(S, X, -1, 2, int(qid))
A = np.array(rows); np.save(OUT, A); sel = A[:, 3] / n; w = 1 + 2 * len(RS)
for side, sn in ((0, 'outside'), (1, 'inside'), (2, 'no filter')):
    for lo, hi in ((0, .02), (.02, .12), (.12, .3), (.3, 1.01)):
        k = (A[:, 1] == side) & (sel >= lo) & (sel < hi)
        if k.sum(): print(f'{sn:9s} {lo:.0%}-{hi:.0%} {k.sum():4d} |', ' | '.join(f'cap {c//1000}k: ranges {np.median(A[k, 4+w*i]):.0f}, R=300 exact {A[k, 4+w*i+3].mean():.3f} 2% {A[k, 4+w*i+4].mean():.3f}, R=1000 {A[k, 4+w*i+5].mean():.3f} {A[k, 4+w*i+6].mean():.3f}' for i, c in enumerate(CAPS)))
