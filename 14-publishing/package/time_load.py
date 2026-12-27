"""Questions per second with several clients.   python time_load.py <data folder> <out folder> <seconds> <clients,clients,...> SYSTEM ...
Every client is a process with its own connection and its own random order. 5 s of warm-up, then all start together. Every answer is scored."""
import sys, os, time, numpy as np, multiprocessing as mp
from common import Data, asker
def client(i, folder, spec, secs, box, gate):
    D = Data(folder); ask = asker(spec, D); Q = D.asked; g = np.random.default_rng(100 + i); t = time.time() + 5
    while time.time() < t: a = Q[g.integers(len(Q))]; ask(a[0], D.H[int(a[2])])
    gate.wait(); got = []; t0 = time.time()
    while time.time() - t0 < secs: j = g.integers(len(Q)); a = Q[j]; q = D.H[int(a[2])]; t = time.perf_counter(); ids = ask(a[0], q); got.append(((time.perf_counter() - t) * 1e3, D.found(ids, a), j))
    box.put((np.array(got), time.time() - t0))
if __name__ == '__main__':
    folder, out, secs, clients, S = sys.argv[1], sys.argv[2], float(sys.argv[3]), [int(c) for c in sys.argv[4].split(',')], sys.argv[5:]; os.makedirs(out, exist_ok=True)
    for C in clients:
        for s in S:
            box = mp.Queue(); gate = mp.Barrier(C); P = [mp.Process(target=client, args=(i, folder, s, secs, box, gate)) for i in range(C)]; [p.start() for p in P]; R = [box.get() for _ in P]; [p.join() for p in P]
            x = np.concatenate([r[0] for r in R]); t = np.mean([r[1] for r in R]); np.savez(f'{out}/{s.replace(":", "-")}-c{C}.npz', spec=s, clients=C, seconds=t, ms=x[:, 0], found=x[:, 1], which=x[:, 2].astype(int))
            print(f'{s:26s} {C:2d} clients {len(x) / t:8.1f} questions/s  median {np.median(x[:, 0]):6.2f} ms  95th {np.percentile(x[:, 0], 95):6.2f}  99th {np.percentile(x[:, 0], 99):6.2f}  found {x[:, 1].mean():.3f}', flush=True)
