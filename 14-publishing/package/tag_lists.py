"""Lists from YFCC's tags, questions from its public ones.   python tag_lists.py <raw folder: vectors.npy, questions.npy, info.json, labels.npz> <folder>
Writes <folder> (every tag that a row has is a list: tag t is list t + 1), <folder>-tune and <folder>-test (the questions asked). A public question names one tag or two; two mean rows that have both.
The tags are split at random in two halves, and a question is used only when all its tags lie in one half, so no tag asked in the test was asked while tuning. Questions with fewer than 10 rows to return are
left out: the set is cut to fewer rows than the questions were made for. At most 250 questions are drawn per half, number of tags, and range of the number of rows allowed (up to 1%, 1-10%, 10-30%, more).
Column 'inside': at least 5 of the question's 10 nearest rows are allowed."""
import sys, os, json, time, numpy as np
from common import Data, PAIR
RAW, OUT = sys.argv[1:3]; t0 = time.time(); D = Data.__new__(Data); D.folder = OUT; D.info = json.load(open(RAW + '/info.json')); D.half, D.metric = D.info['half'], D.info['metric']
D.V = np.load(RAW + '/vectors.npy', mmap_mode='r'); D.H = np.load(RAW + '/questions.npy').astype('f4'); N, d = D.V.shape; z = np.load(RAW + '/labels.npz'); start, tags, qs, qt = (z[k] for k in ('row_start', 'tags', 'question_start', 'question_tags'))
row = np.repeat(np.arange(N, dtype='i4'), np.diff(start)); o = np.lexsort((row, tags)); tag, first = np.unique(tags[o], return_index=True); D._m = {int(t) + 1: m for t, m in zip(tag, np.split(row[o], first[1:]))}
print(f'{N} rows, {len(D._m)} tags, {len(row)} memberships; {time.time() - t0:.0f} s', flush=True)
def folder(p):
    os.makedirs(p, exist_ok=True); json.dump(D.info, open(p + '/info.json', 'w'))
    for f in ('vectors.npy', 'questions.npy'):
        if not os.path.exists(p + '/' + f): os.symlink(os.path.realpath(RAW + '/' + f), p + '/' + f)
folder(OUT); np.savez(OUT + '/members.npz', **{str(l): m for l, m in D._m.items()})
g = np.random.default_rng(11); half = g.random(int(max(qt.max(), tag.max())) + 1) < .5; edge = np.array((.01, .1, .3)) * N; n_of = lambda l: len(D._m.get(int(l), ()))
for name, seed, want in (('tune', 101, False), ('test', 202, True)):
    g = np.random.default_rng(seed); got = {}
    for q in g.permutation(len(D.H)):
        t = qt[qs[q]:qs[q + 1]]
        if len(t) not in (1, 2) or (half[t] != want).any() or min(n_of(x + 1) for x in t) < 10: continue
        l = int(t[0]) + 1 + (PAIR * (int(t[1]) + 1) if len(t) == 2 else 0); m = D.of(l)
        if len(m) < 10: continue
        k = len(t), int(np.searchsorted(edge, len(m))); got.setdefault(k, [])
        if len(got[k]) < 250: got[k].append((l, q, len(m)))
        if sum(map(len, got.values())) >= 2000: break
    A = np.array([(l, 0, q, n, 0) for k in sorted(got) for l, q, n in got[k]], float); Q = A[:, 2].astype(int); best = np.full((len(A), 10), -np.inf, 'f4'); near = np.zeros((len(A), 10), 'i4')
    for a in range(0, N, 50000):                             # the 10 nearest of all rows, to tell the two kinds of question apart
        s = np.concatenate([best, D.score(D.H[Q], D.rows(np.arange(a, min(N, a + 50000))))], 1); i = np.argpartition(-s, 10, 1)[:, :10]; near = np.where(i < 10, np.take_along_axis(near, np.minimum(i, 9), 1), a + i - 10); best = np.take_along_axis(s, i, 1)
    for i in range(len(A)): m = D.of(A[i, 0]); A[i, 1] = np.isin(near[i], m).sum() >= 5; A[i, 4] = D.exact(m, Q[i:i + 1], 10)[0, 9]
    p = f'{OUT}-{name}'; folder(p); np.save(p + '/asked.npy', A)
    if not os.path.exists(p + '/members.npz'): os.symlink(os.path.realpath(OUT + '/members.npz'), p + '/members.npz')
    for k in sorted(got): r = np.array([a[0] in {x[0] for x in got[k]} for a in A]); print(f'{name}: {k[0]} tag(s), rows allowed {("up to 1%", "1-10%", "10-30%", "over 30%")[k[1]]:8s}  {len(got[k]):4d} questions, {len({x[0] for x in got[k]})} different filters, {int(A[r, 1].sum())} inside')
    print(f'{name}: {len(A)} questions; {time.time() - t0:.0f} s', flush=True)
