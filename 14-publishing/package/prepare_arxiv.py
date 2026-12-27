"""The arXiv set from its public archive to a prepared folder: one million rows, 4,000 questions kept out of them, and the 29 development lists.
    curl -LO https://storage.googleapis.com/ann-filtered-benchmark/datasets/arxiv.tar.gz        4.3 GB, SHA-256 a3b074b259017205f7d5459be78329c9762576bc606a7c811593af73a7e7cb45
    mkdir raw && tar -xzf arxiv.tar.gz -C raw
    python -I prepare_arxiv.py raw data/arxiv-development
Writes vectors.npy, questions.npy, masks.npy (list x row), asked.npy (list, inside, question, size, score of the 10th), filters.json, and attributes.csv (id, first category, date as seconds)."""
import sys, os, json, hashlib, time, numpy as np
src, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True); n = 1000000; t0 = time.time()
X = np.load(src + '/vectors.npy', mmap_mode='r'); N, d = X.shape; pick = np.random.default_rng(11).permutation(N)[:n + 4000]; where = np.full(N, -1); where[pick] = np.arange(len(pick))
o = np.argsort(pick); V = np.empty((len(pick), d), 'f4'); V[o] = X[pick[o]]; V /= np.linalg.norm(V, axis=1, keepdims=True); np.save(out + '/vectors.npy', V[:n]); np.save(out + '/questions.npy', V[n:])
if not os.path.exists(src + '/payloads.jsonl'): sys.exit('no payloads.jsonl: only the vectors and questions were written')
labs = [None] * len(pick); ts = np.zeros(len(pick), 'i8')
for i, l in enumerate(open(src + '/payloads.jsonl')):
    j = where[i]
    if j < 0: continue
    p = json.loads(l); labs[j] = p.get('labels') or p['categories'].split(); ts[j] = int(p.get('update_date_ts') or np.datetime64(p['update_date']).astype('datetime64[s]').astype(int))
cat = np.array([L[0] for L in labs]); arch = np.array([c.split('.')[0] for c in cat]); print('read', round(time.time() - t0), 's', flush=True)
with open(out + '/attributes.csv', 'w') as w: w.writelines(f'{i},{cat[i]},{ts[i]}\n' for i in range(n))
md5 = lambda s: hashlib.md5(s.encode()).hexdigest(); cats = sorted(set(cat[:n])); tsb = np.sort(ts[:n]); pct = lambda p: tsb[int(np.ceil(p * n)) - 1]
F = [('category', f"cat = '{x}'", cat == x) for x in ('math.AG', 'hep-th', 'cs.LG', 'cs.CL', 'econ.EM', 'cs.DB', 'astro-ph.GA')] + [('archive', f"archive = '{x}'", arch == x) for x in ('math', 'cs', 'physics', 'stat', 'q-bio')]
F += [('label', f"labels @> '{{{x}}}'", np.array([x in L for L in labs])) for x in ('stat.ML', 'cs.AI', 'math-ph')]
F += [('folders', f'cat = ANY({m} random categories, salt {s})', np.isin(cat, sorted(cats, key=lambda c: md5(c + s))[:m])) for m, s in ((5, 'a'), (15, 'b'), (40, 'c'), (70, 'd'), (100, 'e'), (140, 'f'))]
F += [('date', f'ts >= {pct(p)} (percentile {p})', ts >= pct(p)) for p in (.99, .9, .7, .5, .2)] + [('folder+date', f"archive = '{a}' AND ts >= {pct(.7)}", (arch == a) & (ts >= pct(.7))) for a in ('cs', 'math', 'cond-mat')]
M = np.array([m[:n] for *_, m in F]); names = [s + ':' + md5(p)[:6] for s, p, _ in F]; rows = []
for f, (_, _, m) in enumerate(F):
    for inside, ok in ((1, m[n:]), (0, ~m[n:])):            # 25 questions about something on the list, 25 about something else
        c = sorted(np.flatnonzero(ok), key=lambda i: md5(str(i) + names[f]))[:25]; x = V[n + np.array(c)] @ V[np.flatnonzero(M[f])].T; rows += [(f, inside, i, M[f].sum(), k) for i, k in zip(c, np.partition(x, x.shape[1] - 10, 1)[:, x.shape[1] - 10])]
np.save(out + '/masks.npy', M); np.save(out + '/asked.npy', np.array(rows, float)); json.dump(dict(names=names, preds=[p for _, p, _ in F], shapes=[s for s, _, _ in F]), open(out + '/filters.json', 'w'))
print(len(F), 'lists,', len(rows), 'questions,', round(time.time() - t0), 's')
