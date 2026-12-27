"""Can a row id carry enough of the vector to rank any allowed set?
Trains a residual quantiser (L levels of 256 centroids, 8 bits a level) on a sample of rows, encodes every row
with a beam search, and saves codes and codebooks.  usage: id_codes.py SIMDIR OUT.npz [levels=12] [beam=8]"""
import sys, time, numpy as np, torch
torch.set_num_threads(4); torch.manual_seed(1)
SIM, OUT = sys.argv[1], sys.argv[2]; L = int(sys.argv[3]) if len(sys.argv) > 3 else 12; BW = int(sys.argv[4]) if len(sys.argv) > 4 else 8
V = np.load(SIM + '/V.npy', mmap_mode='r'); n, d = V.shape
rng = np.random.default_rng(1); T = torch.from_numpy(np.array(V[np.sort(rng.choice(n, 120000, replace=False))], dtype=np.float32))
def assign(X, C):
    cn = (C * C).sum(1); return torch.cat([(cn - 2 * x @ C.T).argmin(1) for x in X.split(20000)])
def kmeans(X, k, it=18):
    C = X[torch.randperm(len(X))[:k]].clone()
    for _ in range(it):
        a = assign(X, C); S = torch.zeros(k, d).index_add_(0, a, X); m = torch.bincount(a, minlength=k).float()
        e = m == 0; C = S / m.clamp(min=1)[:, None]
        if e.any(): C[e] = X[torch.randperm(len(X))[:int(e.sum())]]
    return C
t0 = time.time(); R = T.clone(); CB = []
for l in range(L):
    C = kmeans(R, 256); R = R - C[assign(R, C)]; CB.append(C); print(f'level {l+1}: squared error left {float((R*R).sum(1).mean()):.3f}  {time.time()-t0:.0f}s', flush=True)
CB = torch.stack(CB); flat = CB.reshape(-1, d); G = (flat @ flat.T).reshape(L, 256, L, 256); cn = (CB * CB).sum(2)
def encode(X):
    m = len(X); XC = (X @ flat.T).reshape(m, L, 256); codes = torch.zeros(m, 1, 0, dtype=torch.long); cost = torch.zeros(m, 1)
    for l in range(L):
        B = codes.shape[1]; s = (cn[l] - 2 * XC[:, l])[:, None, :].expand(m, B, 256).clone()
        for p in range(l): s += 2 * G[p, :, l][codes[:, :, p]]
        tot = (cost[:, :, None] + s).reshape(m, -1); k = min(BW, tot.shape[1]); v, i = tot.topk(k, 1, largest=False)
        b, c = i // 256, i % 256; codes = torch.cat([torch.gather(codes, 1, b[:, :, None].expand(-1, -1, l)), c[:, :, None]], 2); cost = v
    return codes[:, 0].to(torch.uint8), 1 + cost[:, 0]
out = np.empty((n, L), np.uint8); err = 0.; t1 = time.time()
for a in range(0, n, 10000):
    c, e = encode(torch.from_numpy(np.array(V[a:a+10000], dtype=np.float32))); out[a:a+10000] = c.numpy(); err += float(e.sum())
print(f'encoded {n} rows in {time.time()-t1:.0f}s, squared error left {err/n:.3f}, distinct codes {len(np.unique(out.view(f"V{L}").ravel()))}', flush=True)
np.savez(OUT, codes=out, books=CB.numpy())
