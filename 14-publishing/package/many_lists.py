"""Thousands of made-up permission lists over the reviews, one question each.   python many_lists.py <prepared reviews folder> <out folder>
1,000 lists of 0.01% to 3% of the reviews, numbered from 10001, and 10,000 lists of 0.001% to 0.3%, numbered from 20001; sizes spread evenly on a log scale. A list is a set of whole films: every second one takes films at random, the others
the films most similar to a random film. All lists are loaded into both systems before Qdrant builds its graph, so that it has its extra links for them. Questions are ones no setting was chosen on, asked in turn."""
import sys, os, json, time, numpy as np
D, OUT = sys.argv[1:3]; t0 = time.time(); os.makedirs(OUT, exist_ok=True); g = np.random.default_rng(20261227); unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
V = np.load(D + '/vectors.npy', mmap_mode='r'); H = unit(np.load(D + '/questions.npy').astype('f4')); N = len(V); rm = np.load(D + '/lists.npz')['review_movie'].astype('i8'); S = np.load(os.path.dirname(os.path.realpath(D + '/lists.npz')) + '/movies.npy')
o = np.argsort(rm, kind='stable'); count = np.bincount(rm, minlength=len(S)); start = np.r_[0, np.cumsum(count)]; free = np.setdiff1d(np.arange(len(H)), np.unique(np.load(D + '/asked.npy')[:, 2]).astype(int)); members = {}; rows = []
for first, n, lo, hi in ((10001, 1000, 1e-4, .03), (20001, 10000, 1e-5, .003)):
    for i, share in enumerate(np.exp(g.uniform(np.log(lo), np.log(hi), n))):
        want = max(10, int(share * N)); p = g.permutation(len(S)) if i % 2 == 0 else np.argsort(-(S @ S[g.integers(len(S))]), kind='stable'); c = np.cumsum(count[p]); p = p[:np.searchsorted(c, want) + 1]
        r = np.sort(np.concatenate([o[start[m]:start[m + 1]] for m in p])); q = free[len(rows) % len(free)]; best = np.full(10, -9, 'f4')
        for a in range(0, len(r), 100000): best = -np.sort(-np.r_[best, unit(np.array(V[r[a:a + 100000]], 'f4').astype('f2').astype('f4')) @ H[q]])[:10]
        members[first + i] = r; rows.append((first + i, 0, q, len(r), best[9]))
    print(f'{n} lists, {time.time() - t0:.0f} s', flush=True)
A = np.array(rows, float); np.save(OUT + '/asked.npy', A); np.savez(OUT + '/members.npz', **{str(l): r for l, r in members.items()}); json.dump(dict(set='many', half=True), open(OUT + '/info.json', 'w'))
for f, x in (('vectors.npy', D + '/vectors.npy'), ('questions.npy', D + '/questions.npy')):
    if not os.path.exists(f'{OUT}/{f}'): os.symlink(os.path.realpath(x), f'{OUT}/{f}')
for a, b in ((10001, 20000), (20001, 40000)): s = A[(A[:, 0] >= a) & (A[:, 0] <= b), 3]; print(f'lists {a} on: {len(s)}, {int(s.sum()):,} memberships, median {int(np.median(s))}, largest {int(s.max())}')
