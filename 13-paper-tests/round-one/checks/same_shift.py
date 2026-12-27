"""The faster arithmetic for the shifted question in run.py against the original in 11-deep-think/study/lib.py, on 40 questions.   usage: same_shift.py reviews|arxiv DIR"""
import sys, os, time, numpy as np; UP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T, D = sys.argv[1:3]; src = open(UP + '/run.py').read(); sys.path.insert(0, UP + '/../../11-deep-think/study'); from lib import Steer
import os; from statistics import NormalDist
REV = T == 'reviews'; DIM = 768 if REV else 384; H = np.load(D + '/questions.npy').astype(np.float32); Q = np.load(D + '/asked.npy'); M = np.load(D + '/masks.npy', mmap_mode='r'); N = M.shape[1]; A = M.sum(1)
a = src.index('nd = NormalDist()'); b = src.index('def shift('); t = time.time(); exec(src[a:b]); mu, cov = moments(); print(T, 'moments', round(time.time() - t), 's'); bad = 0; ts = []
for r in Q[np.random.default_rng(2).permutation(len(Q))[:40]]:
    f, q = int(r[0]), H[int(r[2])].astype('f8'); steer(f, q); t = time.perf_counter(); d, u = steer(f, q); ts.append(time.perf_counter() - t); s = Steer(mu[f], cov[f], mu[-1], cov[-1], int(A[f]), N); u0 = s.pick(q); u0 = u0 / np.linalg.norm(u0); d0 = s.cost(q, q); bad += not (np.allclose(u, u0, atol=1e-6) and np.isclose(d, d0, rtol=1e-4))
print(T, '40 questions, different from the original:', bad, '| ms a question', round(np.median(ts) * 1e3, 2))
