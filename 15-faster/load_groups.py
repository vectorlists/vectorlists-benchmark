"""Put k-means centres (from groups.py) into the extension's groups format, with sqrt(K) super groups made by k-means over the
centres, and store them as pl2.indexes(name, groups, groups_version).   python load_groups.py <groups.npz> <name> <metric 0|1|2> [cells.csv]

With cells.csv, also writes every row's group (id = row number, as groups.py assigned it) in the stored numbering, for loading
with COPY instead of assigning a million rows again in SQL."""
import sys, struct, numpy as np, psycopg
G, name, metric = sys.argv[1], sys.argv[2], int(sys.argv[3]); CSV = sys.argv[4] if len(sys.argv) > 4 else None
C = np.load(G)['centres'].astype('f4'); K, d = C.shape; S = int(round(K ** .5))
rng = np.random.default_rng(0); sc = C[rng.choice(K, S, replace=False)].copy()
for _ in range(20):
    a = np.argmax(C @ sc.T, 1)
    for s in range(S):
        m = C[a == s]
        sc[s] = m.mean(0) if len(m) else C[rng.integers(K)]
    sc /= np.linalg.norm(sc, axis=1, keepdims=True)
a = np.argmax(C @ sc.T, 1); order = np.argsort(a, kind='stable'); off = np.concatenate([[0], np.cumsum(np.bincount(a, minlength=S))])
blob = struct.pack('<5I', 0x504c4731, K, d, S, metric) + off.astype('<u4').tobytes() + C[order].astype('<f4').tobytes() + sc.astype('<f4').tobytes()
with psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=' + ('postgres' if name.startswith('arxiv') else 'more'), autocommit=True) as c:
    c.execute("DELETE FROM pl2.indexes WHERE name = %s", (name,))
    c.execute("INSERT INTO pl2.indexes VALUES (%s, %s, 1)", (name, blob))
print(f'{name}: {K} groups of {d} dimensions in {S} super groups, sizes {np.bincount(a).min()}..{np.bincount(a).max()}, {len(blob)} bytes')
if CSV:
    inv = np.empty(K, 'i8'); inv[order] = np.arange(K); cell = inv[np.load(G)['cell']]
    np.savetxt(CSV, np.c_[np.arange(len(cell)), cell], fmt='%d', delimiter=',')
    print(f'{CSV}: {len(cell)} rows')
