"""After the lists changed, Qdrant may still reorganise its data while the first passes are timed. Do the ratios hold in the last three passes alone?   python settled.py <rows> <test folder> ...
Same rule and same reading of the curves as wide_levels.py. What was found is that of the first pass in both columns, since later answers were only compared and not kept."""
import sys, os, numpy as np
N = int(sys.argv[1]); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from final_groups import curve
B = ((0, .01), (.01, .1), (.1, .3), (.3, 2)); at = lambda c, v: np.nan if c[0][-1] < v else c[1][0] if c[0][0] >= v else float(np.interp(v, *c))
def ratios(z, ms):
    S = [str(s) for s in z['systems']]; fo, A = z['found'][1], z['asked']; s = A[:, 3] / N; pick = lambda k: [(ms[i], fo[i]) for i, x in enumerate(S) if x.startswith(k)]; r = lambda m, v: at(curve(pick('qdrant'), m), v) / at(curve(pick('lists'), m), v)
    g = [r(m, v) for v in (.95, .99) for side in (1, 0) for lo, hi in B if (m := (s >= lo) & (s < hi) & (A[:, 1] == side)).any()]; return [r(np.ones(len(s), bool), v) for v in (.95, .99)] + [np.nanmin(g)]
for d in sys.argv[2:]:
    z = np.load(f'{d}/changed.npz'); p = z['ms_passes']; a, b = ratios(z, z['ms'][1]), ratios(z, np.median(p[-3:], 0)); f = lambda x: '  '.join(f'{v:5.2f}' for v in x)
    print(f'{d:44s} all at 0.95, at 0.99, lowest group:  every pass {f(a)}   last three {f(b)}')
