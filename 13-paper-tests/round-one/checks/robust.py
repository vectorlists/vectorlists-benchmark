"""Rule 8 again without the 'level counts as equal' clause, the filter-in-vector design on its own 12 filters, and how much the two final passes differ.   usage: robust.py"""
import sys, os, numpy as np; os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
src = open('compare.py').read().split("print('\\nout, and because of which design:')")[0]; import io, contextlib
sys.argv = ['compare.py', 'results/chosen-reviews.json,results/final-reviews-1,results/final-reviews-2', 'results/chosen-arxiv.json,results/final-arxiv-1,results/final-arxiv-2']
with contextlib.redirect_stdout(io.StringIO()): exec(src)
skip = {'default', 'exact', 'stock'}; print('without the clause for level times (plain means only):')
for a in names:
    if a in skip: continue
    by = []
    for b in names:
        if b in (a, 'exact'): continue
        v = []
        for l, t in cells:
            x, y = X.get((a, l, t)), X.get((b, l, t))
            if x is None and y is None: v.append(0); continue
            if y is None: v.append(1); continue
            if x is None: v.append(-1); continue
            ok = ~np.isnan(x) & ~np.isnan(y)
            if ok.sum() < (~np.isnan(x)).sum(): v.append(1); continue
            v.append(np.sign(np.nanmean(y[ok]) - np.nanmean(x[ok])))
        mb = [(X[a, l, 'MB'], X[b, l, 'MB']) for l in ('reviews', 'arxiv')]
        if max(v) <= 0 and all(y <= x * 1.02 for x, y in mb) and (min(v) < 0 or any(y < x * .98 for x, y in mb)): by.append(b)
    print(f'  {a:26s} {"goes on" if not by else "out: " + ", ".join(by)}'[:170])
v = X['vector', 'arxiv', 'average']; ok = ~np.isnan(v); print('\non the 12 arXiv filters the filter-in-vector design can answer, mean ms at 0.95 on average | on every filter')
for k in ('vector', 'runs and graph', 'runs', 'runs with plain codes', 'parent runs', 'cellmap', 'stock'): print(f'  {k:24s} ' + ' | '.join(f'{np.nanmean(X[k, "arxiv", t][ok]):5.1f}' for t in ('average', 'every filter')))
import glob; print('\nsecond final pass against the first, ratio of mean times')
for l in ('reviews', 'arxiv'):
    r = {}
    for f in sorted(glob.glob(f'results/final-{l}-1/*.npz')):
        z, y = np.load(f), np.load(f.replace('-1/', '-2/')); r[str(z['system'])] = (np.nanmean(y['ms'], 1) / np.nanmean(z['ms'], 1), (z['ids'] != y['ids']).any(2).mean())
    q = np.concatenate([x[0] for x in r.values()]); print(f'  {l}: median {np.median(q):.2f}, from {q.min():.2f} to {q.max():.2f}; farthest:', ', '.join(f'{k} {" ".join(f"{z:.2f}" for z in x[0])}' for k, x in sorted(r.items(), key=lambda kv: -max(abs(np.log(kv[1][0]))))[:4]), '| questions with different answers:', max(x[1] for x in r.values()))
