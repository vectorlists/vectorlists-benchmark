"""Summarise pg_ids_time.npy.  usage: an_ids.py PG_IDS_TIME.npy"""
import sys, numpy as np
A = np.load(sys.argv[1]); n = 1000000
VF = ['ids, all entries, fetch 300', 'ids, all entries, fetch 1000', 'ids, nearest ranges (50k), fetch 300', 'ids, nearest ranges (100k), fetch 1000',
      'stock planner, HNSW ef 40', 'stock planner, HNSW ef 200', 'stock exact join and sort']
VN = ['ids, nearest ranges (50k), fetch 300', 'ids, nearest ranges (100k), fetch 300', 'ids, nearest ranges (200k), fetch 1000', 'HNSW ef 40', 'HNSW ef 100', 'HNSW ef 200', 'HNSW ef 400']
def show(title, k, names):
    if not k.sum(): return
    a = A[k]; print(f'\n{title}: {k.sum()} questions, allowed rows median {int(np.median(a[:, 3]))}')
    print(f'  {"method":42s} {"mean ms":>8s} {"p95 ms":>7s} {"exact":>6s} {"2%":>6s} {"short":>6s}')
    for i, nm in enumerate(names):
        c = 4 + 4 * i; print(f'  {nm:42s} {a[:, c].mean():8.1f} {np.percentile(a[:, c], 95):7.1f} {a[:, c+1].mean():6.3f} {a[:, c+2].mean():6.3f} {int((a[:, c+3] < 10).sum()):6d}')
sel = A[:, 3] / n; filt = A[:, 0] >= 0
for side, sn in ((0, 'outside'), (1, 'inside')):
    for lo, hi in ((0, .02), (.02, .12), (.12, .3), (.3, 1.01)): show(f'{sn}, allowed share {lo:.0%} to {hi:.0%}', filt & (A[:, 1] == side) & (sel >= lo) & (sel < hi), VF)
show('all filtered questions', filt, VF)
show('no filter', ~filt, VN)
