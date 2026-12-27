"""Throughput under load: C client processes ask questions at once, for S seconds, of one system.

Questions: the same 574 as paired.py (per=10, seed 3), each client in its own random order. Every answer is scored
(share of the exact ten). Reports questions per second over all clients, latency percentiles and the mean found.
Each client is a separate process with its own connection. 5 s of unscored warm-up per client, then all start together.

    python load.py <arxiv|reviews> <data folder> <out.npz> <clients> <seconds> SYSTEM
    SYSTEM as in paired.py: qdrant:EF  or  ours:BUDGET:RERANK:GAP:PICK:CHECK
"""
import sys, os, time, numpy as np, multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__))
def worker(i, T, D, spec, secs, q, bar):
    os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1'
    sys.argv = ['paired.py', T, D, '/tmp/unused.npz', spec]
    src = open(os.path.join(HERE, 'paired.py')).read()
    g = {'__name__': 'worker', '__file__': os.path.join(HERE, 'paired.py')}
    exec(src[:src.index('rng = np.random.default_rng(1)')], g)        # set-up and asker() only
    ask = g['asks'][0]; Q = g['Q']; H = g['H']; scored_rows = g['scored_rows']
    rng = np.random.default_rng(100 + i); t_end = time.time() + 5
    while time.time() < t_end: a = Q[rng.integers(len(Q))]; ask(a[0], H[int(a[2])])
    bar.wait()                                                         # all clients start the scored part together
    lat, fo, which = [], [], []; t0 = time.time()
    while time.time() - t0 < secs:
        j = rng.integers(len(Q)); a = Q[j]; h = H[int(a[2])]
        t = time.perf_counter(); ids = ask(a[0], h); lat.append((time.perf_counter() - t) * 1e3)
        X = scored_rows(ids); fo.append((X @ h >= a[4] - 1e-6).sum() / min(g['KN'], a[3])); which.append(j)
    q.put(('done', i, np.array(lat), np.array(fo), np.array(which), time.time() - t0))
if __name__ == '__main__':
    T, D, out, C, S, spec = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), float(sys.argv[5]), sys.argv[6]
    assert out.endswith('.npz')
    q = mp.Queue(); bar = mp.Barrier(C); ps = [mp.Process(target=worker, args=(i, T, D, spec, S, q, bar)) for i in range(C)]
    for p in ps: p.start()
    res = []
    while len(res) < C:
        m = q.get()
        if m[0] == 'done': res.append(m)
    for p in ps: p.join()
    lat = np.concatenate([r[2] for r in res]); fo = np.concatenate([r[3] for r in res]); which = np.concatenate([r[4] for r in res])
    secs = np.mean([r[5] for r in res]); qps = len(lat) / secs
    np.savez(out, spec=spec, clients=C, seconds=secs, ms=lat, found=fo, which=which)
    print(f'{spec:30s} clients {C:2d}: {qps:7.1f} questions/s | ms p50 {np.percentile(lat, 50):5.2f} p95 {np.percentile(lat, 95):5.2f} p99 {np.percentile(lat, 99):5.2f} | found {fo.mean():.3f} ({len(lat)} answers)', flush=True)
