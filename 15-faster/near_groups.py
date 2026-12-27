"""How much of a large list must be read when its members are grouped by similarity?

All rows are grouped once (k-means on a sample, K groups).  A list keeps its members in group order, so a question can read the
nearest groups' members only.  For every tuning question on a list of at least 10% of the rows, this finds the exact ten, ranks the
groups by distance to the question, and counts the members read before each of the ten is met.  No codes and no database: only the
share of a list that has to be read.  Groups are ranked by the group's own centre, or by the mean of the list's members in the group.

    python near_groups.py <folder with vectors.npy masks.npy questions.npy asked.npy> <K> <out.npz>
"""
import sys, time, numpy as np
D, K, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]; t0 = time.time()
V = np.load(D + '/vectors.npy', mmap_mode='r'); M = np.load(D + '/masks.npy', mmap_mode='r'); Q = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy')
N, dim = V.shape; g = np.random.default_rng(5); STEP = min(100000, int(5e7 // K))   # rows per block: blocks x K similarities stay under 200 MB (a first run at K 16000 with 100000 was killed for memory)
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
S = unit(np.array(V[np.sort(g.choice(N, min(N, 40 * K), replace=False))], 'f4')); C = S[g.choice(len(S), K, replace=False)].copy()
for it in range(8):
    a = np.concatenate([(S[i:i + STEP] @ C.T).argmax(1) for i in range(0, len(S), STEP)]); n = np.bincount(a, minlength=K)
    o = np.argsort(a, kind='stable'); full = n > 0; C[full] = np.add.reduceat(S[o], np.concatenate([[0], np.cumsum(n[full])[:-1]]), axis=0); C[~full] = S[g.choice(len(S), (~full).sum())]; C = unit(C)
A = A[A[:, 3] >= .1 * N]; f = A[:, 0].astype(int); F = np.unique(f); H = unit(Q[A[:, 2].astype(int)])
cell = np.empty(N, 'i4'); top = [np.full((len(A), 10), -9., 'f4'), np.full((len(A), 10), -1)]; sums = {l: np.zeros((K, dim), 'f4') for l in F}; cnt = {l: np.zeros(K, int) for l in F}
for i in range(0, N, STEP):
    X = unit(np.array(V[i:i + STEP], 'f4')); c = (X @ C.T).argmax(1); cell[i:i + STEP] = c; sc = H @ X.T
    for l in F:
        m = np.array(M[l, i:i + STEP]); r = np.flatnonzero(f == l); cnt[l] += np.bincount(c[m], minlength=K); o = np.argsort(c[m], kind='stable'); u, s = np.unique(c[m], return_index=False), None
        cm = c[m][o]; st = np.flatnonzero(np.r_[True, cm[1:] != cm[:-1]]); sums[l][cm[st]] += np.add.reduceat(X[m][o], st, axis=0)
        ix = np.flatnonzero(m); y = sc[np.ix_(r, ix)]; k = min(10, y.shape[1]); p = np.argpartition(-y, k - 1, axis=1)[:, :k]
        a_ = np.concatenate([top[0][r], np.take_along_axis(y, p, 1)], 1); b_ = np.concatenate([top[1][r], ix[p] + i], 1); o = np.argsort(-a_, 1)[:, :10]; top[0][r] = np.take_along_axis(a_, o, 1); top[1][r] = np.take_along_axis(b_, o, 1)
depth = {}
for how in ('group centre', "mean of the list's members"):
    d = np.zeros((len(A), 10))
    for l in F:
        r = np.flatnonzero(f == l); n = cnt[l]
        if how == 'group centre': s = 2 * H[r] @ C.T
        else: mu = sums[l] / np.maximum(n, 1)[:, None]; s = 2 * H[r] @ mu.T - (mu ** 2).sum(1)[None]
        s = np.where(n[None] > 0, s, -9); o = np.argsort(-s, 1); cum = np.cumsum(n[o], 1); rank = np.empty_like(o); np.put_along_axis(rank, o, np.arange(K)[None].repeat(len(r), 0), 1)
        d[r] = np.take_along_axis(cum, np.take_along_axis(rank, cell[top[1][r]], 1), 1)
    depth[how] = d
np.savez(out, asked=A, K=K, top=top[1], group=depth['group centre'], mean=depth["mean of the list's members"])
print(f'{D.split("/")[-1]}, {K} groups, {len(A)} questions on lists of 10% of the rows and more ({time.time() - t0:.0f} s)')
grid = np.unique(np.round(np.geomspace(300, N, 400)).astype(int)); sh = A[:, 3] / N
print(f'  members to read, same number for every question, to meet this share of the exact ten{"":3s}0.95     0.97     0.99')
for how, d in depth.items():
    for name, m in (('10 to 30%, inside', (sh < .3) & (A[:, 1] == 1)), ('10 to 30%, outside', (sh < .3) & (A[:, 1] == 0)), ('over 30%, inside', (sh >= .3) & (A[:, 1] == 1)), ('over 30%, outside', (sh >= .3) & (A[:, 1] == 0)), ('all', sh > 0)):
        rec = np.array([(d[m] <= b).mean() for b in grid]); print(f'  ranked by {how:28s} {name:20s} {m.sum():4d} questions, list {A[m, 3].mean():8.0f}: ' + ' '.join(f'{grid[np.argmax(rec >= x)]:8d}' for x in (.95, .97, .99)))
