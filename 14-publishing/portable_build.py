"""What does a build for any processor cost?  The extension of 08-coderuns is compiled for the machine it runs on (-march=native).  A package for others cannot be.
Asks the same questions of the packed runs (100 codes re-checked) with the same source compiled three ways, one session each, order shuffled, and checks that all three return the same ids.
usage: portable_build.py reviews|arxiv DIR FOLDER OUT.npz        FOLDER holds coderuns-x86-64.so, coderuns-x86-64-v3.so, coderuns-native.so and must be readable by the server"""
import sys, time, numpy as np, psycopg
T, D, SO, OUT = sys.argv[1:5]; REV = T == 'reviews'; DIM = 768 if REV else 384; TY = f'halfvec({DIM})' if REV else f'vector({DIM})'; BUILDS = ('x86-64', 'x86-64-v3', 'native')
H = np.load(D + '/questions.npy').astype('f4'); Q = np.load(D + '/asked.npy'); A = np.load(D + '/masks.npy', mmap_mode='r').sum(1); g = np.random.default_rng(5)
Q = Q[np.sort(np.concatenate([g.permutation(np.flatnonzero((Q[:, 0] == f) & (Q[:, 1] == s)))[:4] for f in np.unique(Q[:, 0]) for s in (0, 1)]))]; Q = Q[A[Q[:, 0].astype(int)] <= 300000]      # longer lists go to the graph
C = []
for i, b in enumerate(BUILDS):
    c = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={"more" if REV else "postgres"}', autocommit=True); so = f'{SO}/coderuns-{b}.so'; s = f'portable_{i}'
    c.execute(f'DROP SCHEMA IF EXISTS {s} CASCADE'); c.execute(f'CREATE SCHEMA {s}')
    c.execute(f"CREATE FUNCTION {s}.rabq(real[]) RETURNS bytea AS '{so}' LANGUAGE C IMMUTABLE STRICT PARALLEL SAFE")
    c.execute(f"CREATE FUNCTION {s}.rabtop_sfunc(internal, bytea, bytea, bytea, bytea, int4, bytea, bytea) RETURNS internal AS '{so}' LANGUAGE C"); c.execute(f"CREATE FUNCTION {s}.rabtop_final(internal) RETURNS int4[] AS '{so}' LANGUAGE C")
    c.execute(f'CREATE AGGREGATE {s}.rabtop(bytea, bytea, bytea, bytea, int4, bytea, bytea) (SFUNC = {s}.rabtop_sfunc, STYPE = internal, FINALFUNC = {s}.rabtop_final)')
    for x in ('max_parallel_workers_per_gather = 0', 'jit = off', 'random_page_cost = 1.1', 'plan_cache_mode = force_custom_plan'): c.execute('SET ' + x)
    C.append((c, s))
def ask(b, f, v):
    c, s = C[b]; read = f"SELECT {s}.rabtop(ids, codes, corr, (SELECT {s}.rabq((%(q)s::vector({DIM}) - c)::real[]) FROM centre), 100, NULL::bytea, NULL::bytea) FROM acl_r3 WHERE principal = %(p)s"; a = {'p': int(f), 'q': v}
    t = time.perf_counter(); best = c.execute(read, a).fetchone()[0]; t1 = time.perf_counter(); r = [x[0] for x in c.execute(f'SELECT d.id FROM {T} d WHERE d.id = ANY(({read})::int[]) ORDER BY (d.emb <=> %(q)s::{TY}) + 0 LIMIT 10', a)]; return (t1 - t) * 1e3, (time.perf_counter() - t1) * 1e3, best, r
lit = ['[' + ','.join(f'{x:.7g}' for x in H[int(r[2])]) + ']' for r in Q]; ms = np.zeros((3, len(Q), 2)); same = 0
for k in g.permutation(len(Q))[:40]: [ask(b, Q[k, 0], lit[k]) for b in range(3)]
for k in g.permutation(len(Q)):
    got = {}
    for b in g.permutation(3): ms[b, k, 0], ms[b, k, 1], *got[b] = ask(b, Q[k, 0], lit[k])
    same += got[0] == got[1] == got[2]
for c, s in C: c.execute(f'DROP SCHEMA {s} CASCADE')
n = A[Q[:, 0].astype(int)]; np.savez_compressed(OUT, builds=BUILDS, ms=ms, questions=Q, rows=n); print(f'{T}: {len(Q)} questions on lists of up to 300,000 rows; {same} of {len(Q)} give the same ids in all three builds')
for b, m in enumerate(BUILDS): print(f'  {m:10s} whole question {ms[b, :, 1].mean():5.2f} ms | reading the codes {ms[b, :, 0].mean():5.2f} ms, {ms[b, :, 0].sum() / n.sum() * 1e6:5.1f} ns a row | lists over 50,000 rows: whole question {ms[b, n > 50000, 1].mean():5.2f} ms')
