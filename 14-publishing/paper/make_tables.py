"""Every table and every changing number of the paper, from the raw result files.   python make_tables.py <development data: arxiv/, reviews/> <final test data: arxiv/, reviews/>
Writes tables/*.tex and tables/numbers.tex.  A result that is not there yet gives a table that says so, never a guess.
RUNS names the files. Everything against Qdrant and stock pgvector comes from the final test; the ten designs, the step-by-step table and the many-lists table from development runs, and say so."""
import sys, os, glob, json, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); B = HERE + '/../../'; R = sys.argv[1]; F15 = B + '15-faster/results/'; R1 = B + '13-paper-tests/round-one/results/'
FIN = B + '14-publishing/results/final/'; TEST = sys.argv[2]; REP = B + '14-publishing/results/final-repaired/'; TWICE = tuple(REP + x + '/' for x in ('first', 'second', 'one-segment', 'one-segment-dense'))          # the final test with the published version of the extension, on four builds of Qdrant's data: two of its default form, one with a single segment asked for, and one of those with a denser graph. FIN: the same test with the version before; from it come stock pgvector and one index per list
per = lambda f: {T: f'{FIN}{T}/{f}' for T in ('arxiv', 'reviews')}
RUNS = dict(inside=per('inside.npz'), each=FIN + 'arxiv/each.npz', many=[B + '14-publishing/results/many/once.npz', B + '14-publishing/results/many/later.npz'], steps=F15 + 'steps-arxiv.npz')
HELDOUT = True
N = dict(arxiv=1000000, reviews=1496493); NAME = dict(arxiv='arXiv', reviews='Reviews'); BANDS = ((0, .01), (.01, .1), (.1, .3), (.3, 2)); BN = ['up to 1\\%', '1--10\\%', '10--30\\%', 'over 30\\%', 'all']
num = {}; vec = {}
def write(name, s): open(f'{HERE}/tables/{name}.tex', 'w').write(s + '\n')
def pending(name, what): write(name, f'\\begin{{table}}\\centering\\fbox{{Pending: {what}}}\\caption{{{what}}}\\label{{tab:{name}}}\\end{{table}}'); print('pending:', name, '-', what)
def table(name, cols, head, body, cap, wide=False):
    e = 'table*' if wide else 'table'
    write(name, f'\\begin{{{e}}}[t]\\centering\\{'small' if wide else 'footnotesize'}\\setlength{{\\tabcolsep}}{{{3.5 if wide else 2.4}pt}}\n\\caption{{{cap}}}\\label{{tab:{name}}}\n\\begin{{tabular}}{{{cols}}}\\toprule\n{head}\\\\\\midrule\n' + '\n'.join(body) + f'\n\\bottomrule\\end{{tabular}}\\end{{{e}}}')
def load(p):                                           # system -> (ms, found, asked): a passes.py file, or a folder of paired.py rounds (second pass of each, averaged)
    out = {}
    if os.path.isfile(p):
        z = np.load(p); return {str(s): (z['ms'][1, k], z['found'][1, k], z['asked']) for k, s in enumerate(z['systems'])}
    for f in sorted(glob.glob(p + '/*.npz')):
        z = np.load(f); s = str(z['systems'][0]); out.setdefault(s, []).append((z['ms'][1, 0], z['found'][1, 0], z['asked']))
    return {s: (np.mean([x[0] for x in v], 0), v[0][1], v[0][2]) for s, v in out.items()}
def bands(T, asked): s = asked[:, 3] / N[T]; return [(s >= lo) & (s < hi) for lo, hi in BANDS] + [np.ones(len(s), bool)]
def rival(S, m, found):                                # the rival's time at this accuracy: its best setting at least as accurate, interpolated between neighbours
    q = [(v[1][m].mean(), v[0][m].mean()) for s, v in S.items() if s.startswith('qdrant')]; q = np.array(sorted(q, key=lambda x: (x[0], -x[1]))); on = q[:, 1] <= np.minimum.accumulate(q[::-1, 1])[::-1]; on[:-1] &= q[1:, 0] > q[:-1, 0]; f, t = q[on].T          # a setting that another one beats in both is left out
    return ('$>$', t[-1]) if found > f[-1] else ('$<$', t[0]) if found < f[0] else ('', float(np.interp(found, f, t)))
def ours(S): return sorted([s for s in S if s.startswith(('ours', 'lists'))], key=lambda s: S[s][1].mean())
def label(s): a = s.split(':'); return f'{int(a[1]):,} / {a[2]}'
def ratio_cells(T, S, s):
    out = []; low = 1e9
    for m in bands(T, S[s][2]):
        if not m.any(): out.append('--'); continue
        g, t = rival(S, m, S[s][1][m].mean()); r = t / S[s][0][m].mean(); out.append(f'{g}{r:.1f}'); low = min(low, r)
    return out, low
def versus(name, runs, cap):
    if not all(os.path.exists(p) for p in runs.values()): return pending(name, cap.split('.')[0])
    body = []; lows = {}; rows = {}
    for T, p in runs.items():
        S = load(p); lo = []; body.append(f'\\multicolumn{{9}}{{l}}{{\\emph{{{NAME[T]}}}}}\\\\')
        for s in ours(S):
            ms, fo, A = S[s]; c, l = ratio_cells(T, S, s); lo.append(l); g, t = rival(S, np.ones(len(A), bool), fo.mean()); body.append(f'{label(s)} & {fo.mean():.3f} & {ms.mean():.2f} & {g}{t:.2f} & ' + ' & '.join(c) + '\\\\')
            rows.setdefault(T, []).append((fo.mean(), ms.mean(), t, t / ms.mean(), g))
            for side in (0, 1):
                for m in bands(T, A):
                    m = m & (A[:, 1] == side)
                    if m.any(): lo.append(rival(S, m, fo[m].mean())[1] / ms[m].mean())
        lows[T] = min(lo)
    table(name, 'lrrrrrrrr', 'Setting & Found & Ours & Qdrant & \\multicolumn{5}{c}{Qdrant\'s time / ours, by share of rows on the list}\\\\\nbudget / pool & & ms & ms & ' + ' & '.join(BN), body, cap, True)
    return lows, rows
def worse(f):                                          # per data set, the run on which we did worse: the lower mean over our settings of the ratio over all questions; for clients, the lower mean over 1, 4 and 8 of our faster setting against Qdrant's depth 256
    out = {}
    for T in N:
        c = []
        for p in (f'{d}{T}/{g}' for d in TWICE for g in dict.fromkeys((f, f.replace('.npz', '-later.npz')))):          # '-later': asked again an hour after the build
            if not os.path.exists(p): continue
            if os.path.isdir(p):
                q = {(str(z['spec']), int(z['clients'])): len(z['ms']) / float(z['seconds']) for z in (np.load(x) for x in glob.glob(p + '/*.npz'))}
                if len({x[1] for x in q}) == 3: c.append((np.mean([q[min((s for s, k in q if s[0] == 'l'), key=lambda s: int(s.split(':')[1])), k] / q['qdrant:256:x2', k] for k in (1, 4, 8)]), p))
            else: L = load(p); every = np.ones(len(next(iter(L.values()))[1]), bool); c.append((np.mean([rival(L, every, L[s][1].mean())[1] / L[s][0].mean() for s in ours(L)]), p))
        if not c: out[T] = 'not there yet'; continue
        out[T] = min(c)[1]; print(f'{f}, {T}: the paper uses', min(c)[1].split('/results/')[1], '| mean ratio', ' and '.join(f'{x:.2f} in {p.split("/results/")[1].split("/")[0]}' for x, p in c))
    return out
RUNS.update(q10=worse('ten.npz'), q100=worse('hundred.npz'), load=worse('load'), updates=worse('changed.npz'))
# ---- the data
def data():
    b = []
    for T in N:
        A = np.load(f'{TEST}/{T}/asked.npy'); s = np.array([len(x) for f, x in np.load(f'{TEST}/{T}/members.npz').items() if f != 'kinds']); d = len(np.load(f'{R}/{T}/masks.npy', mmap_mode='r')); b.append((T, s, A, d, len(np.load(f'{R}/{T}/asked.npy'))))
        num['Lists' + T.capitalize()] = len(s); num['Questions' + T.capitalize()] = len(A)
    g = lambda f: ' & '.join(f(*x) for x in b)
    table('data', 'lrr', ' & arXiv & Reviews', ['Rows & 1,000,000 & 1,496,493\\\\', 'Dimensions & 384 & 768, half precision\\\\', f'Lists & {g(lambda T, s, A, d, q: str(len(s)))}\\\\', f'Members of all lists & {g(lambda T, s, A, d, q: f"{s.sum():,}")}\\\\',
          f'Shortest and longest list & {g(lambda T, s, A, d, q: f"{s.min() / N[T]:.2%} to {s.max() / N[T]:.0%}".replace("%", chr(92) + "%"))}\\\\', f'Questions, inside / outside & {g(lambda T, s, A, d, q: f"{int(A[:, 1].sum())} / {int((1 - A[:, 1]).sum())}")}\\\\',
          f'For tuning: lists / questions & {g(lambda T, s, A, d, q: f"{d} / {q:,}")}\\\\'], 'The two data sets and the lists and questions of the final test.')
# ---- round one: rows found are scored again from the identifiers
def vectors(T):
    if T not in vec: vec[T] = (np.load(f'{R}/{T}/vectors.npy', mmap_mode='r'), np.load(f'{R}/{T}/questions.npy').astype('f4'))
    return vec[T]
def found(T, ids, Q):
    V, H = vectors(T); u, back = np.unique(ids, return_inverse=True); X = np.array(V[np.maximum(u, 0)], 'f4'); X = X.astype('f2').astype('f4') if T == 'reviews' else X; X /= np.linalg.norm(X, axis=1, keepdims=True)
    return ((np.einsum('kld,kd->kl', X[back.reshape(ids.shape)], H[Q[:, 2].astype(int)]) >= Q[:, 4][:, None] - 1e-6) & (ids >= 0)).sum(1) / 10
def sides():
    if not all(os.path.exists(p) for p in RUNS['inside'].values()): return pending('outside', 'Questions about something on and off the list')
    names = (('Stock pgvector, untouched', dict(arxiv='stock:untouched', reviews='stock:untouched')), ('Stock pgvector, tuned', dict(arxiv='stock:400:25000', reviews='stock:400:100000')), ('Stock, tuned for every list', dict(arxiv='stock:200:100000', reviews='stock:1000:100000')),
             ('Exact, list joined and sorted', dict(arxiv='exact', reviews='exact')), ('Packed lists', dict(arxiv='lists:16000:300:3', reviews='lists:48000:400:3'))); body = []; L = {T: load(p) for T, p in RUNS['inside'].items()}
    for name, pick in names:
        c = []
        for T in N:
            ms, fo, A = L[T][pick[T]]
            for s in (1, 0): m = A[:, 1] == s; c += [f'{fo[m].mean():.3f}', f'{(fo[m] < .5).sum()} of {m.sum()}']
            c.append(f'{ms.mean():.1f}')
            if 'untouched' in name: num['OutsideStock' + T.capitalize()] = f'{fo[A[:, 1] == 0].mean():.2f}'; num['InsideStock' + T.capitalize()] = f'{fo[A[:, 1] == 1].mean():.2f}'
        body.append(name + ' & ' + ' & '.join(c) + '\\\\')
    table('outside', 'lrrrrrrrrrr', ' & \\multicolumn{5}{c}{arXiv} & \\multicolumn{5}{c}{Reviews}\\\\\n & \\multicolumn{2}{c}{inside} & \\multicolumn{2}{c}{outside} & & \\multicolumn{2}{c}{inside} & \\multicolumn{2}{c}{outside} &\\\\\n & found & under half & found & under half & ms & found & under half & found & under half & ms', body,
          'Inside PostgreSQL: share of the exact ten found, by whether the question is about something on the list, and mean time. ``Under half\'\': questions for which fewer than five of the ten were found.', True)
def each():                                            # one index per list, the fastest end of partitioning by role; lists of up to 120,000 rows
    if not os.path.exists(RUNS['each']): return pending('each', 'One index per list')
    S = load(RUNS['each']); body = [(('Own index, depth ' + s.split(':')[1]) if s.startswith('each') else 'Packed list, ' + label(s)) + f' & {fo.mean():.3f} & {fo[A[:, 1] == 0].mean():.3f} & {ms.mean():.2f}\\\\' for s, (ms, fo, A) in S.items()]
    table('each', 'lrrr', ' & Found & Outside & ms', body, 'A table and HNSW index of its own for every list, against packed lists. arXiv, lists of up to 120,000 rows.')
def cost():
    import re; body = []
    try:
        for T in N:
            p = open(f'{REP}load-postgres-{T}.txt').read(); q = open(f'{FIN}load-qdrant-{T}.txt').read(); q2 = open(f'{REP}first/{T}/load-qdrant.txt').read(); h = open(f'{FIN}load-stock-{T}.txt').read(); mem = sum(len(x) for f, x in np.load(f'{TEST}/{T}/members.npz').items() if f != 'kinds'); mb = lambda b: f'{b / 2 ** 20:,.0f}'
            ours_b = sum(int(x) for x in re.findall(r'bench_\w+ (\d+)', p)); lists = int(re.search(r'bench_lists (\d+)', p)[1]); rows = int(re.search(r'rows loaded: \d+ size (\d+)', p)[1]); hn = re.search(r'HNSW over the table built in (\d+) s, size (\d+)', h); qs = int(re.search(r'^(\d+)\t', q, re.M)[1]); qt = int(re.search(r'(\d+) s  indexed', q2)[1])
            num['BytesPerMember' + T.capitalize()] = f'{lists / mem:.0f}'; body.append(f'\\multicolumn{{3}}{{l}}{{\\emph{{{NAME[T]}}}, {mem / 1e6:.1f} million memberships}}\\\\')
            body += [f'Table of rows & {mb(rows)} & \\\\', f'Packed lists, all parts & {mb(ours_b)} & {int(re.search(r'packed lists built in ([0-9]+) s', p)[1]):,}\\\\', f'Stock pgvector index & {mb(int(hn[2]))} & {hn[1]}\\\\', f'Qdrant, everything on disk & {mb(qs)} & {qt}\\\\']
    except (OSError, TypeError) as e: print('cost:', e); return pending('cost', 'Storage and build time')
    table('cost', 'lrr', ' & MB & Build, s', body, 'Storage, and time to build. Qdrant\'s figures include its copy of the vectors and the time to load them. Its size and both figures of the pgvector index come from an earlier run on the same data.')
def designs():
    rows = [('Stock pgvector, tuned', 'stock'), ('O1 stock with a safety switch', 'switch'), ('O2 plain SQL, sorted by cluster', 'kit'), ('O3 cell index', 'cellmap'), ('O4 filter in the vector$^*$', 'vector'), ('O5 packed runs per list', 'runs'), ('O6 packed runs, graph for long lists', 'runs and graph'),
            ('O7 shifted question', 'shift'), ('O8a 12-byte code, own table', 'code 12 in its own table'), ('O8b 12-byte code in the list', 'code 12 in the list'), ('O8c 12-byte code in the id', 'code 12 in the id'), ('O9 1-bit code in the list, graph', 'bits and graph'), ('O10 packed runs per parent', 'parent runs')]
    body = []
    for name, k in rows:
        c = []
        for T in ('reviews', 'arxiv'):
            ch = json.load(open(f'{R1}chosen-{T}.json')).get(k); v = []
            if ch and ch['average met']:
                for r in (1, 2):
                    p = f'{R1}final-{T}-{r}/{k.replace(" ", "-")}.npz'
                    if os.path.exists(p): z = np.load(p); st = json.loads(str(z['settings'])); v.append(np.nanmean(z['ms'][st.index(ch['average'])]))
            z = np.load(f'{R1}grid-{T}/{k.replace(" ", "-")}.npz'); size = int(str(z['bytes'])) / 2 ** 20
            c.append((f'{np.mean(v):.1f}' if v else 'missed') + f' & {size:,.0f}')
        body.append(name + ' & ' + ' & '.join(c) + '\\\\')
    table('designs', 'lrrrr', ' & \\multicolumn{2}{c}{Reviews} & \\multicolumn{2}{c}{arXiv}\\\\\n & ms & MB & ms & MB', body, 'Ten designs inside PostgreSQL, on the development lists: mean time at the fastest setting that finds 0.95 of the exact ten on average, and added storage. ``Missed\'\': no setting tried reached it. $^*$On arXiv only 12 of the 29 lists.')
def steps():
    if not os.path.exists(RUNS['steps']): num['StepsText'] = 'PENDING.'; return pending('steps', 'What each step of the layout buys, arXiv')
    S = load(RUNS['steps']); body = []
    def name(s):
        a = s.split(':')
        if a[0] == 'flat': return 'packed runs (O5), read whole'
        if int(a[1]) > 1000000: return '+ blocks of 32, one call'
        if a[6 - (len(a) == 6)] == 'arxiv16k' or a[-1] == 'arxiv16k': return '+ only the nearest groups'
        return {'f': '+ second copies in long lists', 'fA': '+ chunks found by address', 'fAE2': '+ stop at the lower bound', 'fAE3': '+ stop at the lower bound', 'fAE2V': '+ 8-bit copy of short lists', 'fAE3V': '+ 8-bit copy of short lists'}[a[4]]
    for s, (ms, fo, A) in S.items(): a = s.split(':'); st = a[1] if a[0] == 'flat' else ('all' if int(a[1]) > 1000000 else f'{int(a[1]):,}') + ' / ' + a[2]; body.append(f'{name(s)} & {st} & {fo.mean():.3f} & ' + ' & '.join(f'{ms[m].mean():.2f}' for m in bands('arxiv', A)) + '\\\\')
    table('steps', 'llrrrrrr', 'Step & budget / pool & Found & \\multicolumn{5}{c}{ms by share of rows on the list}\\\\\n & & & ' + ' & '.join(BN), body, 'What each step of the layout buys: development lists of arXiv, ten answers. Each step keeps the ones before it.', True); num.setdefault('StepsText', 'PENDING: text for the steps.')
def loads():
    if not all(os.path.isdir(p) and len(glob.glob(p + '/*.npz')) >= 12 for p in RUNS['load'].values()): num['LoadText'] = 'PENDING.'; return pending('load', 'Questions per second with 1, 4 and 8 clients')
    body = []; low = 1e9
    for T, p in RUNS['load'].items():
        body.append(f'\\multicolumn{{5}}{{l}}{{\\emph{{{NAME[T]}}}}}\\\\'); D = {}
        for f in glob.glob(p + '/*.npz'): z = np.load(f); D.setdefault(str(z['spec']), {})[int(z['clients'])] = (len(z['ms']) / float(z['seconds']), z['found'].mean())
        for s in sorted(D, key=lambda s: (D[s][1][1])): body.append(('Qdrant ' + s.split(':')[1] if s[0] == 'q' else 'Ours ' + label(s)) + f' & {D[s][1][1]:.3f} & ' + ' & '.join(f'{D[s][c][0]:,.0f}' for c in (1, 4, 8)) + '\\\\')
    table('load', 'lrrrr', ' & Found & 1 client & 4 & 8', body, 'Questions per second. The clients run on the same four cores as the server.'); num.setdefault('LoadText', 'PENDING: text for the load test.')
def many():
    if not all(os.path.exists(p) for p in RUNS['many']): num['ManyText'] = 'PENDING.'; return pending('many', 'Many lists, one question each')
    F, S = (load(p) for p in RUNS['many']); body = []
    for n, lo, hi in (('1,000', 10001, 20000), ('10,000', 20001, 40000)):
        body.append(f'\\multicolumn{{6}}{{l}}{{\\emph{{{n} lists}}}}\\\\')
        for s in ours(S) + sorted([s for s in S if s[0] == 'q'], key=lambda s: int(s.split(':')[1])):
            ms, fo, A = S[s]; m = (A[:, 0] >= lo) & (A[:, 0] <= hi); g, t = rival(S, m, fo[m].mean()); once = f'{F[s][0][m].mean():.2f}' if s in F else ''
            body.append((label(s) if s[0] != 'q' else 'Qdrant ' + s.split(':')[1]) + f' & {fo[m].mean():.3f} & {once} & {ms[m].mean():.2f}' + (f' & {g}{t:.2f} & {g}{t / ms[m].mean():.1f}' if s[0] != 'q' else ' & & ') + '\\\\')
    table('many', 'lrrrrr', 'Setting & Found & First & Later & Qdrant & ratio', body, 'Many made-up permission lists on the reviews, one question each, in ms. \\emph{First}: nobody had asked the list before. \\emph{Later}: the median of further passes; the last two columns compare these at equal accuracy.'); num.setdefault('ManyText', 'PENDING: text for many lists.')
def wider():                                           # five other types of data: at 0.95 and 0.99 found, the lower ratio over every build of Qdrant's data and every run (rule and scripts: 14-publishing/wider-comparison.md)
    sys.path.insert(0, B + '14-publishing/checks'); from final_groups import curve
    def at(c, v): F, T = c; return np.nan if F[-1] < v else T[0] if F[0] >= v else float(np.interp(v, F, T))
    SETS = (('GloVe', 'glove/deeper', 1183514, 'word vectors, 100, cosine'), ('Text-to-image', 't2i/deeper', 1000000, 'images, text questions, 200, inner product'), ('H\\&M', 'hnm/test', 100100, 'product photos, 2{,}048, cosine'), ('DBpedia', 'dbpedia/test', 500000, 'encyclopedia entries, 1{,}536, cosine'), ('YFCC', 'yfcc/test', 2000000, 'photos with tags, 192, Euclidean'))
    body = []; every = []; lows = []; done = 0
    for name, folder, n, what in SETS:
        D = sorted(glob.glob(f'{B}14-publishing/results/{folder}/*/ten.npz')); 
        if not D: print('pending: wider,', name); continue
        done += 1; body.append(('\\addlinespace ' if done > 1 else '') + f'\\multicolumn{{4}}{{l}}{{\\emph{{{name}}}: {what}}}\\\\')
        for kind, lab in (('ten', '10 answers'), ('hundred', '100 answers'), ('changed', 'after changes')):
            al = {.95: [], .99: []}; lo_ = []; gap = set(); met = set()
            for p in sorted(glob.glob(f'{B}14-publishing/results/{folder}/*/{kind}.npz')):
                z = np.load(p); S = [str(s) for s in z['systems']]; fo, A = z['found'][1], z['asked']; s = A[:, 3] / n; pick = lambda k: [(ms[i], fo[i]) for i, x in enumerate(S) if x.startswith(k)]
                for ms, v in [(ms, v) for ms in ([z['ms'][1], np.median(z['ms_passes'][-3:], 0)] if kind == 'changed' else [z['ms'][1]]) for v in al]:          # after changes also the last three passes alone, when Qdrant had settled
                    for side in (1, 0, None):
                        for m in ([(s >= lo) & (s < hi) & (A[:, 1] == side) for lo, hi in BANDS] if side is not None else [np.ones(len(s), bool)]):
                            if not m.any(): continue
                            q, o = at(curve(pick('qdrant'), m), v), at(curve(pick('lists'), m), v)
                            if o != o and q == q: gap.add((v, side, len(m), int(np.flatnonzero(m)[0])))
                            elif q == q and o == o: (al[v] if side is None else lo_).append(q / o); met.add((v, side, len(m), int(np.flatnonzero(m)[0])))
            if gap - met: print('wider: only Qdrant reaches a level in', len(gap - met), 'groups:', name, kind); lo_.append(0.)          # in no run did a setting of ours reach it
            if lo_: body.append(lab + ''.join(f' & {min(al[v]):.1f}' if al[v] else ' & $>$' for v in al) + f' & {min(lo_):.2f}\\\\'); every += [min(al[v]) for v in al if al[v]]; lows.append(min(lo_))
    if not done: num['WiderText'] = 'PENDING.'; return pending('wider', 'Five other types of data')
    table('wider', 'lrrr', ' & all, 0.95 & all, 0.99 & lowest group', body, "Other types of data: Qdrant's time divided by ours where both find 0.95 and 0.99 of the right answers, on lists that no setting was chosen on. Of two or three builds of Qdrant's data, the one on which we did worst. \\emph{Lowest group}: the worst range of list sizes, for questions about the list or about something else, at either level. ``$>$'': Qdrant's deepest setting found less.")
    num['WiderLowAll'], num['WiderHighAll'], num['WiderLowGroup'] = f'{min(every):.1f}', f'{max(every):.1f}', f'{min(lows):.2f}'; num.setdefault('WiderText', 'PENDING: text for the wider comparison.')
def levels():                                          # arXiv and the reviews at fixed accuracies, by the rule of the wider comparison: the lowest ratio over every build and every run
    sys.path.insert(0, B + '14-publishing/checks'); import levels_text as L; body = []; al = []; lo = {v: [] for v in L.LV}
    for T in N:
        body.append(('\\addlinespace ' if body else '') + f'\\multicolumn{{6}}{{l}}{{\\emph{{{NAME[T]}}}}}\\\\')
        for kind, lab in zip(L.KINDS, ('10 answers', '100 answers', 'after changes')):
            G, _ = L.groups(B + '14-publishing/results', T, kind); show = lambda r: '--' if r is None else '$>$' if r == np.inf else f'{r:.2f}' if r else 'lost'; c = []
            for v in L.LV[:2]: r = G['all', '', v][0]; c.append(show(r) if r in (None, np.inf) else f'{r:.1f}'); al += [r] if r not in (None, np.inf) else []
            for v in L.LV: rs = [x[0] for k, x in G.items() if k[2] == v and k[0] != 'all' and x[0] is not None]; r = min(rs) if rs else None; c.append(show(r)); lo[v] += [r] if r is not None else []
            body.append(lab + ' & ' + ' & '.join(c) + '\\\\')
    table('levels', 'lrrrrr', ' & \\multicolumn{2}{c}{all questions} & \\multicolumn{3}{c}{lowest group}\\\\\n & 0.95 & 0.99 & 0.95 & 0.99 & 0.995', body, "arXiv and the reviews: Qdrant's time divided by ours where both find 0.95, 0.99 and 0.995 of the right answers. The lowest value over all builds of Qdrant's data. \\emph{Lowest group}: the worst range of list sizes, for inside or outside questions. ``$>$'': only packed lists got there. ``Lost'': only Qdrant did.")
    down = lambda x, n: f'{np.floor(x * 10 ** n) / 10 ** n:.{n}f}'; num['LevelsLowAll'], num['LevelsHighAll'] = down(min(al), 1), down(max(al), 1); num['LevelsLowGroup'] = down(min(lo[.95] + lo[.99]), 2); num['LevelsLowDeep'] = down(min(lo[.995]), 2)          # rounded down, since the text says "at least"
data(); wider(); levels(); sides(); each(); cost(); designs(); steps(); loads(); many()
a = versus('qdrant10', RUNS['q10'], 'Ten answers: ours, and Qdrant at the same accuracy. One client'); b = versus('qdrant100', RUNS['q100'], 'A hundred answers: ours, and Qdrant at the same accuracy. One client'); c = versus('updates', RUNS['updates'], 'After changes: up to 1,000 members added to and 1,000 removed from every list, with the default upkeep. Ten answers')
if a: num['HeadlineSentence'] = 'PENDING: the headline is written once every comparison is in.'
for k in ('QdrantText', 'UpdatesText', 'CostText', 'HoneybeeText'): num.setdefault(k, 'PENDING.')
num.setdefault('HeadlineSentence', 'PENDING.'); num.setdefault('BytesPerMemberArxiv', 'PENDING'); num.setdefault('BytesPerMemberReviews', 'PENDING')
num['HeldoutSentence'] = 'The comparisons with Qdrant and with stock pgvector use new lists and new questions, asked once with the settings fixed beforehand. A first draw of new lists had shown a fault (short lists kept an extra 8-bit copy that cost time); we removed the copy and drew again. The ten designs and the step-by-step table use the development lists.' if HELDOUT else 'PENDING: the tables below still use the development questions; the unseen ones replace them.'
if os.path.exists(HERE + '/texts.json'): num.update(json.load(open(HERE + '/texts.json')))        # sentences written by hand after reading the tables
write('numbers', '\n'.join(f'\\newcommand{{\\{k}}}{{{v}}}' for k, v in num.items()))
for n, x in (('10 answers', a), ('100 answers', b), ('updates', c)):
    if x: print(n, '| lowest ratio in any band or side:', {T: round(v, 2) for T, v in x[0].items()}, '| overall:', {T: [round(r[3], 2) for r in v] for T, v in x[1].items()})
