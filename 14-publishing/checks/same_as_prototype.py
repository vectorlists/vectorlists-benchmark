"""Does the new extension give the prototype's answers, at the prototype's speed?

Asks every tuning question of round one twice in one session: once with the prototype's statement
(08-coderuns, the statement round one timed) and once with the new extension's search function.
Compares the candidates the two keep, the ten rows they return, and the time each takes.

    python same_as_prototype.py arxiv|reviews <folder with questions.npy and asked.npy> <rerank> <out.npz> [parent]
"""
import sys, time, numpy as np, psycopg

data, folder, rerank, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
PARENT = len(sys.argv) > 5 and sys.argv[5] == 'parent'      # codes kept once per movie, the user's movies looked up live
REV = data == 'reviews'
T, DB, VT = ('reviews', 'more', 'halfvec(768)') if REV else ('arxiv', 'postgres', 'vector(384)')
LIVE = ('EXISTS (SELECT 1 FROM lists x WHERE x.principal = %(p)s AND x.movie = d.movie)' if REV
        else 'EXISTS (SELECT 1 FROM acl_int x WHERE x.principal = %(p)s AND x.doc_id = d.id)')
TOP = f"rabtop(ids, codes, corr, (SELECT rabq((%(q)s::vector({768 if REV else 384}) - c)::real[]) FROM centre), {rerank}, NULL::bytea, NULL::bytea)"
if PARENT:
    OLD_CAND = f'SELECT {TOP}::int[] FROM lists l JOIN movie_r3 m ON m.pmovie = l.movie WHERE l.principal = %(p)s'
    OLD = f'SELECT d.id FROM {T} d WHERE d.id = ANY(({OLD_CAND})::int[]) ORDER BY (d.emb <=> %(q)s::{VT}) + 0 LIMIT 10'
    KEYS = 'ARRAY(SELECT movie FROM lists WHERE principal = %(p)s)'
    NEW_CAND = f'SELECT vectorlists.reviews_movie_candidates({KEYS}, %(q)s::{VT}, {rerank})'
    NEW = f'SELECT id FROM vectorlists.reviews_movie_search({KEYS}, %(q)s::{VT}, 10, {rerank})'
else:
    OLD_CAND = f'SELECT {TOP}::int[] FROM acl_r3 WHERE principal = %(p)s'
    OLD = f'SELECT d.id FROM {T} d WHERE d.id = ANY(({OLD_CAND})::int[]) AND {LIVE} ORDER BY (d.emb <=> %(q)s::{VT}) + 0 LIMIT 10'
    NEW_CAND = f'SELECT vectorlists.{T}_acl_candidates(ARRAY[%(p)s::int], %(q)s::{VT}, {rerank})'
    NEW = f'SELECT id FROM vectorlists.{T}_acl_search(ARRAY[%(p)s::int], %(q)s::{VT}, 10, {rerank})'

asked = np.load(folder + '/asked.npy'); Q = np.load(folder + '/questions.npy')
con = psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={DB}', autocommit=True)
cur = con.cursor()
for s in ("max_parallel_workers_per_gather = 0", "jit = off", "work_mem = '64MB'", "random_page_cost = 1.1",
          "plan_cache_mode = force_custom_plan", "paradedb.enable_custom_scan = off"):
    cur.execute('SET ' + s)

def ask(sql, a):
    arg = {'p': int(a[0]), 'q': '[' + ','.join(f'{x:.7g}' for x in Q[int(a[2])]) + ']'}
    t = time.perf_counter(); cur.execute(sql, arg, prepare=True); rows = cur.fetchall(); ms = (time.perf_counter() - t) * 1e3
    return rows, ms

for a in asked[:30]:
    for sql in (OLD, NEW, OLD_CAND, NEW_CAND): ask(sql, a)
n = len(asked); ms = np.zeros((n, 2)); same10 = np.zeros(n, bool); overlap = np.zeros(n); kept = np.zeros((n, 2), int)
for i, a in enumerate(asked):
    order = (OLD, NEW) if i % 2 == 0 else (NEW, OLD)            # alternate which goes first
    got = {}
    for sql in order: got[sql], ms[i, int(sql is NEW)] = ask(sql, a)
    same10[i] = [r[0] for r in got[OLD]] == [r[0] for r in got[NEW]]
    co, cn = set(ask(OLD_CAND, a)[0][0][0] or []), set(ask(NEW_CAND, a)[0][0][0] or [])
    kept[i] = len(co), len(cn); overlap[i] = len(co & cn) / max(1, len(co))
np.savez(out, ms=ms, same10=same10, overlap=overlap, kept=kept, asked=asked)
print(f'{data}{", codes once per parent" if PARENT else ""}, rerank {rerank}, {n} questions')
print(f'  same ten rows in the same order: {same10.sum()} of {n}')
print(f'  candidates shared: {overlap.mean():.4f} on average, all shared on {np.mean(overlap == 1):.3f} of the questions')
print(f'  average time: prototype {ms[:, 0].mean():.2f} ms, new extension {ms[:, 1].mean():.2f} ms (median {np.median(ms[:, 0]):.2f} and {np.median(ms[:, 1]):.2f})')
