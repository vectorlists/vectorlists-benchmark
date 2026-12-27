"""Summary tables for pg_four_designs.py.   usage: an_four.py LABEL=FILE.npz [LABEL=FILE.npz ...]"""
import sys, numpy as np
NAMES = {'stock40': 'Stock HNSW, ef 40', 'stock200': 'Stock HNSW, ef 200', 'exact': 'Exact join and sort', 'table': '(a) own table, all codes read', 'table_near': '(a) own table, nearest clusters', 'column': '(b) column, all codes read', 'column_near': '(b) column, nearest clusters',
         'id': '(c) inside the id, all codes read', 'id_near': '(c) inside the id, nearest clusters', 'bits': '(b2) 1-bit code in a column, stock pgvector', 'runs': '(d) packed runs, re-checked'}
CL = [('under 2%', 0, .02), ('2 to 12%', .02, .12), ('12 to 30%', .12, .3), ('over 30%', .3, 1.01)]
for item in sys.argv[1:]:
    lab, fn = item.split('='); z = np.load(fn); R, X, ARMS = z['rows'], z['exact'], list(z['arms']); f = R[:, 0].astype(int); sel = R[:, 3] / 1e6; key = f * 2 + R[:, 1].astype(int)
    D = {k: R[:, 4 + 4 * i:8 + 4 * i] for i, k in enumerate(ARMS)}; em = {int(g): X[(X[:, 0] == g) & (X[:, 2] == 1), 3].mean() for g in np.unique(X[:, 0])}
    D['exact'] = np.column_stack([[em[int(g)] for g in f], np.ones(len(f)), np.ones(len(f)), np.full(len(f), 10.)]); assert X[:, 4].min() == 1
    W = {}
    for k in D:      # arms timed on every fifth question: give each question the mean of its own filter and side
        d = D[k].copy()
        if np.isnan(d).any():
            for g in np.unique(key):
                m = key == g; have = m & ~np.isnan(D[k][:, 0]); have = have if have.any() else (f == g // 2) & ~np.isnan(D[k][:, 0])
                d[m & np.isnan(D[k][:, 0])] = D[k][have].mean(0)
        W[k] = d
    print(f'\n== {lab}: {len(R)} questions, {len(np.unique(f))} lists'); print(f'{"":46s} {"mean ms":>8s} {"95th":>7s} {"exact":>6s} {"in 2%":>6s} {"worst list":>10s} {"<0.8":>5s} {"short":>5s} | ' + ' | '.join(f'{c[0]:>14s}' for c in CL))
    for k in ('stock40', 'stock200', 'exact', 'table', 'table_near', 'column', 'column_near', 'id', 'id_near', 'bits', 'runs'):
        d, raw = W[k], D[k][~np.isnan(D[k][:, 0])]; worst = min(d[f == g, 2].mean() for g in np.unique(f))
        print(f'{NAMES[k]:46s} {d[:, 0].mean():8.1f} {np.percentile(d[:, 0], 95):7.1f} {raw[:, 1].mean():6.3f} {raw[:, 2].mean():6.3f} {worst:10.3f} {int((raw[:, 2] < .8 - 1e-9).sum()):5d} {int((raw[:, 3] < 10).sum()):5d} | ' + ' | '.join(f'{d[(sel >= lo) & (sel < hi), 0].mean():7.1f} {d[(sel >= lo) & (sel < hi), 2].mean():.3f} ' for _, lo, hi in CL))
    print('  with stock HNSW ef 200 for lists above a cut-off (mean ms, 95th, exact, within 2%, worst list, questions below 0.8):')
    for k in ('table', 'column', 'column_near', 'id_near', 'bits', 'runs'):
        o = []
        for cut in (100000, 200000, 300000, 500000):
            d = np.where((R[:, 3] <= cut)[:, None], W[k], W['stock200']); o.append(f'{cut//1000}k: {d[:, 0].mean():5.1f} {np.percentile(d[:, 0], 95):5.1f} {d[:, 1].mean():.3f} {d[:, 2].mean():.4f} {min(d[f == g, 2].mean() for g in np.unique(f)):.3f} {int((d[:, 2] < .8 - 1e-9).sum())}')
        print(f'  {NAMES[k]:44s} ' + ' | '.join(o))
    print('  stock pgvector with a size switch: exact join up to the cut-off, HNSW ef 200 above it')
    print('   ', ' | '.join(f'{cut//1000}k: {d[:, 0].mean():5.1f} {np.percentile(d[:, 0], 95):5.1f} {d[:, 1].mean():.3f} {d[:, 2].mean():.4f} {min(d[f == g, 2].mean() for g in np.unique(f)):.3f} {int((d[:, 2] < .8 - 1e-9).sum())} short {int((d[:, 3] < 10).sum())}' for cut in (20000, 50000, 100000, 200000) for d in [np.where((R[:, 3] <= cut)[:, None], W['exact'], W['stock200'])]))
    for k in ('bits', 'runs'): print(f'  {NAMES[k]}: share of rows within 2% {D[k][:, 2].mean():.5f}, questions below 1.0: {int((D[k][:, 2] < 1 - 1e-9).sum())}, lowest {D[k][:, 2].min():.1f}')
    b = np.random.default_rng(1)
    for x, y in (('column_near', 'id_near'), ('column', 'id'), ('column_near', 'runs'), ('bits', 'runs'), ('id_near', 'runs')):
        e = D[x][:, 0] - D[y][:, 0]; bs = [e[b.integers(0, len(e), len(e))].mean() for _ in range(2000)]; print(f'  {x} minus {y}: {e.mean():.2f} ms, 95% interval {np.percentile(bs, 2.5):.2f} to {np.percentile(bs, 97.5):.2f}')
    v = ~np.isnan(D['table'][:, 0]); print('  same accuracy question by question: column = id', bool((D['column'][:, 1:] == D['id'][:, 1:]).all()), '| own table = column', bool((D['table'][v, 1:] == D['column'][v, 1:]).all()), '| ids where near = all', round(float((D['column'][:, 2] == D['column_near'][:, 2]).mean()), 3))
