"""One recipe of made-up permission lists and questions for any set.   python made_up_lists.py <raw folder: vectors.npy, questions.npy, info.json> <out folder> <tune|test|test2>
Lists: rows at random; one folder (the rows most similar to a random row); several folders; all but one folder; from 0.1% to 80% of the rows, two lists of each kind and size.
Lists for 'test' are numbered from 1001, so both halves can be loaded together (join_lists.py). 'tune' and 'test' use different random numbers and different halves of the questions, so nothing tuned has seen a test list or question.
'test2' is a second, fresh test: new lists, numbered from 2001, and questions of the test half that 'test' never drew from.
A question is inside when at least 5 of its 10 nearest rows of the whole table are on the list, outside when none is; per list up to 10 of each, then others up to 20."""
import sys, os, json, time, numpy as np
from common import Data
RAW, OUT, HALF = sys.argv[1:4]; t0 = time.time(); os.makedirs(OUT, exist_ok=True); g = np.random.default_rng(dict(tune=101, test=202, test2=303)[HALF]); D = Data.__new__(Data); D.info = json.load(open(RAW + '/info.json'))
D.half, D.metric = D.info['half'], D.info.get('metric', 'cosine'); D.V = np.load(RAW + '/vectors.npy', mmap_mode='r'); H = np.load(RAW + '/questions.npy').astype('f4'); D.H = H / np.maximum(np.linalg.norm(H, axis=1, keepdims=True), 1e-12) if D.metric == 'cosine' else H
N, nq = len(D.V), len(H); half = np.arange(nq)[(np.arange(nq) % 2) == (HALF != 'tune')]; drawn = np.random.default_rng(202).choice(half, min(2000, len(half)), replace=False); free = np.setdiff1d(half, drawn) if HALF == 'test2' else half; free = np.sort(g.choice(free, min(2000, len(free)), replace=False)); STEP = 50000
def scores(q): return np.concatenate([D.score(q, D.rows(np.arange(a, min(N, a + STEP)))) for a in range(0, N, STEP)], 1)
want = [('random', s, 1) for s in (.001, .01, .1, .5)] + [('one folder', s, 1) for s in (.001, .01, .05, .2)] + [('ten folders', s, 10) for s in (.01, .1, .3, .6)] + [('all but one folder', .2, 1)]; F = []
heads = [(kind, share, n) for kind, share, n in want for _ in range(2)]; need = sum(n for k, _, n in heads if k != 'random'); seeds = np.sort(g.choice(N, need, replace=False)); order = g.permutation(need); S = D.rows(seeds)
angle = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
def alike(q): return np.concatenate([angle(q) @ angle(D.rows(np.arange(a, min(N, a + STEP)))).T for a in range(0, N, STEP)], 1)      # folders go by angle, whatever the distance of the search: by inner product a folder would only gather long vectors
used = 0
for kind, share, n in heads:
    if kind == 'random': F.append((f'{kind} {share:.1%}', g.random(N) < share)); continue
    on = np.zeros(N, bool); s = alike(S[order[used:used + n]]); used += n; k = max(200, int(share * N / n)); [on.__setitem__(np.argpartition(-x, k)[:k], True) for x in s]; F.append((f'{kind} {share:.1%}', ~on if kind == 'all but one folder' else on))
first = dict(tune=1, test=1001, test2=2001)[HALF]; members = {i + first: np.flatnonzero(m) for i, (_, m) in enumerate(F)}; print(f'{len(F)} lists, {sum(map(len, members.values()))} memberships; {time.time() - t0:.0f} s', flush=True)
near = np.empty((len(free), 10), int)
for a in range(0, len(free), 250): near[a:a + 250] = np.argpartition(-scores(D.H[free[a:a + 250]]), 10, 1)[:, :10]
A = []
for l, r in members.items():
    on = F[l - first][1][near].sum(1); p = g.permutation(len(free)); ins = p[on[p] >= 5][:10]; out = p[on[p] == 0][:10]; rest = p[~np.isin(p, np.r_[ins, out])][:20 - len(ins) - len(out)]; q = np.r_[ins, out, rest]
    t = D.exact(r, free[q], 10)[:, 9]; A += [(l, on[j] >= 5, free[j], len(r), x) for j, x in zip(q, t)]
np.save(OUT + '/asked.npy', np.array(A, float)); np.savez(OUT + '/members.npz', **{str(l): r for l, r in members.items()}); json.dump(D.info, open(OUT + '/info.json', 'w'))
for f in ('vectors.npy', 'questions.npy'):
    if not os.path.exists(OUT + '/' + f): os.symlink(os.path.realpath(RAW + '/' + f), OUT + '/' + f)
A = np.array(A, float)
with open(OUT + '/names.txt', 'w') as w:
    for l, r in members.items(): k = A[:, 0] == l; line = f'{l:3d}  {F[l - first][0]:26s} {len(r):8d} rows {len(r) / N:7.2%}  inside {int(A[k, 1].sum()):2d} other {int((1 - A[k, 1]).sum()):2d}'; print(line); w.write(line + '\n')
print(f'{len(A)} questions; {time.time() - t0:.0f} s')
