"""The same comparison list by list (20 questions each, so noisy): how many single lists fall below 1x.   python final_lists.py <results folder>"""
import sys, os, numpy as np
from final_groups import ratio, N
R = sys.argv[1]; PICK = dict(ten=dict(arxiv='lists:16000:300:3', reviews='lists:48000:400:3'), hundred=dict(arxiv='lists:48000:1500:2.5', reviews='lists:64000:1500:2.5'), changed=dict(arxiv='lists:16000:300:3', reviews='lists:48000:400:3'))
for name in PICK:
    for T in N:
        if not os.path.exists(f'{R}/{T}/{name}.npz'): continue
        z = np.load(f'{R}/{T}/{name}.npz'); S = [str(s) for s in z['systems']]; ms, fo, A = z['ms'][1], z['found'][1], z['asked']; q = [(ms[i], fo[i]) for i, s in enumerate(S) if s.startswith('qdrant')]; k = S.index(PICK[name][T]); out = []
        for l in np.unique(A[:, 0]): m = A[:, 0] == l; g, r = ratio(q, ms[k], fo[k], m); out.append((r, g, int(l), int(A[m][0, 3]), fo[k][m].mean()))
        out.sort(); print(f'{T}, {name}, {PICK[name][T]}: {sum(r < 1 for r, *_ in out)} of {len(out)} lists below 1x, {sum(r < 1.5 for r, *_ in out)} below 1.5x; lowest:', '; '.join(f'{g.strip()}{r:.2f} (list {l}, {n:,} rows, found {f:.2f})' for r, g, l, n, f in out[:3]))
