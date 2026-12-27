"""Residual codes of any length, one byte a level (256 centroids per level): the encoder of 11-deep-think/study/ids/id_codes.py with the number of levels free.
The first n bytes of a code are used as the n-byte code, so one run gives every length.  That is slightly worse than training each length on its own.
usage: encode.py VECTORS.npy OUT.npz [levels=32] [beam=2]          vectors are scaled to length 1 first"""
import sys, time, numpy as np, torch
torch.manual_seed(1); V = np.load(sys.argv[1], mmap_mode='r'); OUT = sys.argv[2]; L = int(sys.argv[3]) if len(sys.argv) > 3 else 32; BW = int(sys.argv[4]) if len(sys.argv) > 4 else 2; n, d = V.shape
def unit(a): x = np.asarray(a, 'f4'); return torch.from_numpy(x / np.linalg.norm(x, axis=1, keepdims=True))
X = unit(V[np.sort(np.random.default_rng(1).choice(n, 100000, replace=False))])
def assign(X, C): cn = (C * C).sum(1); return torch.cat([(cn - 2 * x @ C.T).argmin(1) for x in X.split(20000)])
def kmeans(X, k=256, it=12):
    C = X[torch.randperm(len(X))[:k]].clone()
    for _ in range(it):
        a = assign(X, C); S = torch.zeros(k, d).index_add_(0, a, X); m = torch.bincount(a, minlength=k).float(); e = m == 0; C = S / m.clamp(min=1)[:, None]
        if e.any(): C[e] = X[torch.randperm(len(X))[:int(e.sum())]]
    return C
t0 = time.time(); R = X.clone(); CB = []
for l in range(L):
    C = kmeans(R); R = R - C[assign(R, C)]; CB.append(C)
    if l in (11, 23, 31): print(f'level {l + 1}: squared error left on the sample {float((R * R).sum(1).mean()):.3f}  {time.time() - t0:.0f}s', flush=True)
CB = torch.stack(CB); cn = (CB * CB).sum(2)
def encode(X):                                                                       # beam search over levels; R holds what is left of each vector for every kept path
    m = len(X); R = X[:, None]; cost = torch.ones(m, 1); codes = torch.zeros(m, 1, 0, dtype=torch.long)
    for l in range(L):
        B = R.shape[1]; s = cost[:, :, None] + cn[l] - 2 * (R.reshape(-1, d) @ CB[l].T).reshape(m, B, 256); v, i = s.reshape(m, -1).topk(min(BW, B * 256), 1, largest=False); b, c = i // 256, i % 256
        codes = torch.cat([torch.gather(codes, 1, b[:, :, None].expand(-1, -1, l)), c[:, :, None]], 2); R = torch.gather(R, 1, b[:, :, None].expand(-1, -1, d)) - CB[l][c]; cost = v
    return codes[:, 0].to(torch.uint8), cost[:, 0]
out = np.empty((n, L), np.uint8); err = 0.
for a in range(0, n, 4000): c, e = encode(unit(V[a:a + 4000])); out[a:a + 4000] = c.numpy(); err += float(e.sum())
print(f'encoded {n} rows, squared error left {err / n:.3f}  {time.time() - t0:.0f}s', flush=True); np.savez(OUT, codes=out, books=CB.numpy())
