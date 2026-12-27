"""A second, disjoint sample of the data set authors' own questions: 150 date ranges and 150 labels, seed 17, none of the first 300.
Usage: python -I fresh_sample.py TESTS.jsonl FIRST.tsv > OUT.tsv      (same columns as the first sample: qid, kind, filter, vector)"""
import json, random, sys
seen = {int(l.split('\t', 1)[0]) for l in open(sys.argv[2])}
random.seed(17); R = []; lab = []
for i, l in enumerate(open(sys.argv[1])):
    if i in seen: continue
    d = json.loads(l); c = d['conditions']['and'][0]
    if 'update_date_ts' in c:
        r = c['update_date_ts']['range']; R.append((i, 'date', f"ts > {int(r['gt'])} AND ts < {int(r['lt'])}", d['query']))
    elif 'labels' in c:
        v = c['labels']['match']['value']
        if v.replace('-', '').replace('.', '').isalnum(): lab.append((i, 'label', "labels @> '{%s}'" % v, d['query']))
for x in random.sample(R, 150) + random.sample(lab, 150): print(x[0], x[1], x[2], '[' + ','.join(map(str, x[3])) + ']', sep='\t')
