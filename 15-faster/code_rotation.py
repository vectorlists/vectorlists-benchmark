"""Does the error bound of the one-bit codes hold without a random rotation?   python -I code_rotation.py <folder with vectors.npy, questions.npy> <cosine|ip> ...
The search ranks candidates exactly until none left can still get in, judging by a bound of `margin` standard deviations of the estimate. RaBitQ derives that deviation for randomly rotated vectors.
From 384 dimensions on the extension takes the signs without rotating. Printed: the error in units of the bound's deviation, its spread (should be 1.0) and how often it is beyond 2 and 3
(for a normal distribution 0.0228 and 0.0013 on one side), as the codes are now and with a rotation; and the plain size of the error."""
import sys, numpy as np
g = np.random.default_rng(1)
def rotated(X, D, signs):                                      # three rounds of random signs and a Walsh-Hadamard transform, zeros up to D
    Y = np.zeros((len(X), D), 'f4'); Y[:, :X.shape[1]] = X
    for s in signs:
        Y *= s; h = 1
        while h < D: Z = Y.reshape(len(Y), -1, 2, h); a, b = Z[:, :, 0].copy(), Z[:, :, 1].copy(); Z[:, :, 0] = a + b; Z[:, :, 1] = a - b; h *= 2
        Y /= np.sqrt(D)
    return Y
def report(name, Z, Q):                                        # Z rows minus mean, Q questions minus mean
    d = Z.shape[1]; true = Q @ Z.T; o = np.where(Z > 0, 1, -1).astype('f4'); l1 = np.abs(Z).sum(1); n2 = (Z * Z).sum(1); est = (Q @ o.T) * (n2 / l1); sd = np.linalg.norm(Q, axis=1)[:, None] * np.sqrt(np.maximum(n2 * n2 / l1 ** 2 * d - n2, 0) / (d - 1))
    e = ((true - est) / sd); near = np.argsort(-true, 1)[:, :20]; en = np.take_along_axis(e, near, 1).ravel(); e = e.ravel()
    print(f'  {name:26s} {d:5d} bits  size of the error {np.std(true - est):.4f}   all rows: spread {e.std():.2f}, beyond 2: {(e > 2).mean():.4f}, beyond 3: {(e > 3).mean():.4f}   20 nearest: mean {en.mean():+.2f}, spread {en.std():.2f}, beyond 2: {(en > 2).mean():.4f}, beyond 3: {(en > 3).mean():.4f}')
for p in sys.argv[1:]:
    folder, metric = p.rsplit(':', 1); V = np.load(folder + '/vectors.npy', mmap_mode='r'); H = np.load(folder + '/questions.npy', mmap_mode='r'); X = np.array(V[np.sort(g.choice(len(V), 20000, replace=False))], 'f4'); q = np.array(H[np.sort(g.choice(len(H), 200, replace=False))], 'f4')
    if metric == 'cosine': X /= np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-12); q /= np.linalg.norm(q, axis=1, keepdims=True)
    mean = X.mean(0); Z, Q = X - mean, q - mean; d = X.shape[1]; print(folder.split('/')[-1], X.shape, metric); report('signs as they are', Z, Q); D = 1 << int(np.ceil(np.log2(d))); s = [g.choice([-1, 1], D).astype('f4') for _ in range(3)]; report('rotated, filled up', rotated(Z, D, s), rotated(Q, D, s))
