"""All systems as one table: each at its own fastest setting that finds 0.95 of the exact ten, on average and on every list.  Ratios are against the first name, with a 95% interval that resamples lists first, then questions.
A setting that was run more than once counts with the mean of its runs, and the range of their mean times is shown.  Systems whose name ends in 'sent' are charged for reading the list from Postgres first (lookup.py).
usage: table.py reviews|arxiv DIR FOLDER[,FOLDER...] FIRST [skip=NAME,NAME] [short=1]          FOLDER holds saved rows (*.npz); short: only the columns of the report"""
import sys, os, glob, json, numpy as np
T, D, RUNS, FIRST = sys.argv[1:5]; O = dict(x.split('=') for x in sys.argv[5:]); SKIP = O.get('skip', '').split(','); H = np.load(D + '/questions.npy').astype('f4'); V = np.load(D + '/vectors.npy', mmap_mode='r'); N = len(V); RUNS = RUNS.split(',')
Q = L = None; R = {}                                                                       # system -> setting -> list of (ms, found, short, processor ms)
for d in RUNS: L = np.load(d + '/lookup.npy') if os.path.exists(d + '/lookup.npy') else L
for path in [p for d in RUNS for p in sorted(glob.glob(d + '/*.npz'))]:
    z = np.load(path); k = str(z['system'])
    if k in SKIP: continue
    Q = z['questions'] if Q is None else Q; assert z['questions'].shape == Q.shape and (z['questions'] == Q).all(), path; ids = z['ids']; f = Q[:, 0].astype(int)
    u, back = np.unique(ids, return_inverse=True); X = np.array(V[np.maximum(u, 0)], 'f4'); X = X.astype('f2').astype('f4') if T == 'reviews' else X; X /= np.linalg.norm(X, axis=1, keepdims=True)
    ok = ((np.einsum('jkld,kd->jkl', X[back.reshape(ids.shape)], H[Q[:, 2].astype(int)]) >= Q[:, 4][None, :, None] - 1e-6) & (ids >= 0)).sum(2) / np.minimum(10, Q[:, 3])[None]
    for j, s in enumerate(json.loads(str(z['settings']))):
        if np.isfinite(z['ms'][j]).all(): R.setdefault(k, {}).setdefault(json.dumps(s), []).append((z['ms'][j] + (L[f, 2] if k.endswith('sent') and L is not None else 0), ok[j], (ids[j] < 0).any(1), z['proc'][j] or np.nan))
lists = np.unique(f); share = Q[:, 3] / N; g = np.random.default_rng(11); draws = [np.concatenate([g.choice(np.flatnonzero(f == l), (f == l).sum()) for l in g.choice(lists, len(lists))]) for _ in range(2000)]; cells = ((0, .01), (.01, .1), (.1, .3), (.3, 1.01))
A = {k: {s: (np.mean([r[0] for r in v], 0), np.mean([r[1] for r in v], 0), max(r[2].sum() for r in v), np.nanmean([r[3] for r in v]) if np.isfinite([r[3] for r in v]).any() else np.nan, [r[0].mean() for r in v]) for s, v in x.items()} for k, x in R.items()}
good = {'on average': lambda a: a[1].mean() >= .95 - 1e-9, 'on every list': lambda a: min(a[1][f == l].mean() for l in lists) >= .95 - 1e-9}
print(f'{T}: {len(Q)} questions, {len(lists)} lists, {sum(len(x) for x in A.values())} settings.  Reading the list for the sent routes: ' + ('not added' if L is None else f'{L[f, 2].mean():.1f} ms a question on average, included'))
for goal, reach in good.items():
    best = {k: min((s for s in x if reach(x[s])), key=lambda s: x[s][0].mean(), default=None) for k, x in A.items()}; y = A[FIRST][best[FIRST]][0] if best[FIRST] else None
    print(f'\n| 0.95 of the exact ten {goal} | Mean ms | Runs | 95th | Processor ms | Found | Short answers | Times the first | ' + ' | '.join(f'{a:.0%} to {min(b, 1):.0%}' for a, b in cells) + ' | Setting |\n|' + '---|' * 13)
    for k in sorted(A, key=lambda k: A[k][best[k]][0].mean() if best[k] else 1e9):
        s = best[k]
        if s is None: s = max(A[k], key=lambda s: A[k][s][1].mean()); a = A[k][s]; print(f'| {k} | not reached |  |  |  | {a[1].mean():.3f} at best | {a[2]} |  |  |  |  |  | {s} |'); continue
        x, fd, sh, p, m = A[k][s]; ratio = '' if y is None or k == FIRST else f'{x.mean() / y.mean():.1f} ({np.percentile([x[i].mean() / y[i].mean() for i in draws], 2.5):.1f} to {np.percentile([x[i].mean() / y[i].mean() for i in draws], 97.5):.1f})'
        print(f'| {k} | {x.mean():.1f} | {len(m)}: {min(m):.1f}' + (f' to {max(m):.1f}' if len(m) > 1 else '') + f' | {np.percentile(x, 95):.1f} | {p:.1f} | {fd.mean():.3f} | {sh} | {ratio} | ' + ' | '.join(f'{x[(share >= a) & (share < b)].mean():.1f}' for a, b in cells) + f' | {s} |')
best = {k: min((s for s in x if good['on average'](x[s])), key=lambda s: x[s][0].mean(), default=None) for k, x in A.items()}; print(f'\n| Times as slow as {FIRST}, same settings as in the first table | Lists under 10% of the rows | Lists of 10% and more |\n|---|---|---|')
if best[FIRST]: print(f'| {FIRST} | ' + ' | '.join(f'1, finds {A[FIRST][best[FIRST]][1][m].mean():.3f}' for m in (share < .1, share >= .1)) + ' |')
for k in sorted((k for k in A if best[k] and k != FIRST and best[FIRST]), key=lambda k: A[k][best[k]][0].mean()):
    x, y = A[k][best[k]][0], A[FIRST][best[FIRST]][0]; out = []
    for m in (share < .1, share >= .1): b = [x[i][m[i]].mean() / y[i][m[i]].mean() for i in draws if m[i].any()]; out.append(f'{x[m].mean() / y[m].mean():.1f} ({np.percentile(b, 2.5):.1f} to {np.percentile(b, 97.5):.1f}), finds {A[k][best[k]][1][m].mean():.3f}')
    print(f'| {k} | ' + ' | '.join(out) + ' |')
many = [(max(a[4]) / min(a[4]) - 1, k, s, [round(float(m), 1) for m in a[4]]) for k, x in A.items() for s, a in x.items() if len(a[4]) > 1]; print(f'\nRepeats: {len(many)} settings were run more than once; their mean times differ by {np.median([m[0] for m in many]):.0%} in the middle and {max(many)[0]:.0%} at most ({max(many)[1]} {max(many)[2]}: {max(many)[3]} ms).')
