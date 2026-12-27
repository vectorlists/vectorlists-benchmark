"""Group-level likely bounds: order a list's groups by how good a member they could hold, and stop when none left could beat
the running tenth best.  Offline, no database, no codes (noise stands in for the coded estimate).

For a unit question q and a group with unit centre c, a member v = a c + sqrt(1 - a^2) u (u a unit vector orthogonal to c) has
similarity  a x + sqrt(1 - a^2) <q, u>,  x = <q, c>.  <q, u> is treated as noise of spread s sqrt(1 - x^2) (s measured on the
data: the spread of <q, u> over members and questions).  A group's likely best member, over a in [a_lo, a_hi] (the group's
1st and 99th percentile of a) and <q, u> = z s sqrt(1 - x^2):  max over a of  a x + sqrt(1 - a^2) y,  y = z s sqrt(1 - x^2).
Groups are read in order of this bound (z_order), and reading stops at the end of a group when the next group's bound (z_stop)
is below the running tenth best.  Scored as stop_rules.py: share of the exact ten read, mean members read.

    python stop_bound.py <data folder> <group csv: id,grp> <noise sd> <out.txt is stdout>
"""
import sys, time, numpy as np
D, G, NOISE = sys.argv[1], sys.argv[2], float(sys.argv[3]); t0 = time.time()
V = np.load(D + '/vectors.npy', mmap_mode='r'); M = np.load(D + '/masks.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy')
N = len(V); grp = np.loadtxt(G, delimiter=',', dtype='i8')[:, 1]; K = grp.max() + 1
g = np.random.default_rng(3); Q = A
Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:10] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]
Q = Q[Q[:, 3] >= .01 * N]
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)
Hq = unit(H[Q[:, 2].astype(int)]); C = np.zeros((K, V.shape[1]), 'f4'); S = np.zeros((len(Q), N), 'f2')
for i in range(0, N, 100000):
    X = unit(np.array(V[i:i + 100000], 'f4')); np.add.at(C, grp[i:i + 100000], X); S[:, i:i + 100000] = Hq @ X.T
C = unit(C); alpha = np.zeros(N, 'f4')
for i in range(0, N, 100000):
    X = unit(np.array(V[i:i + 100000], 'f4')); alpha[i:i + 100000] = (X * C[grp[i:i + 100000]]).sum(1)
o = np.argsort(grp, kind='stable'); st = np.r_[0, np.cumsum(np.bincount(grp, minlength=K))]
a_lo = np.array([np.percentile(alpha[o[st[k]:st[k + 1]]], 1) if st[k + 1] > st[k] else 0 for k in range(K)], 'f4')
a_hi = np.array([np.percentile(alpha[o[st[k]:st[k + 1]]], 99) if st[k + 1] > st[k] else 0 for k in range(K)], 'f4')
# spread of <q, u>: sample members, all questions
smp = g.choice(N, 20000, replace=False); Xs = unit(np.array(V[np.sort(smp)], 'f4')); gs = grp[np.sort(smp)]; As = alpha[np.sort(smp)]
x = Hq @ C[gs].T; sim = Hq @ Xs.T; qu = (sim - As * x) / np.sqrt(np.maximum(1 - As ** 2, 1e-6)); s = float(np.std(qu / np.sqrt(np.maximum(1 - x ** 2, 1e-6))))
print(f'{len(Q)} questions; spread s of <q,u> / sqrt(1-x^2): {s:.4f} (1/sqrt(dim) = {1 / np.sqrt(V.shape[1]):.4f}); median a {np.median(alpha):.3f}; {time.time() - t0:.0f} s', flush=True)
def bound(x, z):
    y = z * s * np.sqrt(np.maximum(1 - x ** 2, 0)); r = np.sqrt(x ** 2 + y ** 2); astar = np.where(r > 0, x / np.maximum(r, 1e-9), 1)
    a = np.clip(astar, a_lo, a_hi); return a * x + np.sqrt(np.maximum(1 - a ** 2, 0)) * y
rng = np.random.default_rng(7); per_q = []
ZO = (0, 2, 3, 4); ZS = (2, 3, 4, 5, 6)
for qi, a in enumerate(Q):
    l = int(a[0]); mem = np.flatnonzero(M[l]); xq = C @ Hq[qi]; s_all = S[qi, mem].astype('f4'); e_all = s_all + NOISE * rng.standard_normal(len(mem)).astype('f4')
    true_all = s_all >= a[4] - 2e-3; gm = grp[mem]; res = {}
    for zo in ZO:
        b_order = xq if zo == 0 else bound(xq, zo); rank = np.argsort(np.argsort(-b_order)); o = np.argsort(rank[gm], kind='stable')
        e = e_all[o]; gr = rank[gm[o]]; ends = np.flatnonzero(np.r_[gr[1:] != gr[:-1], True]) + 1   # members read at the end of each group
        # running tenth best at each group end
        t10 = np.empty(len(ends), 'f4'); top = np.full(10, -9.0, 'f4'); prev = 0
        for k_, en in enumerate(ends):
            seg = e[prev:en]; prev = en
            if len(seg): top = np.partition(np.r_[top, seg], -10)[-10:]
            t10[k_] = top.min()
        pos = np.flatnonzero(true_all[o]); order_g = np.argsort(rank)
        for zs in ZS:
            bs = bound(xq, zs)[order_g]                       # bound of groups in read order
            # next group *of this list* in read order: groups with no members of the list are skipped
            gl = np.unique(gm); has = np.zeros(K, bool); has[gl] = True; hb = np.where(has[order_g], bs, -9.0)
            nxt_list = np.maximum.accumulate(hb[::-1])[::-1]  # best bound among the groups still to read (from each read position)
            cut = rank[gm[o][ends - 1]] + 1                   # read position after each group end
            later = np.r_[nxt_list, -9.0][np.minimum(cut, K)]
            stop_k = np.flatnonzero(later < t10); stop = ends[stop_k[0]] if len(stop_k) else ends[-1]
            res[(zo, zs)] = (stop, min(10, (pos < stop).sum()) / min(10, true_all.sum()))
        for B in (8000, 16000, 24000, 32000, 48000):
            res[(zo, 'fixed', B)] = (min(B, len(mem)), min(10, (pos < B).sum()) / min(10, true_all.sum()))
    per_q.append(res)
    if qi % 100 == 0: print(qi, f'{time.time() - t0:.0f} s', flush=True)
big = Q[:, 3] >= .3 * N
print(f'\nnoise sd {NOISE}: share of the exact ten read, mean members read   (1-30% lists | over 30% | all)')
for key in per_q[0]:
    cells = []
    for m in (~big, big, np.ones(len(Q), bool)):
        v = np.array([r[key] for r, k in zip(per_q, m) if k]); cells.append(f'{v[:, 1].mean():.3f} {v[:, 0].mean():7.0f}')
    name = (f'order z {key[0]}, ' + (f'fixed {key[2]}' if key[1] == 'fixed' else f'stop below bound z {key[1]}')) if key[0] else ('centre order, ' + (f'fixed {key[2]}' if key[1] == 'fixed' else f'stop below bound z {key[1]}'))
    print(f'  {name:40s} ' + ' | '.join(cells), flush=True)
