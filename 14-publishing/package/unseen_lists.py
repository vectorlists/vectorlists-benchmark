"""The held-out test: new lists and questions that no setting was chosen on.   Written 25 Dec 2026, before any of it was asked.

Rows are the same as in development. Lists are new: other categories, date windows, genres and years than the development
lists, and made-up permission lists with other seeds. Questions are only those never used in the development sets.

A question counts as inside a list when at least 5 of its 10 nearest rows in the whole table are on the list, and as outside
when none is. (The development sets went by the question's own label; labels of the arXiv question rows are not kept.)
Per list: up to 10 inside, up to 10 outside, then others at random up to 20 (inside if 5 or more are on it, else outside).

    python unseen_lists.py arxiv <data folder> <attributes.csv: id,cat,ts> <out folder>
    python unseen_lists.py reviews <data folder> <movies-attributes.npz> <out folder>

A fifth argument, the folder of a first draw, makes a second one: other lists, other random numbers, and no question that the
development sets or the first draw used. It has more lists of under 1% of the rows, because the first draw had only four on arXiv
and they showed a fault. The first draw became a second check set (results/final/README.md); the second one is the final test.

Writes a data folder as common.py describes, and names.txt.
"""
import sys, os, json, time, numpy as np
T, D, ATTR, OUT = sys.argv[1:5]; t0 = time.time(); os.makedirs(OUT, exist_ok=True); first = sys.argv[5] if len(sys.argv) > 5 else None; g = np.random.default_rng(20261226 if first else 20261225)
V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); N = len(V); used = np.unique(np.load(D + '/asked.npy')[:, 2]).astype(int); FIRST = 6000 if first else 5000
if first: used = np.union1d(used, np.load(first + '/asked.npy')[:, 2].astype(int))
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12); H = unit(H)
def block(a, b): x = unit(np.array(V[a:b], 'f4')); return unit(x.astype('f2').astype('f4')) if T == 'reviews' else x
free = np.setdiff1d(np.arange(len(H)), used); print(f'{T}: {len(free)} of {len(H)} questions never used before', flush=True); F = []
if T == 'arxiv':
    a = np.loadtxt(ATTR, delimiter=',', dtype=str); o = np.argsort(a[:, 0].astype(int)); cat = a[o, 1]; ts = a[o, 2].astype('i8'); assert len(cat) == N
    arch = np.array([c.split('.')[0] for c in cat]); q = lambda p: np.quantile(ts, p); cats = np.unique(cat)
    seeds = np.array(V[np.sort(g.choice(N, 400, replace=False))], 'f4'); seeds = unit(seeds); seeds = seeds[g.permutation(400)]; at = [0]
    def folder(share):                                      # the rows most similar to a random row
        s = np.concatenate([block(i, i + 100000) @ seeds[at[0]] for i in range(0, N, 100000)]); at[0] += 1; k = int(share * N); return s >= np.partition(s, N - k)[N - k]
    scattered = lambda share: g.random(N) < share
    some = lambda n: np.isin(cat, g.choice(cats, n, replace=False))
    F = [(f'category {c}', cat == c) for c in ('quant-ph', 'cs.CV', 'math.CO', 'cond-mat.mtrl-sci', 'gr-qc', 'q-bio.NC')] + [(f'archive {c}', arch == c) for c in ('cond-mat', 'astro-ph', 'eess')]
    F += [(f'updated between the {int(100 * p)}th and {int(100 * r)}th percentile', (ts >= q(p)) & (ts < q(r))) for p, r in ((.05, .058), (.3, .36), (.5, .72), (.1, .55), (.02, .9))]
    F += [(f'{n} random categories', some(n)) for n in (4, 12, 30, 55, 90, 120)]
    if first: F = [(f'category {c}', cat == c) for c in ('hep-ph', 'cs.IT', 'math.AP', 'physics.optics', 'stat.ME', 'math.LO', 'cs.SE', 'nucl-ex')] + [(f'archive {c}', arch == c) for c in ('nlin', 'econ', 'q-fin')] + [(f'updated between the {100 * p:g}th and {100 * r:g}th percentile', (ts >= q(p)) & (ts < q(r))) for p, r in ((.4, .404), (.7, .73), (.15, .35), (.45, .95), (.08, .93))] + [(f'{n} random categories', some(n)) for n in (2, 7, 20, 45, 75, 130)]
else:
    z = np.load(D + '/lists.npz'); rm = z['review_movie'].astype('i8'); m = np.load(ATTR); y, r, v, ge = m['year'], m['avgrating'], m['num_votes'], m['genre']; n = len(y); S = np.load(os.path.dirname(os.path.realpath(D + '/lists.npz')) + '/movies.npy')
    by_movie = lambda x: x[rm]
    def folder(share): s = S @ S[g.integers(n)]; k = int(share * n); return by_movie(s >= np.partition(s, n - k)[n - k])
    scattered = lambda share: by_movie(g.random(n) < share)
    F = [(f'genre {c.decode()}', by_movie(ge == c)) for c in (b'Comedy', b'Action', b'Documentary', b'Romance', b'Thriller', b'Sci-Fi', b'Fantasy', b'Animation')]
    F += [(f'years {a} to {b}', by_movie((y >= a) & (y <= b))) for a, b in ((1950, 1964), (1970, 1979), (1985, 1994), (1998, 2016))]
    F += [('rating below 4', by_movie(r < 4)), ('rating 6 to 8', by_movie((r >= 6) & (r < 8))), ('between 20,000 and 100,000 votes', by_movie((v >= 20000) & (v < 100000)))]
    if first: F = [(f'genre {c.decode()}', by_movie(ge == c)) for c in (b'Drama', b'Crime', b'Adventure', b'Biography', b'Mystery', b'Family', b'Reality-TV', b'Short')] + [(f'years {a} to {b}', by_movie((y >= a) & (y <= b))) for a, b in ((1930, 1949), (1965, 1969), (1980, 1984), (1990, 2003), (1960, 2012))] + [('rating 5 to 5.9', by_movie((r >= 5) & (r < 5.9))), ('rating above 7', by_movie(r > 7)), ('under 5,000 votes', by_movie(v < 5000))]
F += [(f'access: scattered {100 * s:g}%', scattered(s)) for s in (.002, .02, .2, .6)]
F += [(f'access: one folder {100 * s:g}%', folder(s)) for s in (.004, .03, .15)]
F += [('access: eight folders of 0.5%', np.any([folder(.005) for _ in range(8)], 0)), ('access: fifteen folders of 2%', np.any([folder(.02) for _ in range(15)], 0)), ('access: twelve folders of 5%', np.any([folder(.05) for _ in range(12)], 0)),
      ('access: three folders of 1% and 1% scattered', np.any([folder(.01) for _ in range(3)], 0) | scattered(.01)), ('access: all but two folders of 10%', ~(folder(.1) | folder(.1)))]
if first:                                                   # the same kinds of access list as the first draw, other sizes, and more short ones
    F = F[:-12] + [(f'access: scattered {100 * s:g}%', scattered(s)) for s in (.001, .004, .008, .05, .35)] + [(f'access: one folder {100 * s:g}%', folder(s)) for s in (.002, .006, .009, .06, .25)]
    F += [('access: six folders of 0.1%', np.any([folder(.001) for _ in range(6)], 0)), ('access: ten folders of 1%', np.any([folder(.01) for _ in range(10)], 0)), ('access: ten folders of 3%', np.any([folder(.03) for _ in range(10)], 0)),
          ('access: fifteen folders of 6%', np.any([folder(.06) for _ in range(15)], 0)), ('access: two folders of 2% and 3% scattered', np.any([folder(.02) for _ in range(2)], 0) | scattered(.03)), ('access: all but three folders of 5%', ~np.any([folder(.05) for _ in range(3)], 0))]
M = np.array([f for _, f in F]); keep = M.sum(1) >= 200; F = [f for f, k in zip(F, keep) if k]; M = M[keep]; size = M.sum(1); print(f'{len(M)} lists, {size.sum()} memberships; {time.time() - t0:.0f} s', flush=True)
best = np.full((len(free), 10), -9, 'f4'); near = np.zeros((len(free), 10), 'i8')
for i in range(0, N, 50000):
    s = H[free] @ block(i, i + 50000).T; c = np.argpartition(-s, 10, 1)[:, :10]; b = np.concatenate([best, np.take_along_axis(s, c, 1)], 1); nn = np.concatenate([near, c + i], 1); k = np.argsort(-b, 1)[:, :10]; best = np.take_along_axis(b, k, 1); near = np.take_along_axis(nn, k, 1)
rows = []
for f in range(len(M)):
    on = M[f][near].sum(1); p = g.permutation(len(free)); ins = p[on[p] >= 5][:10]; out = p[on[p] == 0][:10]; rest = p[~np.isin(p, np.r_[ins, out])][:20 - len(ins) - len(out)]
    rows += [(f, int(on[j] >= 5), free[j]) for j in np.r_[ins, out, rest]]
rows = np.array(rows); need = np.unique(rows[:, 2]); pos = {q: j for j, q in enumerate(need)}; tenth = np.full((len(rows), 10), -9, 'f4')
for i in range(0, N, 50000):
    s = H[need] @ block(i, i + 50000).T
    for j, (f, _, q) in enumerate(rows): x = s[pos[q]][M[f, i:i + 50000]]; tenth[j] = -np.sort(-np.r_[tenth[j], x])[:10]
asked = np.column_stack([rows[:, 0] + FIRST, rows[:, 1], rows[:, 2], size[rows[:, 0]], tenth[:, 9]]).astype(float); np.save(OUT + '/asked.npy', asked)
np.savez(OUT + '/members.npz', kinds=np.zeros(len(M)), **{str(f + FIRST): np.flatnonzero(M[f]) for f in range(len(M))})
json.dump(dict(set=T, half=T == 'reviews'), open(OUT + '/info.json', 'w'))
for x in ('vectors.npy', 'questions.npy'):
    if os.path.exists(D + '/' + x) and not os.path.exists(OUT + '/' + x): os.symlink(os.path.realpath(D + '/' + x), OUT + '/' + x)
with open(OUT + '/names.txt', 'w') as w:
    for f, (name, _) in enumerate(F): k = rows[:, 0] == f; line = f'{f + FIRST}  {name:52s} {size[f]:8d} rows {size[f] / N:8.3%}  inside {int(rows[k, 1].sum()):2d} outside {int((1 - rows[k, 1]).sum()):2d}'; print(line); w.write(line + '\n')
b = np.histogram(size / N, [0, .01, .1, .3, 1.01])[0]; print(f'lists per band (0-1, 1-10, 10-30, 30-100%): {b}; {len(asked)} questions, {len(need)} different; {time.time() - t0:.0f} s')
