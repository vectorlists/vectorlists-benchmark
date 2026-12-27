"""How many candidates must a search rank exactly, for codes of different lengths?   python -I code_length.py <raw folder> <lists of N rows> <questions>
The code is one bit per dimension of R z, z = row - mean row. R: nothing (as built), one random rotation, or several rotations stacked (a longer code of the same vector).
Lists are random samples of the table. Prints the pool needed for 0.95 / 0.99 / 0.995 of the exact ten, the bound's cost, and the share of the error that is left."""
import sys, json, numpy as np
F, N, NQ = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); info = json.load(open(F + '/info.json')); V = np.load(F + '/vectors.npy', mmap_mode='r'); Q = np.load(F + '/questions.npy')[1::2][:NQ].astype('f4'); g = np.random.default_rng(5)
pick = np.sort(g.permutation(len(V))[:N]); X = np.array(V[pick], 'f4'); d = X.shape[1]
if info['metric'] == 'cosine': X /= np.linalg.norm(X, axis=1, keepdims=True); Q = Q / np.linalg.norm(Q, axis=1, keepdims=True)
m = np.array(V[np.sort(g.permutation(len(V))[:50000])], 'f4'); m = (m / np.linalg.norm(m, axis=1, keepdims=True) if info['metric'] == 'cosine' else m).mean(0); Z = X - m
exact = Q @ X.T; top = np.argsort(-exact, axis=1)[:, :10]; kth = np.take_along_axis(exact, top[:, 9:10], 1); rot = lambda: np.linalg.qr(g.standard_normal((d, d)))[0].astype('f4')
qz = Q if info['metric'] == 'ip' else Q - m; n2 = (Z * Z).sum(1); true = qz @ Z.T
print(f"{info['set']}: {N} rows, {NQ} questions, {d} dimensions, {info['metric']}")
for name, k in (('as built', 0), ('rotated', 1), ('2 rotations', 2), ('3 rotations', 3), ('4 rotations', 4)):
    R = np.eye(d, dtype='f4') if k == 0 else np.concatenate([rot() for _ in range(k)], 1) / np.sqrt(k); Y = Z @ R; D = Y.shape[1]; P = qz @ R; est = (P @ np.sign(Y).T) * (n2 / np.abs(Y).sum(1)); err = est - true
    sd = np.sqrt(np.maximum((n2 / np.abs(Y).sum(1)) ** 2 * D - n2, 0) / (D - 1)) * np.linalg.norm(P, axis=1)[:, None]; score = est if info['metric'] == 'ip' else est - n2 / 2; rk = np.empty(score.shape, 'i4'); np.put_along_axis(rk, np.argsort(-score, axis=1), np.arange(N, dtype='i4')[None], 1)
    r = np.sort(np.take_along_axis(rk, top, 1).ravel()) + 1; need = [int(r[int(np.ceil(p * len(r))) - 1]) for p in (.95, .99, .995)]; t10 = np.take_along_axis(true if info['metric'] == 'ip' else true - n2 / 2, top, 1).min(1)[:, None]
    read = [int(np.median((score + mg * sd >= t10).sum(1))) for mg in (2, 2.5, 3)]; ins = [float((np.take_along_axis(score + mg * sd, top, 1) >= t10).mean()) for mg in (2, 2.5, 3)]
    print(f'  {name:12s} {D:4d} bits: pool for 0.95/0.99/0.995 {need[0]:6d} {need[1]:6d} {need[2]:6d}   read by the bound at margin 2/2.5/3: {read[0]:6d} {read[1]:6d} {read[2]:6d} (keeps {ins[0]:.4f} {ins[1]:.4f} {ins[2]:.4f})   error / its predicted size {float(np.std(err / sd)):.2f}', flush=True)
