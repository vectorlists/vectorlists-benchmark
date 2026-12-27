"""The K-th exact similarity of every question, for scenario C (more answers per question): a new data folder whose
asked.npy holds it in column 4 (and links to everything else), scored as ../13-paper-tests/round-one/score.py does
(the reviews at half precision, unit rows).

    python exact_k.py <arxiv|reviews> <data folder> <K> <out folder>
"""
import sys, os, numpy as np
T, D, K, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]; os.makedirs(OUT, exist_ok=True)
V = np.load(D + '/vectors.npy', mmap_mode='r'); M = np.load(D + '/masks.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); A = np.load(D + '/asked.npy')
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12); A2 = A.copy()
for l in np.unique(A[:, 0]).astype(int):
    mem = np.flatnonzero(np.asarray(M[l])); r = np.flatnonzero(A[:, 0] == l); best = np.full((len(r), K), -9.0, 'f4')
    for a in range(0, len(mem), 100000):
        X = np.array(V[mem[a:a + 100000]], 'f4'); X = unit(X.astype('f2').astype('f4') if T == 'reviews' else X)
        best = -np.sort(-np.concatenate([best, H[A[r, 2].astype(int)] @ X.T], 1), 1)[:, :K]
    A2[r, 4] = best[:, min(K, len(mem)) - 1]
    if T == 'arxiv': assert np.allclose(best[:, min(10, len(mem)) - 1], A[r, 4], atol=1e-5), 'the 10th does not match asked.npy'
for f in os.listdir(D):
    if f != 'asked.npy' and not os.path.exists(OUT + '/' + f): os.symlink(os.path.realpath(D + '/' + f), OUT + '/' + f)
np.save(OUT + '/asked.npy', A2); print(f'{len(A2)} questions: the {K}-th exact similarity written to {OUT}/asked.npy')
