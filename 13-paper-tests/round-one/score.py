"""Marks what run.py saved.  Distances are computed here from the vector file, never taken from a server.
exact: share of the true ten found, ties counted as right;  within 2%: share of rows at most 2% farther than the true tenth;  short: fewer than ten rows;  leaks: rows the filter does not allow.
usage: score.py reviews|arxiv DIR RUNS[,RUNS...] [choose=SETTINGS.json] [sizes=1]      several RUNS folders are repeats of the same settings: times and marks are averaged"""
import sys, os, glob, json, numpy as np
T, D, RUNS = sys.argv[1:4]; O = dict(x.split('=') for x in sys.argv[4:]); V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); M = np.load(D + '/masks.npy', mmap_mode='r'); L = []
for d in RUNS.split(','): L += [dict(np.load(f)) for f in sorted(glob.glob(d + '/*.npz'))]
Q = L[0]['questions']; assert all((x['questions'] == Q).all() for x in L); f = Q[:, 0].astype(int); G = np.unique(f); n = len(V)
key = np.unique(np.concatenate([(np.arange(len(Q))[None, :, None] * n + x['ids'])[x['ids'] >= 0] for x in L])); q, r = key // n, key % n; s = np.empty(len(key), 'f4'); o = np.argsort(r)
for i in range(0, len(o), 20000):
    j = o[i:i + 20000]; x = np.array(V[r[j]], 'f4'); x = x.astype('f2').astype('f4') if T == 'reviews' else x; s[j] = ((x / np.linalg.norm(x, axis=1, keepdims=True)) * H[Q[q[j], 2].astype(int)]).sum(1)
allowed = M[f[q], r]; t10 = Q[q, 4]; good = np.stack([allowed & (s >= t10 - 1e-6), allowed & (s >= 1 - 1.0404 * (1 - t10)), allowed, ~allowed])
A = {}
for x in L:
    i = x['ids']; at = np.searchsorted(key, np.arange(len(Q))[None, :, None] * n + np.maximum(i, 0)); at = np.minimum(at, len(key) - 1); m = [np.where(i >= 0, g[at], False).sum(2) for g in good]; m = np.stack([np.minimum(m[0], 10) / 10, np.minimum(m[1], 10) / 10, m[2], m[3]], -1).astype('f8')
    for j, st in enumerate(json.loads(str(x['settings']))): A.setdefault((str(x['system']), json.dumps(st)), []).append((x['ms'][j].astype('f8'), m[j], float(x['proc'][j]), int(x['bytes'])))
rows = {}; print(f'{"":26s} {"setting":28s} {"mean":>6s} {"95th":>6s} {"cpu":>6s} {"exact":>6s} {"lists at .95":>12s} {"lowest":>6s} {"in 2%":>7s} {"<.8":>4s} {"short":>5s} {"leaks":>5s} {"MB":>6s}')
for (k, st), v in sorted(A.items()):
    ms = np.mean([a[0] for a in v], 0); m = np.mean([a[1] for a in v], 0); ok = ~np.isnan(ms); e = [m[ok & (f == g), 0].mean() for g in np.unique(f[ok])]
    rows.setdefault(k, []).append((json.loads(st), ms[ok].mean(), m[ok, 0].mean(), min(e)))
    print(f'{k:26s} {st:28s} {ms[ok].mean():6.1f} {np.percentile(ms[ok], 95):6.1f} {np.mean([a[2] for a in v]):6.1f} {m[ok, 0].mean():6.3f} {sum(y >= .95 - 1e-9 for y in e):4d} of {len(e):2d}  {min(e):6.3f} {m[ok, 1].mean():7.4f} {int((m[ok, 1] < .8 - 1e-9).sum()):4d} {int((m[ok, 2] + m[ok, 3] < 10).sum()):5d} {int(m[ok, 3].sum()):5d} {v[0][3] / 2**20:6.0f}')
if 'sizes' in O:                                                                    # the same by the share of rows the list allows
    w = Q[:, 3] / n; bands = [(0, .01), (.01, .03), (.03, .1), (.1, .3), (.3, 1.01)]; print('\nmean ms and share of the exact ten, by the share of rows the list allows'); print(f'{"":26s} {"setting":28s} ' + ' '.join(f'{f"{a:.0%} to {min(b, 1):.0%} ({len(np.unique(f[(w >= a) & (w < b)]))})":>16s}' for a, b in bands))
    for (k, st), v in sorted(A.items()):
        ms = np.mean([a[0] for a in v], 0); m = np.mean([a[1] for a in v], 0)[:, 0]; ok = ~np.isnan(ms); print(f'{k:26s} {st:28s} ' + ' '.join(f'{ms[ok & (w >= a) & (w < b)].mean():9.1f} {m[ok & (w >= a) & (w < b)].mean():6.3f}' if (ok & (w >= a) & (w < b)).any() else ' ' * 16 for a, b in bands))
if 'choose' in O:
    C = {}; print('\nchosen: the fastest setting with 0.95 of the exact ten on average, and the fastest with 0.95 on every filter (* = not reached; the most accurate one instead)')
    for k, v in rows.items():
        a = [x for x in v if x[2] >= .95 - 1e-9]; b = [x for x in v if x[3] >= .95 - 1e-9]; p = min(a, key=lambda x: x[1]) if a else max(v, key=lambda x: x[2]); w = min(b, key=lambda x: x[1]) if b else max(v, key=lambda x: (round(x[3], 3), -x[1])); C[k] = {'average': p[0], 'average met': bool(a), 'every filter': w[0], 'every filter met': bool(b)}
        print(f'{k:26s} average {str(p[0]):30s} {p[1]:6.1f} ms {p[2]:.3f}{"" if a else "*"}   every filter {str(w[0]):30s} {w[1]:6.1f} ms {w[3]:.3f}{"" if b else "*"}')
    json.dump(C, open(O['choose'], 'w'), indent=1)
