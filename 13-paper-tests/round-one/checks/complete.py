"""Is every design and setting of round one in the committed raw rows, with every question answered?   usage: complete.py"""
import json, glob, os, numpy as np
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'; G = json.load(open(R + 'grid.json')); bad = 0; files = 0; rows = 0
for t in ('reviews', 'arxiv'):
    for p in [f'grid-{t}', f'final-{t}-1', f'final-{t}-2'] + (['finer-reviews'] if t == 'reviews' else []):
        F = {}
        for f in glob.glob(f'{R}results/{p}/*.npz'):
            z = np.load(f); F[str(z['system'])] = z; files += 1; ms, ids = z['ms'], z['ids']; st = json.loads(str(z['settings'])); rows += int((~np.isnan(ms)).sum())
            done = (~np.isnan(ms)).sum(1); none = ((ids >= 0).sum(2) == 0) & ~np.isnan(ms)
            if len(set(done.tolist())) != 1 or none.any() or len(st) != len(ms) or np.isnan(z['proc']).any(): print('  look at', p, str(z['system']), 'questions timed per setting', sorted(set(done.tolist())), 'answers with no row', int(none.sum())); bad += 1
        want = set(G); miss = want - set(F)
        if p.startswith('grid'):
            for k in want & set(F):
                a = [list(x) for x in G[k]]; b = [list(x) for x in json.loads(str(F[k]['settings']))]
                if a != b: print('  settings differ', p, k); bad += 1
        elif p.startswith('final'):
            C = json.load(open(f'{R}results/chosen-{t}.json'))
            for k in F:
                w = [list(C[k]['average'])] + ([list(C[k]['every filter'])] if C[k]['every filter'] != C[k]['average'] else []); b = [list(x) for x in json.loads(str(F[k]['settings']))]
                if w != b: print('  settings differ', p, k, w, b); bad += 1
        q = {len(z['questions']) for z in F.values()}; print(f'{p:18s} {len(F):2d} designs, questions {sorted(q)}, not there: {sorted(miss) if not p.startswith("finer") else "(extra depths of one design)"}')
print(files, 'files,', rows, 'timed answers;', bad, 'to look at')
