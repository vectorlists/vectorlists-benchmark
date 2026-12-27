"""One question on a middle-sized and on a large list for each design; prints the plan nodes the server used.   usage: plans.py reviews|arxiv DIR NAME[,NAME...]|all"""
import sys, os, re; T, D, NAMES = sys.argv[1:4]; sys.argv = ['run.py', T, D, 'x', NAMES, 'per=1']; __file__ = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'run.py')
exec(open(__file__).read().split("cpu = lambda")[0]); out = []
def seen(d):
    for l in (d.message_primary or '').split('\n'):
        l = re.sub(r"'\[[^']*'", "'[..]'", l)
        if re.search(r'Scan|Join|Loop|Sort Key|Aggregate|Heap Fetches|Filter|Memoize|Hash|Append', l): out.append(l[:170])
for c in (R, W, C, F):
    c.add_notice_handler(seen); c.execute("LOAD 'auto_explain'"); [c.execute('SET auto_explain.' + s) for s in ('log_min_duration = 0', 'log_analyze = on', 'log_timing = off', 'log_nested_statements = on', "log_level = notice")]
o = np.argsort(A); fs = [int(o[len(o) // 2]), int(o[-3])]
for name in WHICH:
    st = tuple(G[name][-1])
    for f in ([0, 8] if T == 'arxiv' and name == 'vector' else fs):      # that design only answers the filters its vectors carry
        ask = S[name][1](*st); i = int(Q[Q[:, 0] == f][0, 2]); a = {'p': f, 'q': lit(H[i])}; ask(f, i, a); out.clear(); ask(f, i, a); print(f'== {name} {st} list {f}, {A[f]} rows'); print('\n'.join(x for x in out if 'list_sizes' not in x))
