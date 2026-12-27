"""Lists from a set's real labels.   python real_lists.py <raw folder: vectors.npy, questions.npy, info.json, labels.npz> <out folder> <tune|test> [least rows per list, default 100]
For labels stored as one JSON object per row (H&M's product attributes): every value of every attribute held by enough rows is a list. Values are split at random between tuning and test, so that both get every size of list;
lists for 'test' are numbered from 100001. Questions as in made_up_lists.py: inside when at least 5 of its 10 nearest rows are on the list, outside when none is, and the two halves of the questions are kept apart.
At most 30 lists per range of size (up to 1%, 1-10%, 10-30%, more) are asked, 20 questions each; all lists are loaded."""
import sys, os, json, time, numpy as np
from common import Data
RAW, OUT, HALF = sys.argv[1:4]; LEAST = int(sys.argv[4]) if len(sys.argv) > 4 else 100; t0 = time.time(); os.makedirs(OUT, exist_ok=True); D = Data.__new__(Data); D.info = json.load(open(RAW + '/info.json')); D.half, D.metric = D.info['half'], D.info.get('metric', 'cosine')
D.V = np.load(RAW + '/vectors.npy', mmap_mode='r'); H = np.load(RAW + '/questions.npy').astype('f4'); D.H = H / np.maximum(np.linalg.norm(H, axis=1, keepdims=True), 1e-12) if D.metric == 'cosine' else H; N, nq = len(D.V), len(H)
rows = [json.loads(str(x)) for x in np.load(RAW + '/labels.npz')['labels']]; by = {}
for i, r in enumerate(rows):
    for k, v in r.items():
        for x in (v if isinstance(v, list) else [v]):
            if isinstance(x, (str, int, bool)): by.setdefault((k, str(x)), []).append(i)
names = sorted(k for k, m in by.items() if LEAST <= len(m) < N); seen = set(); keep = []
for k in names:                                        # two attributes often name the same rows twice; one of them is enough
    h = hash(np.array(by[k], 'i4').tobytes())
    if h not in seen: seen.add(h); keep.append(k)
order = np.random.default_rng(11).permutation(len(keep)); size = np.array([len(by[k]) for k in keep]); order = order[np.argsort([int(np.searchsorted((.01 * N, .1 * N, .3 * N), size[i])) for i in order], kind='stable')]; mine = np.sort(order[(HALF == 'test')::2]); g = np.random.default_rng(dict(tune=101, test=202)[HALF])
first = dict(tune=1, test=100001)[HALF]; members = {first + n: np.array(by[keep[i]]) for n, i in enumerate(mine)}; label = {first + n: keep[i] for n, i in enumerate(mine)}
free = np.arange(nq)[(np.arange(nq) % 2) == (HALF == 'test')]; free = np.sort(g.choice(free, min(2000, len(free)), replace=False)); STEP = 20000
near = np.concatenate([np.argpartition(-np.concatenate([D.score(D.H[free[a:a + 250]], D.rows(np.arange(b, min(N, b + STEP)))) for b in range(0, N, STEP)], 1), 10, 1)[:, :10] for a in range(0, len(free), 250)])
band = {l: int(np.searchsorted((.01 * N, .1 * N, .3 * N), len(m))) for l, m in members.items()}; asked = [l for b in range(4) for l in sorted(g.permutation([l for l in members if band[l] == b])[:30])]; A = []; lines = []
for l in asked:
    r = members[l]; on = np.isin(near, r).sum(1); p = g.permutation(len(free)); ins = p[on[p] >= 5][:10]; out = p[on[p] == 0][:10]; rest = p[~np.isin(p, np.r_[ins, out])][:20 - len(ins) - len(out)]; q = np.r_[ins, out, rest].astype(int); t = D.exact(r, free[q], 10)[:, 9]
    A += [(l, on[j] >= 5, free[j], len(r), x) for j, x in zip(q, t)]; lines.append(f'{l:6d}  {label[l][0] + " = " + label[l][1]:60.60s} {len(r):8d} rows {len(r) / N:7.2%}  inside {int((on[q] >= 5).sum()):2d} other {int((on[q] < 5).sum()):2d}')
A = np.array(A, float); np.save(OUT + '/asked.npy', A); np.savez(OUT + '/members.npz', **{str(l): r for l, r in members.items()}); json.dump(D.info, open(OUT + '/info.json', 'w')); open(OUT + '/names.txt', 'w').write('\n'.join(lines) + '\n'); print('\n'.join(lines))
for f in ('vectors.npy', 'questions.npy'):
    if not os.path.exists(OUT + '/' + f): os.symlink(os.path.realpath(RAW + '/' + f), OUT + '/' + f)
print(f'{len(members)} lists, {sum(map(len, members.values()))} memberships; {len(asked)} lists asked, {len(A)} questions; {time.time() - t0:.0f} s')
