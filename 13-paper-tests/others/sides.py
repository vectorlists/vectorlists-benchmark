"""Share of the exact ten found, and questions with fewer than ten answers, for questions from inside and from outside the list, at one named setting per system.  Lists between 1% and 30% of the rows.
usage: sides.py T DIR RUNS 'NAME=SETTING' ...            SETTING as JSON, or - for the system's best by accuracy"""
import sys, glob, json, numpy as np
T, D, RUNS = sys.argv[1:4]; V = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); Z = {str(z['system']): z for z in (np.load(f) for f in glob.glob(RUNS + '/*.npz'))}
print(f'{T:8s} {"system":22s} {"setting":28s} inside: found, short of n | outside: found, short of n')
for a in sys.argv[4:]:
    n, want = a.split('='); z = Z[n]; Q = z['questions']; S = json.loads(str(z['settings'])); j = S.index(json.loads(want)); I = z['ids'][j]; u, back = np.unique(I, return_inverse=True); X = np.array(V[np.maximum(u, 0)], 'f4'); X = X.astype('f2').astype('f4') if T == 'reviews' else X; X /= np.linalg.norm(X, axis=1, keepdims=True)
    ok = (np.einsum('kld,kd->kl', X[back.reshape(I.shape)], H[Q[:, 2].astype(int)]) >= Q[:, 4][:, None] - 1e-6) & (I >= 0); f = ok.sum(1) / 10; short = (I < 0).any(1); m = (Q[:, 3] >= .01 * len(V)) & (Q[:, 3] < .3 * len(V))
    print(f'{"":8s} {n:22s} {want:28s} ' + ' | '.join(f'{f[m & (Q[:, 1] == s)].mean():.3f}, {short[m & (Q[:, 1] == s)].sum():3d} of {(m & (Q[:, 1] == s)).sum()}' for s in (1, 0)))
