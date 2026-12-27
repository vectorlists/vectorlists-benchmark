"""Where a system misses rows: share of the exact ten found, by list size and by whether the question is from inside the list or not, one column per setting.   usage: where.py T DIR RESULT.npz"""
import numpy as np, json, sys
T, D, F = sys.argv[1:4]; V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy'); z = np.load(F); Q, S, I = z['questions'], json.loads(str(z['settings'])), z['ids']; f = np.zeros(I.shape[:2])
for k, q in enumerate(Q):
    u, back = np.unique(I[:, k], return_inverse=True); x = np.array(V[np.maximum(u, 0)]); x = x.astype('f2').astype('f4') if T == 'reviews' else x; x /= np.linalg.norm(x, axis=1, keepdims=True); f[:, k] = (np.where(u >= 0, x @ H[int(q[2])], -9)[back].reshape(I[:, k].shape) >= q[4] - 1e-6).mean(1)
print('settings', S); B = [0, 5000, 10000, 20000, 40000, 80000, 160000, 320000, 2e6]
for a, b in zip(B, B[1:]):
    for side, name in ((1, 'inside'), (0, 'outside')):
        m = (Q[:, 3] > a) & (Q[:, 3] <= b) & (Q[:, 1] == side)
        if m.any(): print(f'{int(a):7d} to {int(b):7d} rows, {name:7s} {m.sum():4d} questions |', ' '.join(f'{f[j, m].mean():.2f}' for j in range(len(S))))
