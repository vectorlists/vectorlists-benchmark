"""Ours against Qdrant at equal accuracy, by band, from a folder of paired.py runs (one system per file, rounds r1, r2, ...).

For each band of list sizes (share of the table's rows in the list) and each system: mean ms and mean found over the
second pass of every round. Qdrant's settings give a curve of (found, ms) per band; Qdrant's time at our accuracy is read
off that curve by linear interpolation (not extrapolated: '>' marks our accuracy above Qdrant's best setting, where the
ratio is against that best setting, so it understates). With several kinds of Qdrant settings (quantized, ACORN) the curve
is the best of them all at each accuracy: a setting that another one beats in both time and accuracy is left out.

    python compare.py <folder or file>[,<folder or file>...] <data folder>          (SIDE=1 or SIDE=0 in the environment: inside or outside questions only)
"""
import sys, glob, os, re, numpy as np
F = sys.argv[1]; runs = {}
for f in [f for x in F.split(',') for f in (sorted(glob.glob(x + '/*.npz')) if os.path.isdir(x) else [x])]:
    z = np.load(f)
    for k, s in enumerate(z['systems']): runs.setdefault(str(s), []).append(dict(ms=z['ms'][:, k:k + 1], found=z['found'][:, k:k + 1], asked=z['asked']))
Q = next(iter(runs.values()))[0]['asked']; N = len(np.load(sys.argv[2] + '/vectors.npy', mmap_mode='r'))

share = Q[:, 3] / N; bands = ((0, .01), (.01, .1), (.1, .3), (.3, 2)); names = ['0-1%', '1-10%', '10-30%', '30-100%', 'all']
masks = [(share >= lo) & (share < hi) for lo, hi in bands] + [np.ones(len(Q), bool)]
SIDE = os.environ.get('SIDE')   # SIDE=1: inside questions only, SIDE=0: outside only (asked column 1)
if SIDE is not None: masks = [m & (Q[:, 1] == int(SIDE)) for m in masks]
lists = np.unique(Q[:, 0])
def stats(zs):
    ms = np.mean([z['ms'][1, 0] for z in zs], 0); fo = zs[0]['found'][1, 0]
    return [ms[m].mean() for m in masks], [fo[m].mean() for m in masks], min(fo[Q[:, 0] == l].mean() for l in lists), len(zs)
S = {s: stats(z) for s, z in runs.items()}
qd = sorted([s for s in S if s.startswith('qdrant')], key=lambda s: (s.split(':')[2:], int(s.split(':')[1])))
print(f'{F}: {masks[-1].sum()} questions' + (f' (side {SIDE})' if SIDE is not None else '') + '; mean ms / found by band; rounds per system in brackets')
print(f'{"system":32s} ' + ' '.join(f'{n:>13s}' for n in names) + '  worst list')
for s in qd + [s for s in S if s.startswith(('ours', 'lists'))]:
    ms, fo, w, r = S[s]
    print(f'{s:28s} [{r}] ' + ' '.join(f'{a:6.2f} {b:.3f}' for a, b in zip(ms, fo)) + f'  {w:.3f}')
print('\nQdrant time at our accuracy / our time, by band (interpolated on the best Qdrant settings)')
for s in [s for s in S if s.startswith(('ours', 'lists'))]:
    ms, fo, w, _ = S[s]; out = []
    for b in range(len(names)):
        qf = np.array([S[q][1][b] for q in qd]); qm = np.array([S[q][0][b] for q in qd]); o = np.lexsort((-qm, qf)); qf, qm = qf[o], qm[o]; on = qm <= np.minimum.accumulate(qm[::-1])[::-1]; on[:-1] &= qf[1:] > qf[:-1]; qf, qm = qf[on], qm[on]
        if fo[b] > qf[-1]: out.append(f'>{qm[-1] / ms[b]:5.2f}')
        elif fo[b] < qf[0]: out.append(f'<{qm[0] / ms[b]:5.2f}')
        else: out.append(f' {np.interp(fo[b], qf, qm) / ms[b]:5.2f}')
    print(f'  {s:30s} ' + ' '.join(f'{x:>8s}' for x in out))
