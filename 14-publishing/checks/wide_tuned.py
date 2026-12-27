"""What tuning showed on one of the wider sets, and which settings go to the test.   python wide_tuned.py <results folder> <rows> [folder with our results, if another]
For 10 answers: per group, the time each side needs for 0.90, 0.95 and 0.99 found, over all of its tuned settings, interpolated between them. Then the choice, by the rule in wider-comparison.md."""
import sys, glob, os, numpy as np
R, N = sys.argv[1], int(sys.argv[2]); U = sys.argv[3] if len(sys.argv) > 3 else R; B = ((0, .01), (.01, .1), (.1, .3), (.3, 2), (0, 2)); W = ('up to 1%', '1-10%', '10-30%', 'over 30%', 'all'); LEVELS = (.90, .95, .99, .995)
def read(f): z = np.load(f); return [(os.path.basename(f)[5:-4] + ' ' + str(s), z['ms'][1][i], z['found'][1][i]) for i, s in enumerate(z['systems'])], z['asked']
Q = []; A = None
for f in sorted(glob.glob(R + '/tune-qdrant-*.npz')): q, A = read(f); Q += q
O, A2 = read(U + '/tune-ours.npz'); assert (A == A2).all()
if os.path.exists(U + '/tune-more.npz'): M, A2 = read(U + '/tune-more.npz'); assert (A == A2).all(); Q += [x for x in M if ' qdrant' in x[0]]; O += [x for x in M if ' lists' in x[0]]          # deeper settings of both, tried when neither grid reached 0.99
share = A[:, 3] / N
def need(S, m, level):                                 # time for a level of accuracy, on the lower edge of all settings, and the setting just above it
    p = sorted(((f[m].mean(), t[m].mean(), s) for s, t, f in S), key=lambda x: (x[0], -x[1])); b = np.minimum.accumulate([x[1] for x in p][::-1])[::-1]; p = [x for i, x in enumerate(p) if x[1] <= b[i] and (i + 1 == len(p) or p[i + 1][0] > x[0])]; F, T = np.array([x[0] for x in p]), np.array([x[1] for x in p])          # settings that another one beats in both are left out
    if F[-1] < level: return np.nan, f'most: {F[-1]:.3f} ({p[-1][2]})'
    k = np.searchsorted(F, level); return (np.interp(level, F, T) if k else T[0]), p[k][2]
for side, name in ((1, 'inside'), (0, 'outside'), (None, 'both')):
    for (lo, hi), w in zip(B, W):
        m = (share >= lo) & (share < hi) & ((A[:, 1] == side) if side is not None else True)
        if not m.any(): continue
        for v in LEVELS: a, x = need(O, m, v); b, y = need(Q, m, v); print(f'{name:8s}{w:9s}{m.sum():4d} questions  {v:.2f}: ours {a:6.2f} ms, Qdrant {b:6.2f} ms, ratio {b / a:5.2f}   {x} | {y}')
every = np.ones(len(A), bool); GROUPS = [m for x in (1, 0) for lo, hi in B[:4] for m in [(share >= lo) & (share < hi) & (A[:, 1] == x)] if m.any()]; print('\nours, all settings'); [print(f'  {s:26s} {f.mean():.3f} {t.mean():6.2f} ms') for s, t, f in sorted(O, key=lambda x: x[2].mean())]
for f, more in (('tune-ours.npz', 'tune-more.npz'), ('tune-ours-100.npz', 'tune-more-100.npz')):
    if not os.path.exists(f'{U}/{f}'): continue
    S = [x for g in (f, more) if os.path.exists(f'{U}/{g}') for x in read(f'{U}/{g}')[0] if ' lists' in x[0]]; pick = []
    for v in (.90, .95, .975, .99, .995):
        ok = [(t.mean(), s) for s, t, g in S if g.mean() >= v]; pick.append(min(ok)[1] if ok else max((g.mean(), s) for s, t, g in S)[1])
    every = [(max(1e-9, t.mean()), s) for s, t, g in S if all(g[m].mean() >= .99 for m in GROUPS)]; pick.append(min(every)[1] if every else max((min(g[m].mean() for m in GROUPS), s) for s, t, g in S)[1])          # and one that reaches 0.99 in every group, or comes closest to it
    print(f, 'to the test:', ' '.join(dict.fromkeys(p.split()[-1] for p in pick)))
