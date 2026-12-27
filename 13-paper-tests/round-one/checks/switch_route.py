"""Which way the safety switch (O1) went, by the share of rows allowed: it says so itself in the column `how`.   usage: switch_route.py DIR      DIR holds reviews/ and arxiv/"""
import sys, os, json, collections, numpy as np, psycopg; os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D=sys.argv[1].rstrip('/')+'/'; lit=lambda v:'['+','.join(f'{x:.7g}' for x in v)+']'
for l,db,T,dim in (('reviews','more','reviews',768),('arxiv','postgres','arxiv',384)):
    z=json.load(open(f'results/chosen-{l}.json')); ef,small=z['switch']['average']; Q=np.load(D+l+'/asked.npy'); H=np.load(D+l+'/questions.npy').astype('f4'); n={'reviews':1496493,'arxiv':1e6}[l]
    c=psycopg.connect(f'host=/var/run/postgresql port=5544 user=postgres dbname={db}',autocommit=True); [c.execute('SET '+s) for s in ('max_parallel_workers_per_gather = 0','jit = off',"work_mem = '64MB'",'random_page_cost = 1.1')]
    P=[f'movie IN (SELECT movie FROM lists WHERE principal = {f})' for f in range(int(Q[:,0].max())+1)] if l=='reviews' else json.load(open(D+l+'/preds.json')); R=collections.defaultdict(collections.Counter); g=np.random.default_rng(4)
    for f in np.unique(Q[:,0]).astype(int):
        q=Q[Q[:,0]==f]; s=q[0,3]/n; band='up to 10%' if s<.1 else '10-50%' if s<.5 else 'above 50%'
        for r in q[g.permutation(len(q))[:6 if band=='10-50%' else 2]]: R[band][c.execute(f"SELECT how FROM knn_switch('{T}', %s::vector({dim}), %s, 10, {ef}, {small}) LIMIT 1",(lit(H[int(r[2])]),P[f])).fetchone()[0]]+=1
    print(l,{k:dict(v) for k,v in R.items()})
