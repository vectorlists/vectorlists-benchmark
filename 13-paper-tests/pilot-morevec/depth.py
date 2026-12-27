"""How far down the UNFILTERED ranking the tenth allowed row sits: the number of rows, allowed or not, that are closer to the question.  This is what an index that knows nothing about the filter has to read.
usage: depth.py LABEL VECTORS.npy ASKED.npy QUESTIONS.npy OUT.npy [half]        ASKED rows: filter, inside, question, allowed rows, tenth best allowed score"""
import sys, numpy as np
lab, VF, QF, HF, OUT = sys.argv[1:6]; HALF = len(sys.argv) > 6; V = np.load(VF, mmap_mode='r'); Q = np.load(QF); H = np.load(HF); N = len(V); need = np.unique(Q[:, 2]).astype(int); at = {q: j for j, q in enumerate(need)}; ix = np.array([at[int(q)] for q in Q[:, 2]]); n = np.zeros(len(Q), np.int64)
for s in range(0, N, 50000):
    x = np.array(V[s:s + 50000], np.float32)
    if HALF: x = x.astype(np.float16).astype(np.float32); x /= np.linalg.norm(x, axis=1, keepdims=True)
    S = H[need].astype(np.float32) @ x.T
    for a in range(0, len(Q), 200): n[a:a + 200] += (S[ix[a:a + 200]] > Q[a:a + 200, 4, None] + 1e-6).sum(1)
np.save(OUT, n); sh = Q[:, 3] / N; chance = 10 / sh
print(f'== {lab}: {len(Q)} questions. Rows closer than the tenth allowed row: median (90th percentile) | how many times deeper than if allowed rows were spread evenly, median')
for w, m in (('inside', Q[:, 1] == 1), ('outside', Q[:, 1] == 0)): print(f'{w:8s} ' + ' | '.join(f'{b}: {np.median(n[k]):.0f} ({np.percentile(n[k], 90):.0f}), {np.median(n[k] / chance[k]):.1f}x' for b, lo, hi in (('under 2%', 0, .02), ('2 to 12%', .02, .12), ('over 12%', .12, 1.01)) for k in [m & (sh >= lo) & (sh < hi)] if k.any()))
print(f'questions deeper than 20,000 rows, where the usual scan limit ends: {(n > 20000).mean():.1%} of all, {(n[Q[:, 1] == 0] > 20000).mean():.1%} of those outside')
