# Ours: the SQL as timed (one row per answer, unnest) against one array per question.
import sys, os, time, numpy as np
for K in (10, 100):
    os.environ['K'] = str(K)
    arm = '16000:300:16:fAE3:c:arxiv16ks' if K == 10 else '32000:1000:16:fAE3:c:arxiv16ks'
    sys.argv = ['x', 'arxiv', '$WORK/r1/arxiv' + ('-k100' if K == 100 else ''), '/dev/null', arm]
    src = open('<repository>/15-faster/try_pick3.py').read(); g = {}; exec(src[src.index('import sys'):src.index('ms = np.zeros')], g)
    A, H, cur, sql = g['A'], g['H'], g['cur'], g['SQLS'][0]
    arr = sql.replace('SELECT unnest(s.ids) FROM', 'SELECT s.ids FROM', 1); assert arr != sql
    b, r, gp = int(arm.split(':')[0]), int(arm.split(':')[1]), int(arm.split(':')[2])
    qs = A[A[:, 3] < 10000][:60]
    for name, s in (('rows', sql), ('array', arr), ('rows', sql), ('array', arr)):
        for a in qs[:5]: cur.execute(s, {'p': int(a[0]), 'q': H[int(a[2])], 'r': r, 'b': b, 'g': gp}, prepare=True).fetchall()
        t = time.perf_counter()
        for a in qs: cur.execute(s, {'p': int(a[0]), 'q': H[int(a[2])], 'r': r, 'b': b, 'g': gp}, prepare=True).fetchall()
        print(f'K {K:3d}: ours, {name:5s} {(time.perf_counter() - t) * 1e3 / len(qs):.2f} ms per question (lists under 1%)')
