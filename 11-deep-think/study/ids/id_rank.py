"""Rank every allowed row by the code in its id, fetch the best R, order them by the true score.
usage: id_rank.py SIMDIR CODES.npz OUT.npy [levels to use]"""
import sys, numpy as np
SIM, CO, OUT = sys.argv[1:4]; z = np.load(CO); codes, CB = z['codes'], z['books']; L = int(sys.argv[4]) if len(sys.argv) > 4 else CB.shape[0]
V = np.load(SIM + '/V.npy', mmap_mode='r'); H = np.load(SIM + '/H.npy'); M = np.load(SIM + '/M.npy', mmap_mode='r'); Q = np.load(SIM + '/Q.npy')
RS = (10, 30, 100, 200, 300, 500, 1000, 2000); rows = []; n = len(V)
def one(S, X, f, side, qid):
    q = H[qid]; s = X @ q; C = codes[S]; T = CB[:L] @ q; e = np.zeros(len(S), np.float32)
    for l in range(L): e += T[l][C[:, l]]
    k = min(10, len(S)); top = np.argpartition(-s, k - 1)[:k]; t10 = s[top].min(); acc = 1 - 1.0404 * (1 - t10)
    o = np.argsort(-e, kind='stable')[:max(RS)]; so = s[o]; r = [f, side, qid, len(S), t10, float(np.corrcoef(s, e)[0, 1]), float((s - e).std())]
    for R in RS:
        g = np.sort(so[:R])[::-1][:k]; r += [float((g >= t10 - 1e-7).mean()), float((g >= acc).mean())]
    rows.append(r)
if len(sys.argv) > 5:  # no filter: every row allowed
    S = np.arange(n); X = np.array(V)
    for qid in np.unique(Q[:, 2])[:100]: one(S, X, -1, 2, int(qid))
else:
    for f in np.unique(Q[:, 0]):
        S = np.flatnonzero(M[f]); X = np.array(V[S])
        for _, side, qid in Q[Q[:, 0] == f]: one(S, X, int(f), int(side), int(qid))
A = np.array(rows); np.save(OUT, A); sel = A[:, 3] / n
def show(name, k):
    if k.sum() == 0: return
    a = A[k]; print(f'{name:34s} {k.sum():5d}  A median {int(np.median(a[:,3])):7d}  corr {a[:,5].mean():.3f} err {a[:,6].mean():.3f} | exact ten found after R = ' + ' '.join(f'{R}:{a[:,7+2*i].mean():.3f}' for i, R in enumerate(RS)) + ' | within 2% ' + ' '.join(f'{R}:{a[:,8+2*i].mean():.3f}' for i, R in enumerate(RS[:6])))
print(f'levels used {L}, code bytes {L}')
for side, sn in ((0, 'outside'), (1, 'inside'), (2, 'no filter')):
    for lo, hi in ((0, .02), (.02, .12), (.12, .3), (.3, 1.01)): show(f'{sn}, allowed share {lo:.0%}-{hi:.0%}', (A[:, 1] == side) & (sel >= lo) & (sel < hi))
show('all', A[:, 0] >= -1)
