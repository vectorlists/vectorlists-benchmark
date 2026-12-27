"""Filters, questions and exact answers for MoReVec medium.  Every filter is a rule about MOVIES; the search is over their REVIEWS, so the filter always lives in another table.
Questions are the data set's own 1,000 review questions and 1,000 synopsis questions.  'inside' = the question's own movie passes the filter.
Vectors are rounded to half precision first, as the server stores them.  Also checks this pipeline against the published answers of the seven single-table filters.
usage: questions.py DIR(convert.py's output)      writes DIR/lists.npz, DIR/masks.npy, DIR/asked.npy, DIR/questions.npy"""
import sys, time, hashlib, numpy as np
D = sys.argv[1] + '/'; t0 = time.time(); m = np.load(D + 'movies-attributes.npz'); r = np.load(D + 'reviews-attributes.npz'); pub = np.load(D + 'published.npz')
num = lambda a, c: np.char.lstrip(a, c).astype(int); mid = num(m['mid'], b'm'); rm = num(r['mid'], b'm'); o = np.argsort(mid); mv = o[np.searchsorted(mid[o], rm)]     # mv: movie row of each review
half = lambda x: (lambda y: y / np.linalg.norm(y, axis=1, keepdims=True))(x.astype(np.float16).astype(np.float32))
rng = np.random.default_rng(29); n = len(mid); S = np.load(D + 'movies.npy'); g, y, a, v = m['genre'], m['year'], m['avgrating'], m['num_votes']
def folder(share, c=None): c = rng.integers(n) if c is None else c; s = S @ S[c]; return s >= np.partition(s, n - int(share * n))[n - int(share * n)]
def scattered(share): z = np.zeros(n, bool); z[rng.choice(n, int(share * n), replace=False)] = True; return z
F = [('movie: genre War', g == b'War'), ('movie: genre Sport', g == b'Sport'), ('movie: genre Music', g == b'Music'), ('movie: genre Western', g == b'Western'), ('movie: genre Horror, 1990s', (g == b'Horror') & (y >= 1990) & (y < 2000)),
     ('movie: over 257,000 votes', v >= 257000), ('movie: rating 9 or more', a >= 9), ('movie: before 1950', y < 1950), ('movie: genre Horror', g == b'Horror'), ('movie: genre Crime', g == b'Crime'), ('movie: genre Drama', g == b'Drama'),
     ('movie: 2012 or later', y >= 2012), ('movie: Comedy, Action or Drama', np.isin(g, [b'Comedy', b'Action', b'Drama'])),
     ('access: scattered 0.1%', scattered(.001)), ('access: scattered 1%', scattered(.01)), ('access: scattered 10%', scattered(.1)), ('access: scattered 50%', scattered(.5)),
     ('access: one folder 0.1%', folder(.001)), ('access: one folder 1%', folder(.01)), ('access: one folder 5%', folder(.05)),
     ('access: ten small folders', np.any([folder(.001) for _ in range(10)], 0)), ('access: twenty folders', np.any([folder(.005) for _ in range(20)], 0)), ('access: all but one folder of 5%', ~folder(.05))]
L = np.array([f for _, f in F]); M = L[:, mv]; size = M.sum(1); np.save(D + 'masks.npy', M); np.savez(D + 'lists.npz', names=[x for x, _ in F], movies=L, review_movie=mv.astype(np.int32), movie_key=mid)
own = np.concatenate([mv[num(pub['reviews_own'], b'r')], np.searchsorted(mid[o], num(pub['movies_own'], b'm'))]); own[1000:] = o[own[1000:]]     # movie row each question comes from
asked = np.concatenate([pub['reviews_questions'], pub['movies_questions']]); H = half(asked); np.save(D + 'questions.npy', H); rows = []
for f in range(len(F)):
    for kind in (0, 1):
        for side in (1, 0):
            c = [i for i in range(kind * 1000, kind * 1000 + 1000) if L[f][own[i]] == bool(side)]; rows += [(f, side, i) for i in sorted(c, key=lambda i: hashlib.md5(f'{i} {F[f][0]}'.encode()).hexdigest())[:5]]
rows = np.array(rows); T = np.empty(len(rows)); V = np.load(D + 'reviews.npy', mmap_mode='r'); N = len(V); need = np.unique(rows[:, 2]); at = {q: j for j, q in enumerate(need)}
sc = np.empty((len(need), N), np.float32); chk = np.arange(200); raw = np.empty((len(chk), N), np.float32)
for s in range(0, N, 100000): x = np.array(V[s:s + 100000]); raw[:, s:s + 100000] = asked[chk] @ x.T; sc[:, s:s + 100000] = H[need] @ half(x).T
for j, (f, _, q) in enumerate(rows): x = sc[at[q]][M[f]]; T[j] = np.partition(x, len(x) - 10)[len(x) - 10]
tv = r['total_votes']; bad = 0
for i, p in enumerate(pub['reviews_filters']):
    ok = np.ones(N, bool) if p == b'No_filter' else tv >= float(p.split()[-1])
    for j in chk: x = raw[j][ok]; top = np.sort(np.partition(x, len(x) - 10)[-10:])[::-1]; bad += np.abs(top - pub[f'reviews_score_{i}'][j]).max() > 1e-4
print('published answers checked:', 7 * len(chk), 'filter and question pairs, differing:', int(bad))
np.save(D + 'asked.npy', np.column_stack([rows, size[rows[:, 0]], T])); print(len(rows), 'questions;', round(time.time() - t0), 's')
for f, (x, _) in enumerate(F): k = rows[:, 0] == f; print(f'{x:34s} movies {int(L[f].sum()):6d}  reviews {size[f]:8d} {size[f] / N:8.3%}  inside {int((k & (rows[:, 1] == 1)).sum()):2d} outside {int((k & (rows[:, 1] == 0)).sum()):2d}')
