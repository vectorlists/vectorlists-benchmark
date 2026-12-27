"""Print the offline tables from saved rows.  usage: an_offline.py rank12.npy [rank8.npy ...] capped.npy"""
import sys, numpy as np
RS = (10, 30, 100, 200, 300, 500, 1000, 2000); CAPS = (10000, 20000, 50000, 100000, 200000); n = 1e6
for p in sys.argv[1:]:
    A = np.load(p); sel = A[:, 3] / n; print(f'\n== {p}')
    for side, sn in ((0, 'outside'), (1, 'inside'), (2, 'no filter')):
        for lo, hi in ((0, .02), (.02, .12), (.12, .3), (.3, 1.01)):
            k = (A[:, 1] == side) & (sel >= lo) & (sel < hi)
            if not k.sum(): continue
            a = A[k]
            if 'capped' in p:
                print(f'{sn:9s} {lo:.0%}-{hi:.0%} {k.sum():4d} | ' + ' | '.join(f'about {c//1000}k scored: {np.median(a[:, 4 + 7*i]):.0f} ranges, fetch 300 exact {a[:, 4 + 7*i + 3].mean():.3f} 2% {a[:, 4 + 7*i + 4].mean():.3f}, fetch 1000 {a[:, 4 + 7*i + 5].mean():.3f} {a[:, 4 + 7*i + 6].mean():.3f}' for i, c in enumerate(CAPS)))
            else:
                print(f'{sn:9s} {lo:.0%}-{hi:.0%} {k.sum():4d} | corr {a[:, 5].mean():.3f} | exact ten found when fetching ' + ' '.join(f'{R}:{a[:, 7 + 2*i].mean():.3f}' for i, R in enumerate(RS)) + ' | within 2% ' + ' '.join(f'{R}:{a[:, 8 + 2*i].mean():.3f}' for i, R in enumerate(RS[:6])))
