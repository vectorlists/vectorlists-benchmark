"""Do two builds of the extension give the same answers?  Every question of the data folder, every setting, ids in order.

    python same_answers.py save|check <file.npz> <arxiv|reviews> <data folder> ARM ...     (ARM as in try_pick3.py; K = answers)
"""
import sys, os, numpy as np
MODE, F, T, D = sys.argv[1:5]; my_arms = sys.argv[5:]; HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = ['try_pick3.py', T, D, '/dev/null'] + my_arms
src = open(HERE + '/try_pick3.py').read(); exec(src[src.index('import sys'):src.index('ms = np.zeros')])
out = {}
for j, a in enumerate(my_arms):
    b, r, gp = [int(x) for x in a.split(':')[:3]]; R = np.full((len(A), KN), -1)
    for i, q in enumerate(A):
        cur.execute(SQLS[j], {'p': int(q[0]), 'q': H[int(q[2])], 'r': r, 'b': b, 'g': gp}, prepare=True); x = [v[0] for v in cur.fetchall()]; R[i, :len(x)] = x
    out[a] = R
if MODE == 'save': np.savez(F, **out); print('saved', {a: R.shape for a, R in out.items()})
else:
    z = np.load(F)
    for a, R in out.items(): print(f'{a}: {len(R)} questions, {(R != z[a]).any(1).sum()} with different answers, {sum(set(x) != set(y) for x, y in zip(R, z[a]))} with a different set')
