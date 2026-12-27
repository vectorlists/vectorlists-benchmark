"""How tight are the public extension's groups next to the development version's?  Mean cosine between a row and its centre,
on 40,000 rows: as assigned, and with the truly nearest centre; and the same for the second group's choice.

    python -I group_quality.py <host:port/database> <index> <vectors.npy> <development groups .npz>
"""
import sys, struct, numpy as np, psycopg
where, index, vec, dev = sys.argv[1:5]; host, rest = where.split(':'); port, db = rest.split('/')
cur = psycopg.connect(host=host, port=port, dbname=db, user='postgres').cursor()
raw, k, d = cur.execute('SELECT centres, groups, dims FROM vectorlists.indexes WHERE name = %s', (index,)).fetchone()
s = struct.unpack('<5i', raw[:20])[3]; at = 20 + 4 * (s + 1); C = np.frombuffer(raw, '<f4', k * d, at).reshape(k, d)
X = np.load(vec, mmap_mode='r'); g = np.random.default_rng(8); rows = np.sort(g.choice(len(X), 40000, replace=False)); V = np.array(X[rows], 'f4'); V /= np.linalg.norm(V, axis=1, keepdims=True)
cur.execute(f'SELECT id, grp, grp2 FROM vectorlists.{index}_codes WHERE id = ANY(%s)', (rows.tolist(),)); got = {r[0]: r[1:] for r in cur.fetchall()}
g1 = np.array([got[int(r)][0] for r in rows]); second = np.array([got[int(r)][1] if got[int(r)][1] is not None else -1 for r in rows])
z = np.load(dev); Cd = z['centres'].astype('f4'); gd = z['cell'][rows]
def best(C):
    a = np.zeros(len(V), 'i8')
    for i in range(0, len(V), 2000): a[i:i + 2000] = (V[i:i + 2000] @ C.T).argmax(1)
    return a
cos = lambda C, a: (V * C[a]).sum(1)
b, bd = best(C), best(Cd)
print(f'public:      {k} groups, unit centres {np.allclose(np.linalg.norm(C, axis=1), 1, atol=1e-3)}; row to its centre {cos(C, g1).mean():.4f}, to the truly nearest {cos(C, b).mean():.4f}; assigned to the nearest: {(g1 == b).mean():.3f}')
print(f'development: {len(Cd)} groups; row to its centre {cos(Cd, gd).mean():.4f}, to the truly nearest {cos(Cd, bd).mean():.4f}; assigned to the nearest: {(gd == bd).mean():.3f}')
print(f'rows with a second group: public {(second >= 0).mean():.3f}; second equals first: {(second == g1).mean():.4f}')
n = np.bincount(g1, minlength=k); nd = np.bincount(gd, minlength=len(Cd)); print(f'share of rows in the largest 1% of groups: public {np.sort(n)[-k // 100:].sum() / n.sum():.3f}, development {np.sort(nd)[-len(Cd) // 100:].sum() / nd.sum():.3f}')
# the second group's quality: SOAR loss of the choice made, against the best among all others
def loss(C, a1, a2):
    r = V - C[a1]; p = V - C[a2]; return (p * p).sum(1) + (r * p).sum(1) ** 2 / np.maximum((r * r).sum(1), 1e-9)
has = second >= 0
if has.any():
    V = V[has][:8000]; a1 = g1[has][:8000]; mine = loss(C, a1, second[has][:8000]); ex = np.zeros(len(V))
    for i in range(0, len(V), 500):
        r = V[i:i+500] - C[a1[i:i+500]]; rn = (r * r).sum(1); sc = V[i:i+500] @ C.T; cn = (C * C).sum(1)
        rp = (V[i:i+500] ** 2).sum(1)[:, None] - 2 * sc + cn[None]; ip = (r * V[i:i+500]).sum(1)[:, None] - r @ C.T; l = rp + ip ** 2 / np.maximum(rn, 1e-9)[:, None]
        l[np.arange(len(r)), a1[i:i+500]] = 9; ex[i:i+500] = l.min(1)
    print(f'second group: loss of the choice made {mine.mean():.4f}, best among all groups {ex.mean():.4f}')
