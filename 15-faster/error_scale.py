"""How large is the 1-bit estimate's error, measured in the scale each member's stored numbers give?

No test question is used: the questions here are 300 rows of the table itself (each excluded from its own answer), and
the members a random 200,000 rows.  The estimate is computed exactly as the extension computes it (question rounded to
16 levels).  For each member, scale = 2 |z| |x| sqrt(1 - t^2) / t / sqrt(d - 1), with t = |z|_1 / (|z| sqrt d), which is
the 1-bit estimate's error scale from the RaBitQ paper (Gao & Long, SIGMOD 2024); that paper rotates the data at random
first and we do not, so the scale's quantiles are measured here rather than assumed.
e = (estimate - exact) / scale.  Reported: quantiles of e over all members and over each question's exact ten, and for a
stopping rule (rank candidates by estimate - E * scale, stop once that exceeds the tenth exact), the share of the exact
ten kept and the rows fetched, from a pool of the R members of smallest estimate.

    python error_scale.py <data folder> <centre.npy> <out.txt>
"""
import sys, numpy as np
D, centre_path = sys.argv[1:3]
V = np.load(D + '/vectors.npy', mmap_mode='r'); N, d = V.shape
c = np.load(centre_path).astype('f8')
g = np.random.default_rng(11)
mem = np.sort(g.choice(N, 200000, replace=False)); qs = g.choice(np.setdiff1d(np.arange(N), mem), 300, replace=False)
Z = np.asarray(V[mem], 'f8'); Z /= np.linalg.norm(Z, axis=1, keepdims=True); Z -= c
bits = Z > 0; A = (Z * Z).sum(1); n1 = np.abs(Z).sum(1); B = A / n1; P = bits.sum(1)
t = np.sqrt(A) / (B * np.sqrt(d))
E_LIST = (1.0, 1.5, 2.0, 2.5, 3.0, 4.0); R_LIST = (50, 100, 200)
errs, errs10 = [], []; keep = {(e, r): [] for e in E_LIST for r in R_LIST}; fetched = {(e, r): [] for e in E_LIST for r in R_LIST}
for qi in qs:
    q = np.asarray(V[qi], 'f8'); q /= np.linalg.norm(q); x = q - c
    lo, hi = x.min(), x.max(); step = (hi - lo) / 15; u = np.clip(np.floor((x - lo) / step + 0.5), 0, 15)
    s = (lo + step * u).sum(); dot = bits.astype('f8') @ u
    est = A + B * (2 * s - 4 * lo * P - 4 * step * dot)
    exact = ((Z - x) ** 2).sum(1) - (x * x).sum()
    scale = 2 * np.sqrt(A) * np.linalg.norm(x) * np.sqrt(np.maximum(1 - t * t, 0)) / t / np.sqrt(d - 1)
    e = (est - exact) / scale
    errs.append(e[g.choice(len(e), 2000, replace=False)])
    top10 = np.argsort(exact)[:10]; errs10.append(e[top10]); kth = exact[top10[-1]]
    for r in R_LIST:
        pool = np.argsort(est)[:r]
        for E in E_LIST:
            lb = est[pool] - E * scale[pool]; order = pool[np.argsort(lb)]; lbs = np.sort(lb)
            best = []; n = 0
            for j, m in enumerate(order):
                if len(best) >= 10 and lbs[j] > best[9]: break
                n += 1; best = sorted(best + [exact[m]])[:10]
            keep[(E, r)].append(np.sum(np.array(best) <= kth + 1e-9) / 10); fetched[(E, r)].append(n)
    for r in R_LIST: keep[(None, r)] = keep.get((None, r), []) + [np.isin(top10, np.argsort(est)[:r]).mean()]
errs = np.concatenate(errs); errs10 = np.concatenate(errs10)
qq = (0.001, 0.01, 0.05, 0.5, 0.95, 0.99, 0.999)
print(f'{len(qs)} questions (rows of the table, not test questions), {len(mem)} members, {d} dimensions')
print('quantiles of e         ' + ' '.join(f'{q:>7}' for q in qq) + '   mean    sd')
print('random members         ' + ' '.join(f'{np.quantile(errs, q):7.2f}' for q in qq) + f'  {errs.mean():5.2f} {errs.std():5.2f}')
print('each question\'s top 10 ' + ' '.join(f'{np.quantile(errs10, q):7.2f}' for q in qq) + f'  {errs10.mean():5.2f} {errs10.std():5.2f}')
print('\nshare of the exact ten found, and rows fetched (mean / 95th percentile), by pool size R and E')
for r in R_LIST:
    print(f'  pool {r:4d}: fetch all {r:4d} rows -> found {np.mean(keep[(None, r)]):.3f}')
    for E in E_LIST:
        f = np.array(fetched[(E, r)]); print(f'     E {E:3.1f}: found {np.mean(keep[(E, r)]):.3f}, fetched {f.mean():6.1f} / {np.quantile(f, .95):5.0f}')
