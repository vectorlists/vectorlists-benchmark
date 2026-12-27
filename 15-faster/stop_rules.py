"""Can a search stop reading a large list once its answer has settled?  Offline, no database, no codes.

Each list's members are read group by group, nearest group first (groups as in the database: pl2.arxiv_cell; a group's centre
is the normalised mean of its rows). While reading, the running ten best (by similarity plus noise, standing in for the coded
estimate) change now and then. A stopping rule looks only at that: at the end of a group it stops when the last change is
far enough behind. Scored: share of the exact ten read before stopping (the most the search can find), and members read.
Compared with a fixed number of members per question.

    python stop_rules.py <data folder> <group csv: id,grp> <noise sd in similarity units> <out.npz>
Questions: the 574 of paired.py (per=10, seed 3), on lists of at least 1% of the rows.
"""
import sys, time, numpy as np
D, G, NOISE, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]; t0 = time.time()
V = np.load(D + '/vectors.npy', mmap_mode='r'); M = np.load(D + '/masks.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy')
N = len(V); grp = np.loadtxt(G, delimiter=',', dtype='i8')[:, 1]; K = grp.max() + 1
g = np.random.default_rng(3); Q = A
Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:10] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]
Q = Q[Q[:, 3] >= .01 * N]
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
Hq = unit(H[Q[:, 2].astype(int)]); C = np.zeros((K, V.shape[1]), 'f4'); S = np.zeros((len(Q), N), 'f2')
for i in range(0, N, 100000):
    X = np.array(V[i:i + 100000], 'f4'); np.add.at(C, grp[i:i + 100000], unit(X)); S[:, i:i + 100000] = Hq @ X.T
C = unit(C); print(f'{len(Q)} questions, similarities in {time.time() - t0:.0f} s', flush=True)
rng = np.random.default_rng(7); rec = []
for qi, a in enumerate(Q):
    l = int(a[0]); mem = np.flatnonzero(M[l]); rank = np.argsort(np.argsort(-(C @ Hq[qi]))); o = np.argsort(rank[grp[mem]], kind='stable')
    s = S[qi, mem[o]].astype('f4'); e = s + NOISE * rng.standard_normal(len(s)).astype('f4')
    true = s >= a[4] - 2e-3                                  # f2 similarities: the exact ten (ties at f2 precision included)
    gr = rank[grp[mem[o]]]; ends = np.flatnonzero(np.r_[gr[1:] != gr[:-1], True]) + 1   # members read at the end of each group
    # running ten best by e: positions where a member enters them
    top = np.full(10, -9.0, 'f4'); chg = []; t10 = -9.0
    for b in range(0, len(e), 8192):
        blk = e[b:b + 8192]
        for j in np.flatnonzero(blk > t10):
            if blk[j] > t10:
                top[np.argmin(top)] = blk[j]; t10 = top.min(); chg.append(b + j)
    chg = np.array(chg); last = np.r_[-1, chg][np.searchsorted(chg, ends - 1, side='right')]   # last change at or before each group end
    pos = np.flatnonzero(true); rec.append((ends, last + 1, pos, true.sum()))
    if qi % 50 == 0: print(qi, f'{time.time() - t0:.0f} s', flush=True)
np.savez(out, asked=Q, noise=NOISE, **{f'ends{i}': r[0] for i, r in enumerate(rec)}, **{f'last{i}': r[1] for i, r in enumerate(rec)}, **{f'pos{i}': r[2] for i, r in enumerate(rec)})
def score(stop_at):                                   # stop_at: members read per question
    found = np.array([min(10, (r[2] < s).sum()) / min(10, r[3]) if r[3] else 1 for r, s in zip(rec, stop_at)]); return found.mean(), np.mean(stop_at)
share = Q[:, 3] / N; big = share >= .3
print(f'\nnoise sd {NOISE}: share of the exact ten read, and mean members read  (1-30% lists / over 30% / all)')
def line(name, stop):
    f = [score(np.array(stop)[m]) if False else None for m in ()]
    cells = []
    for m in (~big, big, np.ones(len(Q), bool)):
        found = np.array([min(10, (r[2] < s).sum()) / min(10, r[3]) for r, s, k in zip(rec, stop, m) if k]); cells.append(f'{found.mean():.3f} {np.mean(np.array(stop)[m]):7.0f}')
    print(f'  {name:34s} ' + ' | '.join(cells), flush=True)
for B in (8000, 16000, 24000, 32000, 48000, 64000):
    line(f'fixed {B}', [min(B, r[0][-1]) for r in rec])
for mn in (2000, 4000, 8000):
    for f in (0.3, 0.5, 0.7, 1.0, 1.5):
        for cap in (64000, 128000):
            stop = []
            for r in rec:
                ends, last = r[0], r[1]; ok = (ends >= mn) & (ends - last >= f * last) | (ends >= cap)
                stop.append(min(ends[np.argmax(ok)] if ok.any() else ends[-1], max(cap, mn)))
            line(f'min {mn} stop when quiet {f} x read, cap {cap // 1000}k', stop)
