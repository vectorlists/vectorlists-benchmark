"""Groups where one side never reaches a level: which side, how close it came, and what the other needed.   python not_reached.py <rows> <test folder> ..."""
import sys, os, numpy as np
N = int(sys.argv[1]); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from final_groups import curve
B = ((0, .01), (.01, .1), (.1, .3), (.3, 2)); W = ('up to 1%', '1-10%', '10-30%', 'over 30%')
at = lambda c, v: np.nan if c[0][-1] < v else c[1][0] if c[0][0] >= v else float(np.interp(v, *c))
for d in sys.argv[2:]:
    for name in ('ten', 'hundred', 'changed'):
        if not os.path.exists(f'{d}/{name}.npz'): continue
        z = np.load(f'{d}/{name}.npz'); S = [str(s) for s in z['systems']]; ms, fo, A = z['ms'][1], z['found'][1], z['asked']; s = A[:, 3] / N; pick = lambda k: [(ms[i], fo[i]) for i, x in enumerate(S) if x.startswith(k)]
        for v in (.95, .99):
            n = dict(both=0, qdrant=0, ours=0, neither=0); lines = []
            for side, w in ((1, 'inside'), (0, 'outside')):
                for (lo, hi), b in zip(B, W):
                    m = (s >= lo) & (s < hi) & (A[:, 1] == side)
                    if not m.any(): continue
                    q, o = curve(pick('qdrant'), m), curve(pick('lists'), m); tq, to = at(q, v), at(o, v); k = 'both' if tq == tq and to == to else 'qdrant' if tq == tq else 'ours' if to == to else 'neither'; n[k] += 1
                    if k == 'qdrant': lines.append(f'      {w}, {b}: ours at most {o[0][-1]:.4f} in {o[1][-1]:.2f} ms; Qdrant reaches {v} in {tq:.2f} ms (its time at our {o[0][-1]:.4f}: {at(q, o[0][-1]):.2f} ms, {at(q, o[0][-1]) / o[1][-1]:.2f} times ours)')
            print(f'{d}, {name}, {v}: reached by both {n["both"]}, only Qdrant {n["qdrant"]}, only ours {n["ours"]}, neither {n["neither"]}'); print('\n'.join(lines)) if lines else None
