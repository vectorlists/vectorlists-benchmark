"""Other limits for the bit, and several levels of rounding: how many rows must be ranked exactly to keep 95% and 99% of the true ten?
    python code_limits.py <data folder> [rows]        accuracy only, no times; the rows are one single list
Every row x is taken around the table's mean and rotated at random first (as in the extension), unless said otherwise. A code gives back a vector c; the inner product with the question is estimated as
<c, q> |z|^2 / <c, z>, RaBitQ's way. Limits other than 0 give back the mean of the numbers above and the mean of those below, row by row, which is the best two values can do."""
import sys, os, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '14-publishing', 'package')); from common import Data, unit
D = Data(sys.argv[1]); n = min(D.N, int(sys.argv[2]) if len(sys.argv) > 2 else 60000); r = np.random.default_rng(1); K = 10
at = np.sort(r.choice(D.N // 1000, n // 1000, replace=False)); X = np.concatenate([np.asarray(D.V[a * 1000:a * 1000 + 1000], 'f4') for a in at]); X = unit(X) if D.metric == 'cosine' else X
Q = D.H[r.choice(len(D.H), min(200, len(D.H)), replace=False)]; n, d = X.shape; S = Q @ X.T; top = np.argpartition(-S, K, 1)[:, :K]; mean = X.mean(0); R = np.linalg.qr(r.standard_normal((d, d)).astype('f4'))[0].astype('f4')
print(f'\n{D.name}: {n} rows, {len(Q)} questions, {d} dimensions, {D.metric}'); print(f'{"":58s}{"bits a row":>10s}{"rows to rank for 0.95":>23s}{"0.99":>8s}')
def show(name, bits, est):
    rank = np.concatenate([np.searchsorted(np.sort(-e), -e[t], side='right') for e, t in zip(est, top)]); print(f'{name:58s}{bits:10.0f}{np.quantile(rank, .95):23.0f}{np.quantile(rank, .99):8.0f}', flush=True)
def code(z, c, q, add=0): f = (z * z).sum(1) / np.maximum((c * z).sum(1), 1e-9); return (q @ c.T) * f + add
def two(z, limit): up = z > limit; k = up.sum(1, keepdims=True); hi = (z * up).sum(1, keepdims=True) / np.maximum(k, 1); lo = (z * ~up).sum(1, keepdims=True) / np.maximum(d - k, 1); return np.where(up, hi, lo).astype('f4')
sign = lambda z: np.where(z > 0, 1, -1).astype('f4')
Z = (X - mean) @ R; q = Q @ R; x0 = X @ R; raw = X - mean; med = np.median(Z[:5000], 0).astype('f4'); rms = np.sqrt((Z ** 2).mean(1, keepdims=True)); full = 32 * d
print('limit for the bit'); show("the table's average (as built)", d, code(Z, sign(Z), q)); show('zero, without taking the average off', d, code(x0, sign(x0), q)); show("the table's median", d, code(Z, two(Z, med), q)); show("the row's own average", d, code(Z, two(Z, Z.mean(1, keepdims=True)), q))
show("the row's RMS", d, code(Z, two(Z, rms), q)); show("half the row's RMS", d, code(Z, two(Z, rms / 2), q)); show("each dimension's RMS over the table", d, code(Z, two(Z, np.sqrt((Z ** 2).mean(0))), q)); show("the table's average, not rotated", d, code(raw, sign(raw), Q))
C = X[r.choice(n, 256, replace=False)].copy()
for _ in range(4): g = np.argmax(X @ C.T - (C * C).sum(1) / 2, 1); C = np.stack([X[g == j].mean(0) if (g == j).any() else C[j] for j in range(256)])
g = np.argmax(X @ C.T - (C * C).sum(1) / 2, 1); G = (X - C[g]) @ R; show("the average of the row's group, 256 groups", d + 8, code(G, sign(G), q, (Q @ C.T)[:, g]))
print('levels of rounding')
def grid(z, b, step): s = np.sqrt((z ** 2).mean(1, keepdims=True)) * step; h = 2 ** (b - 1); return (np.clip(np.floor(z / s), -h, h - 1) + .5).astype('f4')
for b, step in ((2, .9957), (4, .3352), (8, .0308)): show(f'{b} bits a number, the RMS sets the step', b * d, code(Z, grid(Z, b, step), q))
B = sign(Z); m = d // 8 * 8; W = np.zeros_like(B)
for a in range(0, m, 8):                                        # the code itself coded again: 8 bits become one of 16 patterns, 4 bits
    p = B[:, a:a + 8]; c = p[r.choice(n, 16, replace=False)] + r.normal(0, .01, (16, 8)).astype('f4')
    for _ in range(8): j = np.argmax(p[:8000] @ c.T - (c * c).sum(1) / 2, 1); c = np.stack([p[:8000][j == i].mean(0) if (j == i).any() else c[i] for i in range(16)])
    W[:, a:a + 8] = c[np.argmax(p @ c.T - (c * c).sum(1) / 2, 1)]
show('the 1-bit code coded again, half the size', d / 2, code(Z, W, q)); h = d // 2; show('1 bit for every second rotated number, the same size', h, (q[:, :h] @ sign(Z[:, :h]).T) * (Z[:, :h] ** 2).sum(1) / np.abs(Z[:, :h]).sum(1))
L = np.linalg.qr(r.standard_normal((2 * d, 2 * d)).astype('f4'))[0][:, :d].astype('f4') if d <= 800 else None
if L is not None: z2 = Z @ L.T; show('2 bits a number by a longer rotation, as for short vectors', 2 * d, code(z2, sign(z2), q @ L.T))
