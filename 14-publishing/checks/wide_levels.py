"""The pass rule of wider-comparison.md: at 0.95 and at 0.99 found, is any group below 1 time, and is the whole above 1.5?   python wide_levels.py <rows> <test folder> ...
Each side's time at a level is read off the line through its own settings (final_groups.curve). A side whose fastest setting already finds more than the level counts with that setting. '-': Qdrant never reaches the level. 0.00: only Qdrant does, which counts as lost."""
import sys, os, numpy as np
N = int(sys.argv[1]); FOLDERS = sys.argv[2:]; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from final_groups import curve
B = ((0, .01), (.01, .1), (.1, .3), (.3, 2), (0, 2)); W = ('up to 1%', '1-10%', '10-30%', 'over 30%', 'all')
def at(c, v): F, T = c; return np.nan if F[-1] < v else T[0] if F[0] >= v else np.interp(v, F, T)
for d in FOLDERS:
    for name in ('ten', 'hundred', 'changed'):
        if not os.path.exists(f'{d}/{name}.npz'): continue
        Z = np.load(f'{d}/{name}.npz'); S = [str(s) for s in Z['systems']]; two = Z['asked'][:, 0] >= 1e6          # questions on two lists at once are also shown on their own
        for part, note in [(np.ones(len(two), bool), '')] + ([(~two, ', one list'), (two, ', two lists')] if two.any() else []):
            ms, fo, A = Z['ms'][1][:, part], Z['found'][1][:, part], Z['asked'][part]; share = A[:, 3] / N; pick = lambda k: [(ms[i], fo[i]) for i, s in enumerate(S) if s.startswith(k)]; bad = []; row = []
            for v in (.95, .99):
                for side, w in ((1, 'inside'), (0, 'outside'), (None, 'both')):
                    for (lo, hi), b in zip(B, W):
                        m = (share >= lo) & (share < hi) & ((A[:, 1] == side) if side is not None else True)
                        if not m.any(): continue
                        r = at(curve(pick('qdrant'), m), v) / at(curve(pick('lists'), m), v)
                        if side is not None and b != 'all' and at(curve(pick('qdrant'), m), v) > 0 and not at(curve(pick('lists'), m), v) > 0: r = 0.          # Qdrant reaches the level and no setting of ours does: lost
                        if side is None and b == 'all': row.append(f'{v}: all {r:.2f}' if r == r else f'{v}: all -')
                        elif side is not None and b != 'all': bad.append((r if r == r else 1e9, f'{r:.2f} ({v}, {w}, {b})'))
            print(f'{d}, {name}{note}:  {"   ".join(row)}   lowest groups: {", ".join(x[1] for x in sorted(bad)[:3])}   groups not reached by one side: {sum(x[0] == 1e9 for x in bad)} of {len(bad)}')
