"""Rebuild the arXiv (or reviews) collection of the running Qdrant with the options its documentation gives for speed with
everything in memory, and wait until it is green.  Run it on a copy of the storage folder: the original stays as it was.

    python qdrant_tuned.py <collection> <segments: 0 = its default> <none|int8|turbo4|turbo8>
"""
import sys, os, time, json, urllib.request
os.environ['no_proxy'] = os.environ['NO_PROXY'] = '127.0.0.1'
T, seg, q = sys.argv[1], int(sys.argv[2]), sys.argv[3]; U = 'http://127.0.0.1:6333/collections/' + T
def call(method, body=None):
    r = urllib.request.Request(U, method=method, data=json.dumps(body).encode() if body else None, headers={'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=600))['result']
Q = {'none': 'Disabled', 'int8': {'scalar': {'type': 'int8', 'quantile': .99, 'memory': 'pinned'}},
     'turbo4': {'turbo': {'bits': 'bits4', 'memory': 'pinned'}}, 'turbo8': {'turbo': {'bits': 'bits8', 'memory': 'pinned'}}}[q]
body = {'quantization_config': Q}
if seg: body['optimizers_config'] = {'default_segment_number': seg, 'max_segment_size': 100_000_000}   # in kB: no limit in practice
t0 = time.time(); print('change', json.dumps(body), call('PATCH', body), flush=True); time.sleep(10); ok = 0
while ok < 4:                                  # green four times in a row: it can pause between two merges
    r = call('GET'); ok = ok + 1 if r['status'] == 'green' and str(r['optimizer_status']) == 'ok' else 0; time.sleep(5)
print(f"green after {time.time() - t0:.0f} s: {r['segments_count']} segments, {r['points_count']} points, {r['indexed_vectors_count']} indexed")
print(json.dumps({k: r['config'][k] for k in ('optimizer_config', 'quantization_config')}))
