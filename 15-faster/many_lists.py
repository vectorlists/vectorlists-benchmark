"""Many made-up permission lists over the reviews, each asked once (scenario O of ../13-paper-tests/README.md).

A list is a set of whole movies (all of a movie's reviews), like the made-up lists of the pilot. Half the lists take
movies at random ("scattered"); half take movies whose reviews sit in neighbouring groups ("folder": movies whose most
common stored group lies in one window of the group numbering, which load_groups.py orders by super group). Sizes are
log-uniform between two shares of the reviews. Each list gets one question (a random one of the reviews' questions) and
its exact ten (half-precision unit rows, as ../13-paper-tests/round-one/score.py).

    python many_lists.py <reviews data folder> <cells.csv> <lists> <min share> <max share> <first list number> <seed> <out folder>

Writes to the out folder: asked.npy (list, side 0, question, size, tenth similarity), members.npz (one array per list),
acl.csv (list, review id) for Postgres, and links to the vectors and questions.
"""
import sys, os, time, numpy as np
D, CELLS, L, LO, HI, FIRST, SEED, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7]), sys.argv[8]
t0 = time.time(); os.makedirs(OUT, exist_ok=True); g = np.random.default_rng(SEED)
V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); N = len(V)
z = np.load(D + '/lists.npz'); rm = z['review_movie'].astype('i8'); NM = int(rm.max()) + 1
cell = np.loadtxt(CELLS, delimiter=',', dtype='i8'); grp = np.empty(N, 'i8'); grp[cell[:, 0]] = cell[:, 1]
o = np.argsort(rm, kind='stable'); starts = np.r_[0, np.flatnonzero(np.diff(rm[o])) + 1]; movies = rm[o][starts]
size = np.zeros(NM, 'i8'); size[movies] = np.diff(np.r_[starts, N])
main = np.zeros(NM, 'i8')                                   # each movie's most common stored group
for s, e, m in zip(starts, np.r_[starts[1:], N], movies):
    v, c = np.unique(grp[o[s:e]], return_counts=True); main[m] = v[np.argmax(c)]
by_main = movies[np.argsort(main[movies], kind='stable')]
print(f'{len(movies)} movies, {N} reviews; movie groups {time.time() - t0:.0f} s', flush=True)
reviews_of = lambda ms: np.sort(np.concatenate([o[starts[np.searchsorted(movies, m)]:starts[np.searchsorted(movies, m)] + size[m]] for m in ms]))
shares = np.exp(g.uniform(np.log(LO), np.log(HI), L)); members = []; kinds = []
for i, sh in enumerate(shares):
    want = max(1, int(sh * N))
    if i % 2 == 0:                                          # scattered movies
        p = g.permutation(movies); k = np.searchsorted(np.cumsum(size[p]), want) + 1; ms = p[:k]
    else:                                                   # a folder: a window of neighbouring movies
        a = g.integers(len(by_main)); k = np.searchsorted(np.cumsum(size[np.roll(by_main, -a)]), want) + 1; ms = np.roll(by_main, -a)[:k]
    members.append(reviews_of(ms)); kinds.append(i % 2)
qi = g.integers(len(H), size=L); asked = np.zeros((L, 5)); unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
for i, m in enumerate(members):
    best = np.full(10, -9.0, 'f4')
    for a in range(0, len(m), 100000):
        X = unit(np.array(V[m[a:a + 100000]], 'f4').astype('f2').astype('f4')); best = -np.sort(-np.r_[best, X @ H[qi[i]]])[:10]
    asked[i] = (FIRST + i, 0, qi[i], len(m), best[min(9, len(m) - 1)])
    if i % 200 == 0: print(i, f'{time.time() - t0:.0f} s', flush=True)
np.save(OUT + '/asked.npy', asked); np.savez(OUT + '/members.npz', **{str(FIRST + i): m for i, m in enumerate(members)}, kinds=np.array(kinds))
with open(OUT + '/acl.csv', 'w') as f:
    for i, m in enumerate(members): f.write(''.join(f'{FIRST + i},{x}\n' for x in m))
for f in ('vectors.npy', 'questions.npy', 'lists.npz'):
    if not os.path.exists(OUT + '/' + f): os.symlink(os.path.realpath(D + '/' + f), OUT + '/' + f)
tot = sum(len(m) for m in members); sz = asked[:, 3] / N
print(f'{L} lists, {tot} memberships ({tot / N:.2f} per review); share min {sz.min():.5f} median {np.median(sz):.5f} max {sz.max():.4f}; {time.time() - t0:.0f} s')
