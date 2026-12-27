"""Mean time per question of several systems, on a machine whose speed drifts.   K=<answers> python time_passes.py <data folder> <out.npz> <repeats> SYSTEM ...
One pass is one system answering all questions, a few seconds. Each repeat goes through the systems in a new random order. The first 100 questions of a pass are asked before the clock starts, to refill the
caches after the system before it. Per question the median over the repeats is kept. A fixed piece of work is timed before each pass and saved too: it shows the drift.
UPTO=<rows>: only lists of up to that many rows. ONCE=1: no warm-up on these lists and only the first pass is timed, for lists asked for the first time."""
import sys, os, time, numpy as np
from common import Data, asker
K = int(os.environ.get('K', 10)); D = Data(sys.argv[1], K); out = sys.argv[2]; P = int(sys.argv[3]); S = sys.argv[4:]; Q = D.asked; Q = Q[Q[:, 3] <= float(os.environ.get('UPTO', 'inf'))]; n = len(Q); asks = [asker(s, D) for s in S]; rng = np.random.default_rng(1); once = os.environ.get('ONCE') == '1'
big = rng.random(30_000_000).astype('f4'); at = rng.integers(0, len(big), 1_500_000); sq = big[:160_000].reshape(400, 400)
def probe(): t = time.perf_counter(); big[at].sum(); [(sq * sq).sum() for _ in range(100)]; return (time.perf_counter() - t) * 1e3
if not once:
    for ask in asks:
        t = time.time()
        while time.time() - t < 10: a = Q[rng.integers(n)]; ask(a[0], D.H[int(a[2])])
ms = np.zeros((P, len(S), n), 'f4'); found = np.zeros((len(S), n)); drift = np.zeros((P, len(S))); first = {}; changed = 0
for r in range(P):
    for k in rng.permutation(len(S)):
        drift[r, k] = probe()
        if not once:
            for i in rng.permutation(n)[:100]: asks[k](Q[i][0], D.H[int(Q[i][2])])
        got = {}
        for i in rng.permutation(n): a = Q[i]; q = D.H[int(a[2])]; t = time.perf_counter(); got[i] = asks[k](a[0], q); ms[r, k, i] = (time.perf_counter() - t) * 1e3
        for i, ids in got.items():
            if r == 0: found[k, i] = D.found(ids, Q[i]); first[k, i] = tuple(ids)
            else: changed += first[k, i] != tuple(ids)
for k, s in enumerate(S): assert s != 'exact' or found[k].min() > .999, f'the exact query missed rows: found {found[k].mean():.3f}'
med = np.median(ms, 0); np.savez_compressed(out, ms_passes=ms, probe=drift, asked=Q, systems=np.array(S), ms=np.stack([ms[0], med]), found=np.stack([found, found]))
print(f'{D.name}, {K} answers: {n} questions, {P} passes per system; fixed work {np.median(drift):.1f} ms ({drift.min():.1f} to {drift.max():.1f}); answers that changed between passes: {changed}')
for k, s in enumerate(S): m = ms[:, k].mean(1); print(f'{s:26s} {med[k].mean():7.2f} ms  passes {m.min():6.2f} to {m.max():6.2f}  first pass {m[0]:6.2f}  found {found[k].mean():.3f}  lowest list {min(found[k][Q[:, 0] == l].mean() for l in np.unique(Q[:, 0])):.3f}')
