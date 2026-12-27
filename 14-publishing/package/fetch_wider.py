"""The five other sets, from their public addresses to raw folders (vectors.npy, questions.npy, info.json; labels.npz where rows have real labels).
python -I fetch_wider.py glove|t2i|hnm|dbpedia|yfcc <download folder> <raw folder> [rows, for yfcc and dbpedia]
Downloads are read as plain arrays; nothing in them is run. Sizes and SHA-256 sums are printed for the download log."""
import sys, os, json, hashlib, subprocess, numpy as np
S, DL, RAW = sys.argv[1:4]; os.makedirs(DL, exist_ok=True); os.makedirs(RAW, exist_ok=True)
def get(url, name=None):
    p = DL + '/' + (name or url.split('/')[-1])
    if not os.path.exists(p): subprocess.run(['curl', '-sSfL', '--retry', '4', '-C', '-', '-o', p + '.part', url], check=True); os.rename(p + '.part', p)
    h = hashlib.sha256()
    with open(p, 'rb') as f: [h.update(b) for b in iter(lambda: f.read(1 << 24), b'')]
    print(f'{url}  {os.path.getsize(p)} bytes  SHA-256 {h.hexdigest()}', flush=True); return p
def done(V, H, metric, half=False, **labels):
    np.save(RAW + '/vectors.npy', V); np.save(RAW + '/questions.npy', H); json.dump(dict(set=S, half=half, metric=metric), open(RAW + '/info.json', 'w')); print(S, 'rows', V.shape, 'questions', H.shape, metric)
    if labels: np.savez(RAW + '/labels.npz', **labels)
if S == 'glove':
    import h5py; f = h5py.File(get('http://ann-benchmarks.com/glove-100-angular.hdf5'), 'r'); done(f['train'][:].astype('f4'), f['test'][:].astype('f4'), 'cosine')
elif S == 't2i':
    u = 'https://storage.yandexcloud.net/yandex-research/ann-datasets/T2I/'; rd = lambda p: (lambda n, d: np.fromfile(p, 'f4', offset=8, count=int(n) * int(d)).reshape(n, d))(*np.fromfile(p, 'u4', 2))
    done(rd(get(u + 'base.1M.fbin')), rd(get(u + 'query.public.100K.fbin'))[:10000], 'ip')
elif S == 'yfcc':
    n = int(sys.argv[4]); u = 'https://dl.fbaipublicfiles.com/billion-scale-ann-benchmarks/yfcc100M/'
    def rd(p, k=None): r, d = np.fromfile(p, 'u4', 2); return np.fromfile(p, 'u1', offset=8, count=int(k or r) * int(d)).reshape(-1, d)
    def tags(p): r, c, nnz = np.fromfile(p, 'i8', 3); ptr = np.fromfile(p, 'i8', offset=24, count=r + 1); return ptr, np.fromfile(p, 'i4', offset=24 + 8 * (r + 1), count=nnz)
    V = rd(get(u + 'base.10M.u8bin'), n).astype('f4'); ptr, ind = tags(get(u + 'base.metadata.10M.spmat')); q = rd(get(u + 'query.public.100K.u8bin')).astype('f4'); qp, qi = tags(get(u + 'query.metadata.public.100K.spmat'))
    done(V, q, 'l2', True, row_start=ptr[:n + 1], tags=ind[:ptr[n]], question_start=qp, question_tags=qi)
elif S == 'dbpedia':
    import pyarrow.parquet as pq; u = 'https://huggingface.co/api/datasets/KShivendu/dbpedia-entities-openai-1M/parquet/default/train/'; ALL = 1000000; n = int(sys.argv[4]) if len(sys.argv) > 4 else ALL - 10000
    g = np.random.default_rng(7).permutation(ALL); pick = np.sort(g[:n + 10000]); ask = np.isin(pick, g[:10000]); X = np.lib.format.open_memmap(RAW + '/all.npy', 'w+', 'f2', (len(pick), 1536)); a = 0; i = 0          # 10,000 rows at random become questions, n others the table
    while a < ALL:                                         # one file at a time, so that the disk never holds the whole set twice
        p = get(u + f'{i}.parquet', f'dbpedia-{i}.parquet'); t = pq.ParquetFile(p); col = [c for c in t.schema_arrow.names if 'openai' in c or 'embedding' in c][0]
        for b in t.iter_batches(5000, columns=[col]):
            x = np.asarray(b.column(0).flatten(), 'f4').reshape(len(b), -1); lo, hi = np.searchsorted(pick, (a, a + len(x))); X[lo:hi] = x[pick[lo:hi] - a]; a += len(x)
        os.remove(p); i += 1
    assert a == ALL and np.abs(np.linalg.norm(X[::1000].astype('f4'), axis=1) - 1).max() < .01, 'not the set this was written for'
    done(np.array(X[~ask]), np.array(X[ask]).astype('f4'), 'cosine', True); os.remove(RAW + '/all.npy')
elif S == 'hnm':
    import tarfile, io; t = tarfile.open(get('https://storage.googleapis.com/ann-filtered-benchmark/datasets/hnm.tgz')); names = {os.path.basename(m.name): m for m in t if m.isfile()}; print({k: v.size for k, v in names.items()})
    V = np.load(io.BytesIO(t.extractfile(names['vectors.npy']).read()), allow_pickle=False).astype('f4'); lab = [json.loads(l) for l in t.extractfile(names['payloads.jsonl'])]; print('first label line:', lab[0])
    q = np.sort(np.random.default_rng(7).permutation(len(V))[:5000]); keep = np.ones(len(V), bool); keep[q] = False; done(V[keep], V[q], 'cosine', True, labels=np.array([json.dumps(x) for x, k in zip(lab, keep) if k]))
