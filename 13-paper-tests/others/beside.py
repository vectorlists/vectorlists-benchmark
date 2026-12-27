"""Two or more systems on the same questions, each at its own fastest setting that finds 0.95 of the exact ten (on average, and on every list): mean times, the ratio to the first one with a 95% interval, and times by size of the list.
The interval resamples lists first, then questions inside a list.          usage: beside.py reviews|arxiv DIR RUNS NAME[,NAME...]"""
import sys, glob, json, numpy as np
T, D, RUNS, NAMES = sys.argv[1:5]; NAMES = NAMES.split(','); H = np.load(D + '/questions.npy').astype('f4'); M = np.load(D + '/masks.npy', mmap_mode='r'); A = M.sum(1); N = M.shape[1]; V = np.load(D + '/vectors.npy', mmap_mode='r')
Z = {str(z['system']): z for z in (np.load(f) for f in glob.glob(RUNS + '/*.npz'))}; Q = Z[NAMES[0]]['questions']; assert all((Z[n]['questions'] == Q).all() for n in NAMES); f = Q[:, 0].astype(int); lists = np.unique(f); need = 1e-6; g = np.random.default_rng(11)
def exact10(z):
    ids = z['ids']; u, inv = np.unique(ids, return_inverse=True); X = np.array(V[np.maximum(u, 0)], 'f4'); X = X.astype('f2').astype('f4') if T == 'reviews' else X; X /= np.linalg.norm(X, axis=1, keepdims=True); q = H[Q[:, 2].astype(int)]
    s = np.einsum('jkld,kd->jkl', X[inv.reshape(ids.shape)], q); return ((s >= Q[:, 4][None, :, None] - need) & (ids >= 0)).sum(2) / np.minimum(10, Q[:, 3])[None]
B = {n: exact10(Z[n]) for n in NAMES}; best = {}
for n in NAMES:
    ms = Z[n]['ms']; r = B[n]; per = np.array([[r[j][f == l].mean() for l in lists] for j in range(len(r))])
    for goal, ok in (('average', r.mean(1) >= .95 - 1e-9), ('every list', per.min(1) >= .95 - 1e-9)): best[n, goal] = min(np.flatnonzero(ok), key=lambda j: ms[j].mean()) if ok.any() else None
for goal in ('average', 'every list'):
    print(f'\n{T}, 0.95 of the exact ten, {goal}')
    for n in NAMES:
        j = best[n, goal]
        if j is None: print(f'  {n:24s} not reached'); continue
        x = Z[n]['ms'][j]; line = f'  {n:24s} {str(json.loads(str(Z[n]["settings"]))[j]):22s} {x.mean():6.1f} ms, 95th {np.percentile(x, 95):6.1f}, found {B[n][j].mean():.3f}'
        k = best[NAMES[0], goal]
        if n != NAMES[0] and k is not None:
            y = Z[NAMES[0]]['ms'][k]; R = []
            for _ in range(2000): i = np.concatenate([g.choice(np.flatnonzero(f == l), (f == l).sum()) for l in g.choice(lists, len(lists))]); R.append(y[i].mean() / x[i].mean())
            line += f'; {NAMES[0]} takes {y.mean() / x.mean():.1f} times as long ({np.percentile(R, 2.5):.1f} to {np.percentile(R, 97.5):.1f})'
        print(line)
    share = A[f] / N; print('  by share of rows allowed, mean ms:   ' + '   '.join(f'{a:.0%}-{b:.0%} ({int(((share >= a) & (share < b)).any() and len(np.unique(f[(share >= a) & (share < b)])))} lists)' for a, b in ((0, .01), (.01, .1), (.1, .3), (.3, 1.01))))
    for n in NAMES:
        if best[n, goal] is not None: x = Z[n]['ms'][best[n, goal]]; print(f'  {n:24s} ' + '   '.join(f'{x[(share >= a) & (share < b)].mean():14.1f}' for a, b in ((0, .01), (.01, .1), (.1, .3), (.3, 1.01))))
