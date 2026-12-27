"""The arXiv question list of round one: filter, kind, question, size of the filter, and the true tenth-best score inside it.   usage: arxiv_asked.py SIMDIR OUT.npy      SIMDIR is the output of 11-deep-think/study/prep.py"""
import sys, numpy as np
S, OUT = sys.argv[1:3]; V = np.load(S + '/V.npy'); M = np.load(S + '/M.npy', mmap_mode='r'); Q = np.load(S + '/Q.npy'); H = np.load(S + '/H.npy').astype(np.float32); V = V.astype(np.float32); size = M.sum(1); T = np.empty(len(Q))
for f in np.unique(Q[:, 0]):
    k = np.flatnonzero(Q[:, 0] == f); x = H[Q[k, 2]] @ V[np.flatnonzero(M[f])].T; T[k] = np.partition(x, x.shape[1] - 10, 1)[:, x.shape[1] - 10]
np.save(OUT, np.column_stack([Q.astype(float), size[Q[:, 0]], T])); print(len(Q), 'questions')
