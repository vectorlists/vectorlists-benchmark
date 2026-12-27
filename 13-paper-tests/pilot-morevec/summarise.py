"""Tables for the pilot.   usage: summarise.py DIR ROWS.npz      DIR holds lists.npz"""
import sys, numpy as np
D, FN = sys.argv[1:3]; z = np.load(FN); R, X, ARMS = z['rows'], z['exact'], [str(a) for a in z['arms']]; names = np.load(D + '/lists.npz')['names']; f = R[:, 0].astype(int); inside = R[:, 1] == 1; N = 1496493; sel = R[:, 3] / N
NM = {'stock40': 'Stock HNSW, ef 40', 'stock200': 'Stock HNSW, ef 200', 'stock_deep': 'Stock HNSW, ef 200, up to 200,000 rows', 'rule': 'Stock with a size rule (exact to 50,000)', 'exact': 'Exact join and sort', 'table': '(a) 12-byte code, own table', 'column': '(b) in a list column, all read', 'column_near': '(b) in a list column, nearest',
      'id': '(c) in the id, all read', 'id_near': '(c) in the id, nearest', 'bits': '(b2) 1-bit code in a list column', 'runs': '(d) packed runs per list', 'child_bits': '(e) 1-bit code with the parent key', 'movie_runs': '(f) packed runs per movie',
      'bits+g': '(b2) to 200,000, HNSW above', 'runs+g': '(d) to 300,000, HNSW above', 'child_bits+g': '(e) to 200,000, HNSW above', 'movie_runs+g': '(f) to 300,000, HNSW above', 'stock_where': 'Stock HNSW, condition in SQL, no list', 'movie_runs_where': '(f) condition in SQL, no list'}
T = {k: R[:, 4 + 4 * i:8 + 4 * i] for i, k in enumerate(ARMS)}; em = {int(g): X[X[:, 0] == g, 3].mean() for g in np.unique(X[:, 0])}; assert X[:, 4].min() == 1, 'the exact arm must be exact'
T['exact'] = np.column_stack([[em[g] for g in f], np.ones(len(f)), np.ones(len(f)), np.full(len(f), 10.)]); up = lambda k, cut: np.where((R[:, 3] <= cut)[:, None], T[k], T['stock200'])
T['rule'] = up('exact', 50000); T['bits+g'] = up('bits', 200000); T['runs+g'] = up('runs', 300000); T['child_bits+g'] = up('child_bits', 200000); T['movie_runs+g'] = up('movie_runs', 300000)
def line(k, m):
    m = m & ~np.isnan(T[k][:, 0]); d = T[k][m]
    if not len(d): return f'{NM[k]:42s} -'
    g = f[m]; return f'{NM[k]:42s} {d[:, 0].mean():8.1f} {np.median(d[:, 0]):7.1f} {np.percentile(d[:, 0], 95):7.1f} {d[:, 1].mean():6.3f} {d[:, 2].mean():7.4f} {min(d[g == h, 2].mean() for h in np.unique(g)):6.3f} {int((d[:, 2] < .8 - 1e-9).sum()):5d} {int((d[:, 3] < np.minimum(10, R[m, 3])).sum()):5d} {m.sum():5d}'
head = f'{"":42s} {"mean ms":>8s} {"median":>7s} {"95th":>7s} {"exact":>6s} {"in 2%":>7s} {"worst":>6s} {"<0.8":>5s} {"short":>5s} {"asked":>5s}'
ORDER = ['stock40', 'stock200', 'stock_deep', 'rule', 'exact', 'table', 'column', 'column_near', 'id', 'id_near', 'bits', 'runs', 'child_bits', 'movie_runs', 'bits+g', 'runs+g', 'child_bits+g', 'movie_runs+g']
al = np.ones(len(R), bool); mf = np.array([names[g].startswith('movie') for g in f])
for lab, m in (('all questions', al), ('question inside the list', inside), ('question outside the list', ~inside)): print(f'\n== {lab}: {int(m.sum())} questions\n{head}'); [print(line(k, m)) for k in ORDER]
print(f'\n== the condition written on the movie table, movie filters only\n{head}'); [print(line(k, mf)) for k in ('stock200', 'stock_where', 'bits', 'runs', 'child_bits', 'movie_runs', 'movie_runs_where')]
B = [('under 0.5%', 0, .005), ('0.5 to 2%', .005, .02), ('2 to 6%', .02, .06), ('6 to 12%', .06, .12), ('12 to 30%', .12, .3), ('over 30%', .3, 1.01)]
print('\n== mean ms and share within 2%, by share of reviews allowed\n' + ' ' * 42 + ' | '.join(f'{b[0]:>13s}' for b in B))
for k in ORDER[:14]:
    o = []
    for _, lo, hi in B: d = T[k][(sel >= lo) & (sel < hi) & ~np.isnan(T[k][:, 0])]; o.append(f'{d[:, 0].mean():7.1f} {d[:, 2].mean():.3f}')
    print(f'{NM[k]:42s}' + ' | '.join(o))
print('\n== filters where stock HNSW ef 200 does worst on questions outside: share within 2%, short answers, ms | the same for (d)')
for g in sorted(np.unique(f), key=lambda g: T['stock200'][(f == g) & ~inside, 2].mean())[:9]: m = (f == g) & ~inside; a, b = T['stock200'][m], T['runs'][m]; print(f'{names[g]:34s} {sel[m][0]:7.2%}  {a[:, 2].mean():.2f} {int((a[:, 3] < 10).sum()):2d}/{m.sum()} {a[:, 0].mean():6.1f} ms | {b[:, 2].mean():.2f} {b[:, 0].mean():5.1f} ms')
rng = np.random.default_rng(1); G = np.unique(f); ix = {g: np.flatnonzero(f == g) for g in G}
def boot(a, b, n=2000):      # draw filters first, then questions within each
    o = []
    for _ in range(n): i = np.concatenate([rng.choice(ix[g], len(ix[g])) for g in rng.choice(G, len(G))]); o.append((T[a][i, 0].mean() / T[b][i, 0].mean(), (T[a][i, 2] - T[b][i, 2]).mean()))
    o = np.array(o); return np.percentile(o[:, 0], [2.5, 97.5]), np.percentile(o[:, 1], [2.5, 97.5])
print('\n== time ratio and difference in share within 2%, 95% intervals (filters drawn first, then questions)')
for a, b in (('stock200', 'runs'), ('rule', 'runs'), ('column_near', 'runs'), ('id_near', 'column_near'), ('bits', 'runs'), ('movie_runs', 'runs'), ('child_bits', 'bits'), ('stock200', 'runs+g'), ('rule', 'bits+g'), ('rule', 'runs+g')):
    r, q = boot(a, b); print(f'{NM[a]:42s} / {NM[b]:36s} {T[a][:, 0].mean() / T[b][:, 0].mean():5.2f} ({r[0]:.2f} to {r[1]:.2f})   {(T[a][:, 2] - T[b][:, 2]).mean():+.4f} ({q[0]:+.4f} to {q[1]:+.4f})')
