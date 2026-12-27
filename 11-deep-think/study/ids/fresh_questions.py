"""Questions for the comparison of the four designs.  'bench': the 1,415 development questions.  'fresh': five questions per filter and side that no earlier run used.
Rows: filter, side (1 = the question's own paper passes the filter), question, allowed rows, tenth best allowed score.
usage: fresh_questions.py PREP.py DATADIR SIMDIR OFFLINE.npy OUTPREFIX"""
import sys, hashlib, numpy as np
prep, data, sim, off, prefix = sys.argv[1:6]; src = open(prep).read(); cut = src.index('Q = []') if 'Q = []' in src else src.index('Q=[]')
sys.argv = ['prep', data, '/nonexistent']; exec(src[:cut])          # rebuilds the filters over all rows, held-out ones included
M0 = np.load(sim + '/M.npy', mmap_mode='r'); full = np.array([m for _, _, m in F]); assert (full[:, :n] == M0).all(), 'filters differ from the saved ones'
H = np.load(sim + '/H.npy'); assert np.allclose(H[:50], V[n:n + 50], atol=1e-6); Q0 = np.load(sim + '/Q.npy'); used = set(Q0[:, 2].tolist()); rows = []; B = np.load(off)[:, :5]
for f in range(len(F)):
    for side in (0, 1):
        c = [i for i in np.flatnonzero(full[f, n:] == bool(side)) if int(i) not in used]; rows += [(f, side, int(i)) for i in sorted(c, key=lambda i: hashlib.md5(f'{i}fresh{f}'.encode()).hexdigest())[:5]]
rows = np.array(rows); T = np.empty(len(rows))
for a in range(0, len(rows), 150):
    s = V[:n] @ H[rows[a:a + 150, 2]].T
    for j in range(s.shape[1]): x = s[M0[rows[a + j, 0]], j]; T[a + j] = np.partition(x, len(x) - 10)[len(x) - 10]
np.save(prefix + '-fresh.npy', np.column_stack([rows, M0.sum(1)[rows[:, 0]], T])); np.save(prefix + '-bench.npy', B)
print('bench', len(B), 'fresh', len(rows), 'inside', int(rows[:, 1].sum()), 'distinct papers', len(set(rows[:, 2].tolist())), 'reused from bench', len(set(rows[:, 2].tolist()) & used))
