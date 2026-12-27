"""Where does the ordinary graph overtake packed runs?  From the first pass: for every list, the cheapest setting of each that finds 0.95 of the exact ten on that list.
graph: stock pgvector walking the graph on every list above 5,000 rows (four depths; on the reviews also 500 to 800, run afterwards to make the steps finer).  runs: packed runs per list (six settings).  parents: codes kept once per parent (two settings).
usage: crossing.py reviews|arxiv DIR"""
import sys, json, numpy as np
T, D = sys.argv[1:3]; V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); M = np.load(D + '/masks.npy', mmap_mode='r'); n = len(V); out = {}
def marks(name, keep=lambda s: True, where='grid'):
    z = np.load(f'results/{where}-{T}/{name}.npz'); st = json.loads(str(z['settings'])); j = [i for i, s in enumerate(st) if keep(s)]; Q, ids, ms = z['questions'], z['ids'][j], z['ms'][j].astype('f8'); u = np.unique(ids[ids >= 0]); X = np.array(V[u], 'f4'); X = X.astype('f2').astype('f4') if T == 'reviews' else X; X /= np.linalg.norm(X, axis=1, keepdims=True)
    f = Q[:, 0].astype(int); q = H[Q[:, 2].astype(int)]; at = np.searchsorted(u, np.maximum(ids, 0)); s = np.stack([np.einsum('qkd,qd->qk', X[a], q) for a in at]); ok = (ids >= 0) & (s >= Q[None, :, 4, None] - 1e-6) & np.stack([np.take_along_axis(np.asarray(M[f]), np.maximum(i, 0), 1) for i in ids]); return Q, f, np.minimum(ok.sum(2), 10) / 10, ms, [st[i] for i in j]
def best(r, g): Q, f, e, ms, st = r; k = f == g; a = e[:, k].mean(1); t = ms[:, k].mean(1); w = np.flatnonzero(a >= .95 - 1e-9); return (t[w].min(), a[w[np.argmin(t[w])]]) if len(w) else (np.inf, a.max())
R = {'graph': marks('stock', lambda s: s[1] == 5000), 'runs': marks('runs'), 'parents': marks('parent-runs')}; Q, f = R['runs'][:2]
if T == 'reviews': a, b = R['graph'], marks('stock', where='finer'); R['graph'] = (a[0], a[1], np.concatenate([a[2], b[2]]), np.concatenate([a[3], b[3]]), a[4] + b[4])
print(f'{T}: list size in % of the rows | cheapest ms at 0.95 on that list: graph, packed runs per list, codes per parent (- = not reached; its best share follows)')
for g in sorted(np.unique(f), key=lambda g: Q[f == g][0, 3]):
    w = Q[f == g][0, 3] / n
    if Q[f == g][0, 3] <= 5000: continue
    c = {k: best(v, g) for k, v in R.items()}; sh = lambda x: f'{x[0]:7.1f}      ' if np.isfinite(x[0]) else f'      - {x[1]:.2f}'; print(f'{100 * w:6.1f}%  ' + ' '.join(sh(c[k]) for k in ('graph', 'runs', 'parents')) + '   ' + min(c, key=lambda k: c[k][0]))
