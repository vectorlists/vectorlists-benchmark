"""Cheapest setting of each family that reaches 0.95 of the exact ten: on average, and on every list.  Uses saved rows only, and is tuned on the pilot's own questions.   usage: reach.py PILOT-ROWS.npz CURVES.npz"""
import sys, numpy as np
P, C = np.load(sys.argv[1]), np.load(sys.argv[2]); R, K = C['rows'], [str(k) for k in C['arms']]; f = R[:, 0]; n = R[:, 3]; T = {k: R[:, 4 + 4 * i:8 + 4 * i] for i, k in enumerate(K)}; X = P['exact']; em = {g: X[X[:, 0] == g, 3].mean() for g in np.unique(f)}
E = np.column_stack([[em[g] for g in f], np.ones(len(f)), np.ones(len(f)), np.full(len(f), 10.)]); cuts = (0, 25000, 50000, 100000, 200000, 400000, 800000)
fam = {'stock pgvector: exact join up to a size, HNSW above': {f'exact to {c}, {k}': np.where((n <= c)[:, None], E, T[k]) for c in cuts for k in K if k.startswith('stock')},
       '(d) packed runs per list, HNSW above a size': {f'{k} to {c}, {s}': np.where((n <= c)[:, None], T[k], T[s]) for c in (300000, 800000, 10**9) for k in K if k.startswith('runs') for s in K if s.startswith('stock')},
       '(f) packed runs per movie, HNSW above a size': {f'{k} to {c}, {s}': np.where((n <= c)[:, None], T[k], T[s]) for c in (50000, 100000, 200000, 300000, 10**9) for k in K if k.startswith('movie_runs') for s in K if s.startswith('stock')}}
for name, S in fam.items():
    print(name)
    for goal, ok in (('0.95 on average', lambda d: d[:, 1].mean() >= .95), ('0.95 on every list', lambda d: min(d[f == g, 1].mean() for g in np.unique(f)) >= .95 - 1e-9)):
        good = {k: d for k, d in S.items() if ok(d)}
        if not good: print(f'   {goal:20s} not reached'); continue
        k = min(good, key=lambda k: good[k][:, 0].mean()); d = good[k]; print(f'   {goal:20s} {d[:, 0].mean():6.1f} ms, 95th {np.percentile(d[:, 0], 95):6.1f}, exact {d[:, 1].mean():.3f}, within 2% {d[:, 2].mean():.4f}   [{k}]')
