"""Two versions of the extension on the same rows, lists and questions, in two databases, taking turns.   python two_versions.py <data folder> <old database> <new database> <out.npz> <passes> <lists:...> ..."""
import sys, os, time, copy, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'package')); from common import Data, asker
D = Data(sys.argv[1]); P = int(sys.argv[5]); arms = sys.argv[6:]; Q = D.asked; n = len(Q); g = np.random.default_rng(1); ask = {}
for v, db in enumerate(sys.argv[2:4]):
    d = copy.copy(D); d.name = db
    for a in arms: ask[v, a] = asker(a, d)
for f in ask.values():
    for i in g.permutation(n)[:300]: f(Q[i][0], D.H[int(Q[i][2])])
ms = np.zeros((P, 2, len(arms), n)); found = np.zeros((2, len(arms), n))
for p in range(P):
    for a in g.permutation(len(arms)):
        for v in g.permutation(2):
            for i in g.permutation(n)[:60]: ask[v, arms[a]](Q[i][0], D.H[int(Q[i][2])])
            for i in g.permutation(n):
                q = D.H[int(Q[i][2])]; t = time.perf_counter(); ids = ask[v, arms[a]](Q[i][0], q); ms[p, v, a, i] = (time.perf_counter() - t) * 1e3
                if p == 0: found[v, a, i] = D.found(ids, Q[i])
np.savez_compressed(sys.argv[4], ms=ms, found=found, asked=Q, arms=np.array(arms)); m = np.median(ms, 0); s = Q[:, 3] / D.N
print(f'{D.name}: {n} questions, {P} passes per version, median per question')
for a, x in enumerate(arms):
    r = [m[1, a, k].mean() / m[0, a, k].mean() for k in ((s >= lo) & (s < hi) for lo, hi in ((0, .01), (.01, .1), (.1, .3), (.3, 2)))]; b = [(lambda j: m[1, a, j].mean() / m[0, a, j].mean())(g.integers(n, size=n)) for _ in range(2000)]
    print(f'  {x:22s} old {m[0, a].mean():.3f} ms, found {found[0, a].mean():.4f}   new {m[1, a].mean():.3f} ms, found {found[1, a].mean():.4f}   new / old {m[1, a].mean() / m[0, a].mean():.3f} [{np.percentile(b, 2.5):.3f} to {np.percentile(b, 97.5):.3f}]   by size {" ".join(f"{y:.2f}" for y in r)}')
