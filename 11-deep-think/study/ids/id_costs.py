"""Two costs.  (1) Encoding one new row into its 12 code bytes (beam 8), one row at a time.  (2) Ranking a list of ids on the application side
(numpy, one core), as an application would after an authorization service returns every id a user may read.
usage: id_costs.py SIMDIR CODES.npz UUIDS.npy OUT.npy"""
import sys, time, numpy as np
SIM, CO, UU, OUT = sys.argv[1:5]; z = np.load(CO); CB = z['books'].astype(np.float32); U = np.load(UU); L = CB.shape[0]
V = np.load(SIM + '/V.npy', mmap_mode='r'); H = np.load(SIM + '/H.npy'); M = np.load(SIM + '/M.npy', mmap_mode='r'); Q = np.load(SIM + '/Q.npy')
flat = CB.reshape(-1, CB.shape[2]); G = (flat @ flat.T).reshape(L, 256, L, 256); cn = (CB * CB).sum(2); POS = [0, 1, 2, 3, 4, 5, 7, 9, 10, 11, 12, 13]
def encode1(x, bw=8):
    xc = (flat @ x).reshape(L, 256); codes = np.zeros((1, 0), np.int64); cost = np.zeros(1, np.float32)
    for l in range(L):
        s = cn[l][None, :] - 2 * xc[l][None, :] + sum(2 * G[p, codes[:, p], l] for p in range(l))
        tot = (cost[:, None] + s).ravel(); k = min(bw, len(tot)); i = np.argpartition(tot, k - 1)[:k]; i = i[np.argsort(tot[i])]
        codes = np.concatenate([codes[i // 256], (i % 256)[:, None]], 1); cost = tot[i]
    return codes[0]
rows = np.array(V[np.random.default_rng(3).choice(len(V), 300, replace=False)], dtype=np.float32); want = None
t = time.perf_counter(); out = [encode1(x) for x in rows]; enc_ms = (time.perf_counter() - t) * 1e3 / len(rows)
print(f'encoding one row: {enc_ms:.2f} ms (numpy, one row at a time)')
res = []
for f, side, qid in Q:
    S = np.flatnonzero(M[f]); ids = U[S][:, POS]; q = H[qid].astype(np.float32)
    t = time.perf_counter(); T = CB @ q; e = T[0][ids[:, 0]].copy()
    for l in range(1, L): e += T[l][ids[:, l]]
    k = min(300, len(e)); top = np.argpartition(-e, k - 1)[:k]; ms = (time.perf_counter() - t) * 1e3
    res.append([f, side, qid, len(S), ms])
R = np.array(res); np.save(OUT, R)
for lo, hi in ((0, 2e4), (2e4, 1.2e5), (1.2e5, 3e5), (3e5, 1.1e6)):
    k = (R[:, 3] >= lo) & (R[:, 3] < hi); print(f'ranking {int(np.median(R[k, 3])):7d} ids (median of {k.sum()} questions): {R[k, 4].mean():6.2f} ms mean, {1e6 * (R[k, 4] / R[k, 3]).mean():5.1f} ns per id')
