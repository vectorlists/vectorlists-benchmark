"""Every system asked all questions in short passes, many times over, so that all of them see the same state of the machine.

Why: separate rounds minutes apart gave Qdrant 2.7, 3.7 and 4.5 ms for the same setting (100 answers, arXiv, 25 Dec), and
alternating question by question (paired.py) slowed both systems, because each pushes the other's data out of the caches.
Here one pass is one system answering all questions, 1-3 seconds. Each repeat goes through the systems in a new random
order; the first 100 questions of a pass are asked before the clock starts, to refill the caches after the other system.
A fixed piece of work (random reads and arithmetic) is timed before each pass: it shows how the machine's speed drifts.

    python passes.py <arxiv|reviews> <data folder> <out.npz> <repeats> SYSTEM ...      K, WARM_ASKED, COLL as in paired.py

Saved: ms_passes (repeat, system, question), found (system, question), probe (repeat, system), asked, systems; and ms, found
in the form compare.py reads, where the second entry of ms is the median over the repeats.
"""
import sys, os, time, numpy as np
T, D, out, P = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]); systems = sys.argv[5:]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'paired.py')).read()
keep = sys.argv; sys.argv = ['paired.py', T, D, out] + systems
exec(src[src.index('import sys'):src.index('for k, ask in enumerate(asks):')]); sys.argv = keep; out = keep[3]
big = np.random.default_rng(0).random(30_000_000).astype('f4'); at = np.random.default_rng(1).integers(0, len(big), 1_500_000); sq = big[:160_000].reshape(400, 400)
def probe():
    t = time.perf_counter(); big[at].sum(); [float((sq * sq).sum()) for _ in range(100)]; return (time.perf_counter() - t) * 1e3
rng = np.random.default_rng(1)
for ask in asks:                               # once, before the first pass: caches of both servers filled
    t = time.time()
    while time.time() - t < 10: a = WQ[rng.integers(len(WQ))]; ask(a[0], H[int(a[2])])
nq = len(Q); msp = np.zeros((P, len(systems), nq), 'f4'); fnd = np.zeros((len(systems), nq)); pr = np.zeros((P, len(systems))); first = {}; changed = 0
for rep in range(P):
    for k in rng.permutation(len(systems)):
        pr[rep, k] = probe(); perm = rng.permutation(nq)
        for i in perm[:100]: ask_ = asks[k](Q[i][0], H[int(Q[i][2])])
        got = {}
        for i in rng.permutation(nq):
            a = Q[i]; q = H[int(a[2])]; t = time.perf_counter(); got[i] = asks[k](a[0], q); msp[rep, k, i] = (time.perf_counter() - t) * 1e3
        for i, ids in got.items():
            if rep == 0: X = scored_rows(ids); fnd[k, i] = (X @ H[int(Q[i][2])] >= Q[i][4] - 1e-6).sum() / min(KN, Q[i][3]); first[k, i] = tuple(ids)
            else: changed += first[k, i] != tuple(ids)
med = np.median(msp, 0)
np.savez_compressed(out, ms_passes=msp, probe=pr, asked=Q, systems=np.array(systems), ms=np.stack([msp[0], med]), found=np.stack([fnd, fnd]))
print(f'{T}, {KN} answers: {nq} questions, {P} passes per system; probe {np.median(pr):.1f} ms (lowest {pr.min():.1f}, highest {pr.max():.1f}); answers that changed between passes: {changed}')
for k, s in enumerate(systems):
    m = msp[:, k].mean(1); print(f'{s:42s} {med[k].mean():6.2f} ms  passes {m.min():5.2f}-{m.max():5.2f}  found {fnd[k].mean():.3f}')
