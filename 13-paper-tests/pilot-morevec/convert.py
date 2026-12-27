"""MoReVec medium from HDF5 to arrays: vectors as float32, attributes and published questions as npz.  Four processes, each writes its own rows.   usage: convert.py HDF5DIR OUTDIR"""
import sys, os, time, numpy as np, h5py
from multiprocessing import Pool
B, O = sys.argv[1:3]
def part(a):
    t, n, d, lo, hi, step = a; f = h5py.File(f'{B}/datasets/{t}_dataset_0.hdf5', 'r')[f'train_{t[0]}vector']; m = np.lib.format.open_memmap(f'{O}/{t}.npy', mode='r+')
    for s in range(lo, hi, step): m[s:min(s + step, hi)] = f[s:min(s + step, hi)]
    m.flush()
if __name__ == '__main__':
    t0 = time.time()
    for t in ('movies', 'reviews'):
        f = h5py.File(f'{B}/datasets/{t}_dataset_0.hdf5', 'r'); v = f[f'train_{t[0]}vector']; n, d = v.shape; step = v.chunks[0]; np.lib.format.open_memmap(f'{O}/{t}.npy', mode='w+', dtype=np.float32, shape=(n, d)).flush()
        cuts = [min(n, step * int(np.ceil(n / step) * i / 8)) for i in range(8)] + [n]
        with Pool(4) as p: p.map(part, [(t, n, d, cuts[i], cuts[i + 1], step) for i in range(8)], chunksize=1)
        np.savez(f'{O}/{t}-attributes.npz', **{k[6:]: (f[k][:].astype('S') if f[k].dtype == object else f[k][:]) for k in f if f[k].ndim == 1 and k != 'train_title'}); print(t, n, d, round(time.time() - t0), 's', flush=True)
    q = {}
    for t, key in (('movies', 'mid'), ('reviews', 'rid')):
        g = h5py.File(f'{B}/filters/{t}_filters_0.hdf5', 'r'); q[t + '_filters'] = np.array(g['filters'][:].astype('S')); q[t + '_selectivities'] = g['selectivities'][:]
        for i in range(7):
            h = h5py.File(f'{B}/queries/queries_flex_{t}_sim_0_{i}.hdf5', 'r')
            if i == 0: q[t + '_questions'] = h['test'][:].astype(np.float32); q[t + '_own'] = h[key][:].astype('S')
            else: assert np.allclose(h['test'][:5], q[t + '_questions'][:5], atol=1e-6) and (h[key][:].astype('S') == q[t + '_own']).all()
            q[f'{t}_near_{i}'] = h[key + 's'][:, :10].astype('S'); q[f'{t}_score_{i}'] = h['distances'][:, :10]
    np.savez(f'{O}/published.npz', **q); print('done', round(time.time() - t0), 's')
