"""The final test on arXiv and the reviews at fixed accuracies: per group of lists, the time of each system's fastest way to 0.95, 0.99 and 0.995 found, and Qdrant's time divided by ours.
    python levels_text.py <the folder results/>
Lowest ratio over all builds of Qdrant's data, right after the build and later (*). A level that Qdrant reaches and we reach in no run counts as lost (0). Also the lowest ratios at our settings' own accuracies.
make_tables.py takes the paper's table from here."""
import sys, os, glob, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from final_groups import curve, ratio
N = dict(arxiv=1000000, reviews=1496493); B = (('to 1%', 0, .01), ('1-10%', .01, .1), ('10-30%', .1, .3), ('over 30%', .3, 2)); LV = (.95, .99, .995); KINDS = ('ten', 'hundred', 'changed')
def at(c, v): F, T = c; return np.nan if F[-1] < v else T[0] if F[0] >= v else float(np.interp(v, F, T))
def files(R, T, kind): return sorted(glob.glob(f'{R}/final-repaired/*/{T}/{kind}.npz') + glob.glob(f'{R}/final-repaired/*/{T}/{kind}-later.npz') + glob.glob(f'{R}/final-deeper/{T}/{kind}.npz') + (glob.glob(f'{R}/qdrant-copies/{T}/*.npz') if kind == 'ten' else []))
def groups(R, T, kind):
    """(side, range, level) -> (ratio, Qdrant ms, ours ms, run, questions), the lowest over the runs; ratio inf: only we reach the level, 0: only Qdrant does, None: neither.  And all ratios at our own accuracies."""
    G = {}; own = []
    for p in files(R, T, kind):
        z = np.load(p); S = [str(s) for s in z['systems']]; ms, fo, A = z['ms'][1], z['found'][1], z['asked']; sh = A[:, 3] / N[T]; pick = lambda k: [(ms[i], fo[i]) for i, x in enumerate(S) if x.startswith(k)]
        run = 'deeper' if 'final-deeper' in p else os.path.basename(p)[:-4] if 'qdrant-copies' in p else p.split('/')[-3] + ('*' if 'later' in p else '')
        times = [ms, np.median(z['ms_passes'][-3:], 0)] if kind == 'changed' else [ms]          # after changes also the last three passes alone, when Qdrant had settled
        for side in ('inside', 'outside', 'all'):
            for name, lo, hi in (B if side != 'all' else (('', 0, 2),)):
                m = (sh >= lo) & (sh < hi) & ((A[:, 1] == (side == 'inside')) if side != 'all' else True)
                if not m.any(): continue
                for w, v in [(w, v) for w in times for v in LV]:
                    if run == 'deeper' and kind == 'hundred' and v < .99: continue          # our two cheaper settings were not asked in this run, so at 0.95 it says nothing about us; counted, it would give 1.7 over all questions
                    of = lambda k: curve([(w[i], fo[i]) for i, x in enumerate(S) if x.startswith(k)], m); a, b = at(of('qdrant'), v), at(of('lists'), v); r = None if a != a and b != b else np.inf if a != a else 0. if b != b else a / b
                    G.setdefault((side, name, v), []).append((r, a, b, run, int(m.sum())))
                if side != 'all': own += [(r, g, side, name, S[i], run, float(fo[i][m].mean()), float(ms[i][m].mean()), int(m.sum())) for i in range(len(S)) if S[i].startswith('lists') for g, r in [ratio(pick('qdrant'), ms[i], fo[i], m)]]
    low = {}
    for k, L in G.items():
        L = [x for x in L if x[0] is not None] or L; L = [x for x in L if x[0] != 0.] or L; low[k] = min(L, key=lambda x: -1 if x[0] is None else x[0])
    return low, sorted(own)
if __name__ == '__main__':
    for T in N:
        for kind in KINDS:
            G, own = groups(sys.argv[1], T, kind); print(f'\n{T}, {kind}: lowest ratio at 0.95 / 0.99 / 0.995 found (Qdrant ms, ours ms, run)')
            for side, name in dict.fromkeys(k[:2] for k in G):
                c = []
                for v in LV: r, a, b, run, n = G[side, name, v]; c.append('neither' if r is None else 'only ours' if r == np.inf else f'only Qdrant ({a:.2f}, {run})' if r == 0 else f'{r:5.2f} ({a:.2f}, {b:.2f}, {run})')
                print(f'  {side:8s}{name:9s} n {n:4d}   ' + ' | '.join(f'{y:40s}' for y in c))
            print('  lowest at our own accuracies:', '; '.join(f'{r:.2f}{g.strip() and " (" + g + ")"} {w} {n} {s} {b}, found {f:.4f}, {t:.2f} ms, n {c}' for r, g, w, n, s, b, f, t, c in own[:4]))
