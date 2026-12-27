"""Every group of the final test against the target: no group below 1x, more than 1.5x overall.   python final_groups.py <results folder> [rows]
With rows: a folder that holds ten.npz, hundred.npz and changed.npz of one data set. Without: one with arxiv/ and reviews/.
Ratio = Qdrant's time at our accuracy divided by our time. '<' : our accuracy lies below Qdrant's fastest setting, so the ratio is an upper limit and does not count as shown;
'>' : above its most accurate one, so it is a lower limit. The interval resamples whole lists 2,000 times."""
import sys, os, numpy as np
N = dict(arxiv=1000000, reviews=1496493); B = ((0, .01), (.01, .1), (.1, .3), (.3, 2), (0, 2)); rng = np.random.default_rng(1)
def curve(q, m): p = np.array(sorted(((f[m].mean(), t[m].mean()) for t, f in q), key=lambda x: (x[0], -x[1]))); on = p[:, 1] <= np.minimum.accumulate(p[::-1, 1])[::-1]; on[:-1] &= p[1:, 0] > p[:-1, 0]; return p[on, 0], p[on, 1]          # without the settings that another one beats in both, which would bend the line upwards
def ratio(q, t, f, m):
    F, T = curve(q, m); a = f[m].mean(); return ('>', T[-1] / t[m].mean()) if a > F[-1] else ('<', T[0] / t[m].mean()) if a < F[0] else (' ', np.interp(a, F, T) / t[m].mean())
if __name__ == "__main__":
    R = sys.argv[1]
    if len(sys.argv) > 2: N = {".": int(sys.argv[2])}
    NAMES = ("ten", "ten-later", "hundred", "hundred-later", "changed")
else: NAMES = ()
for name in NAMES:
    for T in N:
        if not os.path.exists(f'{R}/{T}/{name}.npz'): continue
        z = np.load(f'{R}/{T}/{name}.npz'); S = [str(s) for s in z['systems']]; ms, fo, A = z['ms'][1], z['found'][1], z['asked']; q = [(ms[i], fo[i]) for i, s in enumerate(S) if s.startswith('qdrant')]; share = A[:, 3] / N[T]; print(f'\n{T if T != "." else os.path.basename(os.path.abspath(R))}, {name}: {len(A)} questions, lists {len(np.unique(A[:, 0]))}')
        for i, s in enumerate(S):
            if s.startswith('qdrant'): print(f'  {s:22s} found {fo[i].mean():.3f}  {ms[i].mean():.2f} ms'); continue
            row = []
            for side in (1, 0, None):
                for lo, hi in B:
                    m = (share >= lo) & (share < hi) & ((A[:, 1] == side) if side is not None else True)
                    g, r = ratio(q, ms[i], fo[i], m) if m.any() else ('', np.nan); row.append(f'{g}{r:4.2f}')
            L = np.unique(A[:, 0]); at = {l: np.flatnonzero(A[:, 0] == l) for l in L}; b = [ratio(q, ms[i], fo[i], np.concatenate([at[l] for l in rng.choice(L, len(L))]))[1] for _ in range(2000)]
            print(f'  {s:22s} found {fo[i].mean():.3f}  {ms[i].mean():.2f} ms | in {" ".join(row[:5])} | out {" ".join(row[5:10])} | both {" ".join(row[10:])}  [{np.percentile(b, 2.5):.2f} to {np.percentile(b, 97.5):.2f}]')
