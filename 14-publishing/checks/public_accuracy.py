"""Does the public extension find as much as the development version did, at the same settings and on the same questions?

The two differ in how the groups were trained (in C, inside PostgreSQL, against faiss-style k-means in Python) and in how
rows are packed. Both answer the same questions; the exact answers' last similarity is stored with each question.

    [K=100] python -I public_accuracy.py <host:port/database> <index> <data folder> <passes result .npz> <out .npz>
"""
import sys, os, time, numpy as np, psycopg
where, index, D, ref, out = sys.argv[1:6]; K = int(os.environ.get('K', 10))
host, rest = where.split(':'); port, db = rest.split('/')
con = psycopg.connect(host=host, port=port, dbname=db, user='postgres', autocommit=True); cur = con.cursor()
z = np.load(ref, allow_pickle=True); Q = z['asked']; X = np.load(D + '/vectors.npy', mmap_mode='r'); H = np.load(D + '/questions.npy').astype('f4'); N = len(X)
H = H / np.linalg.norm(H, axis=1, keepdims=True)
ours = [(k, s) for k, s in enumerate(z['systems']) if str(s).startswith('ours')]
bands = ((0, .01), (.01, .1), (.1, .3), (.3, 2)); share = Q[:, 3] / N
def line(f): return ' '.join(f'{f[(share >= a) & (share < b)].mean():6.3f}' for a, b in bands) + f' {f.mean():6.3f}  lowest list {min(f[Q[:, 0] == l].mean() for l in np.unique(Q[:, 0])):.3f}'
print(f'{len(Q)} questions, {K} answers; share of the exact answers found, by share of the rows in the list\n{"":44s}   0-1%  1-10% 10-30% 30-100%  all')
save = {}
for k, s in ours:
    _, b, pool, _, pick = str(s).split(':')[:5]; margin = float(pick.split('E')[1].rstrip('V'))
    f = np.zeros(len(Q)); ms = np.zeros(len(Q))
    for i, a in enumerate(Q):
        q = '[' + ','.join(map(repr, H[int(a[2])].tolist())) + ']'; t = time.perf_counter()
        ids = [r[0] for r in cur.execute(f'SELECT id FROM vectorlists.{index}_search(%s, %s::vector, {K}, {b}, {pool}, {margin})', (int(a[0]), q), prepare=True).fetchall()]
        ms[i] = (time.perf_counter() - t) * 1e3
        V = np.asarray(X[np.sort(ids)], 'f4'); V = V / np.linalg.norm(V, axis=1, keepdims=True)
        f[i] = (V @ H[int(a[2])] >= a[4] - 1e-6).sum() / min(K, a[3])
    print(f'{str(s):44s} {line(z["found"][-1][k] if z["found"].ndim == 3 else z["found"][k])}   development\n{"":44s} {line(f)}   public', flush=True)
    save[str(s)] = f; save['ms ' + str(s)] = ms
np.savez_compressed(out, asked=Q, **save)
