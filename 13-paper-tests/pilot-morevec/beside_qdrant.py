"""Qdrant beside the Postgres designs, from saved rows.  'sent' needs the list first, so the time Postgres takes to hand it over is added.   usage: beside_qdrant.py QDRANT.npz CURVES.npz PILOT-ROWS.npz LOOKUP.npy"""
import sys, numpy as np
q, c, p, look = [np.load(a) for a in sys.argv[1:5]]; R = q['rows']; f = R[:, 0]; key = {(r[0], r[2]): i for i, r in enumerate(R)}; lk = {a: b for a, _, b in look}; T = {}
for i, k in enumerate(q['arms']): T['Qdrant, ' + str(k)] = R[:, [4 + 5 * i, 6 + 5 * i, 7 + 5 * i, 8 + 5 * i]]
for k in ('sent', 'sent, ef 256'): d = T[f'Qdrant, {k}'].copy(); d[:, 0] += [lk[g] for g in f]; T[f'Qdrant, {k}, with the look-up'] = d
C = c['rows']; o = np.argsort([key[(r[0], r[2])] for r in C]); C = C[o]; assert (C[:, [0, 2]] == R[:, [0, 2]]).all(); K = [str(k) for k in c['arms']]; t = {k: C[:, 4 + 4 * i:8 + 4 * i] for i, k in enumerate(K)}; big = (R[:, 3] > 300000)[:, None]
T |= {'Packed runs 600, HNSW 200 above 300,000': np.where(big, t['stock 200'], t['runs 600']), 'Packed runs 1000 to 800,000, HNSW 1000 above': np.where((R[:, 3] > 800000)[:, None], t['stock 1000'], t['runs 1000']), 'Packed runs 1000 per movie to 100,000, HNSW 400 above': np.where((R[:, 3] > 100000)[:, None], t['stock 400'], t['movie_runs 1000']), 'Stock HNSW 1000': t['stock 1000']}
B = [(0, .005), (.005, .02), (.02, .06), (.06, .12), (.12, .3), (.3, 1.01)]; sh = R[:, 3] / 1496493; print(f'{"":54s} {"mean":>6s} {"95th":>6s} {"exact":>6s} {"lists at .95":>12s} {"lowest":>6s} {"in 2%":>7s} | mean ms by share allowed: under 0.5%, to 2, to 6, to 12, to 30, over 30')
for k, d in T.items(): e = [d[f == g, 1].mean() for g in np.unique(f)]; print(f'{k:54s} {d[:, 0].mean():6.1f} {np.percentile(d[:, 0], 95):6.1f} {d[:, 1].mean():6.3f} {sum(x >= .95 - 1e-9 for x in e):6d} of {len(e)} {min(e):6.3f} {d[:, 2].mean():7.4f} | ' + ' '.join(f'{d[(sh >= a) & (sh < b), 0].mean():6.1f}' for a, b in B))
rng = np.random.default_rng(1); G = np.unique(f); ix = {g: np.flatnonzero(f == g) for g in G}
for a, b in (('Packed runs 600, HNSW 200 above 300,000', 'Qdrant, copied'), ('Packed runs 1000 to 800,000, HNSW 1000 above', 'Qdrant, copied, ef 256'), ('Qdrant, sent, with the look-up', 'Packed runs 600, HNSW 200 above 300,000')):
    o = [];
    for _ in range(2000): i = np.concatenate([rng.choice(ix[g], len(ix[g])) for g in rng.choice(G, len(G))]); o.append(T[a][i, 0].mean() / T[b][i, 0].mean())
    print(f'{a} / {b}: {T[a][:, 0].mean() / T[b][:, 0].mean():.2f} ({np.percentile(o, 2.5):.2f} to {np.percentile(o, 97.5):.2f})')
