"""Applies rule 8.  Design A is out if some design B is, on both data sets and at both targets, at least as fast (or level: the 95% interval of the difference includes zero),
adds no more storage (within 2%), and is really better somewhere.  A target nobody can meet with a design counts as infinitely slow for it.
Intervals: filters are drawn again first, then questions within them, the same draw for both designs.
A design that answers fewer filters is compared on those, and cannot push out one that answers all.
usage: compare.py CHOSEN-reviews.json,RUN[,RUN...] CHOSEN-arxiv.json,RUN[,RUN...]          CHOSEN comes from score.py, RUN are folders of the final passes"""
import sys, json, glob, numpy as np
rng = np.random.default_rng(5); DRAWS = 1000; X = {}
def load(spec):
    first, *runs = spec.split(','); chosen = json.load(open(first)); D = {}
    for r in runs:
        for f in glob.glob(r + '/*.npz'):
            z = np.load(f); D.setdefault(str(z['system']), []).append((json.loads(str(z['settings'])), z['ms'].astype('f8'), int(z['bytes']))); Q = z['questions']
    return chosen, D, Q[:, 0].astype(int)
R = {}
for lab, spec in (('reviews', sys.argv[1]), ('arxiv', sys.argv[2])):
    chosen, D, f = load(spec); G = np.unique(f); at = [np.flatnonzero(f == g) for g in G]
    draw = [np.concatenate([rng.choice(at[g], len(at[g])) for g in rng.integers(0, len(G), len(G))]) for _ in range(DRAWS)]
    R[lab] = (D, f, draw)
    for k, v in D.items():
        ms = {json.dumps(s): np.mean([x[1][j] for x in v], 0) for j, s in enumerate(v[0][0])}
        for t in ('average', 'every filter'): X[k, lab, t] = ms[json.dumps(chosen[k][t])] if chosen[k][t + ' met'] else None
        X[k, lab, 'MB'] = v[0][2] / 2**20
names = sorted({k[0] for k in X}); cells = [(l, t) for l in ('reviews', 'arxiv') for t in ('average', 'every filter')]
def versus(a, b, l, t):                                                             # -1: b faster than a, 0: level, 1: b slower
    x, y = X.get((a, l, t)), X.get((b, l, t))
    if x is None and y is None: return 0
    if y is None: return 1
    if x is None: return -1
    ok = ~np.isnan(x) & ~np.isnan(y); d = np.where(ok, y - x, np.nan); m = [np.nanmean(d[i]) for i in R[l][2]]; lo, hi = np.percentile(m, [2.5, 97.5]); return 0 if lo <= 0 <= hi else (1 if lo > 0 else -1)
def mean(k, l, t):
    x = X.get((k, l, t))
    if x is None: return '      not met      '
    m = [np.nanmean(x[i]) for i in R[l][2]]; lo, hi = np.percentile(m, [2.5, 97.5]); return f'{np.nanmean(x):6.1f} ({lo:.1f}-{hi:.1f})'
print(f'{"":26s} ' + ' '.join(f'{l + ", " + t:>22s}' for l, t in cells) + '   MB reviews, arxiv')
for k in names: print(f'{k:26s} ' + ' '.join(f'{mean(k, *c):>22s}' for c in cells) + f'   {X.get((k, "reviews", "MB"), 0):6.0f} {X.get((k, "arxiv", "MB"), 0):6.0f}')
def ratio(k, l, t):                                                                 # tuned stock pgvector's time divided by the design's, on the questions both answered
    x, y = X.get((k, l, t)), X.get(('stock', l, t if X.get(('stock', l, t)) is not None else 'average'))
    if x is None: return 'not met'
    ok = ~np.isnan(x) & ~np.isnan(y); x, y = np.where(ok, x, np.nan), np.where(ok, y, np.nan); m = [np.nanmean(y[i]) / np.nanmean(x[i]) for i in R[l][2]]; lo, hi = np.percentile(m, [2.5, 97.5]); return f'{np.nanmean(y) / np.nanmean(x):.2f} ({lo:.2f}-{hi:.2f})'
print('\ntimes faster than tuned stock pgvector (where stock misses the target on every filter, its setting for the average is used)'); print(f'{"":26s} ' + ' '.join(f'{l + ", " + t:>22s}' for l, t in cells))
for k in names: print(f'{k:26s} ' + ' '.join(f'{ratio(k, *c):>22s}' for c in cells))
print('\nout, and because of which design:'); skip = {'default', 'exact', 'stock'}
for a in names:
    if a in skip: continue
    by = []
    for b in names:
        if b == a or b == 'exact': continue
        v = [versus(a, b, *c) for c in cells]; mb = [(X[a, l, 'MB'], X[b, l, 'MB']) for l in ('reviews', 'arxiv')]
        full = all((~np.isnan(X[b, *c])).sum() >= (~np.isnan(X[a, *c])).sum() for c in cells if X.get((a, *c)) is not None and X.get((b, *c)) is not None)
        if full and max(v) <= 0 and all(y <= x * 1.02 for x, y in mb) and (min(v) < 0 or any(y < x * .98 for x, y in mb)): by.append(b)
    print(f'{a:26s} {"goes on" if not by else "out: " + ", ".join(by)}')
