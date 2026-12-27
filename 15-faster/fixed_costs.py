# What does a search cost before it reads any codes?  Each step alone, one client, arXiv.
import time, numpy as np, psycopg, struct
R='$WORK/r1/arxiv'; asked=np.load(R+'/asked.npy'); Q=np.load(R+'/questions.npy').astype('f4'); g=np.random.default_rng(3)
con=psycopg.connect('host=/var/run/postgresql port=5544 user=postgres dbname=postgres',autocommit=True); cur=con.cursor()
for s in ("max_parallel_workers_per_gather = 0","jit = off","work_mem = '64MB'","random_page_cost = 1.1","plan_cache_mode = force_generic_plan","paradedb.enable_custom_scan = off"): cur.execute('SET '+s)
txt=lambda v:'['+','.join(f'{x:.7g}' for x in v)+']'
def t(name, sql, args, n=400):
    v=[]
    for i in range(n):
        a=args(i); s=time.perf_counter(); cur.execute(sql,a,prepare=True); cur.fetchall(); v.append((time.perf_counter()-s)*1e3)
    print(f'  {name:62s} median {np.median(v[50:]):.3f} ms')
A=asked[(asked[:,3]>3e4)]; pick=lambda i:A[(i*37)%len(A)]
print('arXiv, one client'); t('empty round trip','SELECT 1',lambda i:None); t('send the question as text and parse it','SELECT %s::vector(384) IS NULL',lambda i:(txt(Q[i]),))
t('send the question as binary real[]','SELECT %b::real[] IS NULL',lambda i:([float(x) for x in Q[i]],)) if False else None
from psycopg.types.array import ListBinaryDumper
t('send the question as raw bytes','SELECT length(%s::bytea)',lambda i:(psycopg.Binary(Q[i].tobytes()),))
t('prepare: move by the centre, round, cut into planes',"SELECT length(packedlists.prepare(%s::vector(384)::real[], x.centre, 1)) FROM packedlists.indexes x WHERE x.name = 'arxiv_acl'",lambda i:(txt(Q[i]),))
ids=[g.integers(0,999000,n).tolist() for n in (20,50,100) for _ in range(450)]
for j,n in enumerate((20,50,100)):
    t(f'fetch {n} random rows, true distance, best ten','SELECT d.id FROM arxiv d WHERE d.id = ANY (%s::int[]) ORDER BY (d.emb <=> %s::vector(384)) + 0 LIMIT 10',lambda i:(ids[j*450+i],txt(Q[i])))
    t(f'the same with the check against the list','SELECT d.id FROM arxiv d WHERE d.id = ANY (%s::int[]) AND EXISTS (SELECT 1 FROM acl_int x WHERE x.principal = %s AND x.doc_id = d.id) ORDER BY (d.emb <=> %s::vector(384)) + 0 LIMIT 10',lambda i:(ids[j*450+i],int(pick(i)[0]),txt(Q[i])))
cur.execute("SELECT key, count(*) FROM packedlists.arxiv_acl_runs GROUP BY 1 ORDER BY 2"); big=cur.fetchall(); print('  chunks per list:',big[-3:])
k=big[-1][0]
for n in (1,100,300,1000): t(f'read {n} chunks, count only','SELECT sum(length(codes)) FROM packedlists.arxiv_acl_runs WHERE key = %s AND chunk < %s',lambda i:(k,n),150)
for n in (1,100,300,1000): t(f'read {n} chunks and scan the codes',"SELECT packedlists.top_int4(r.ids, r.codes, r.corr, (SELECT packedlists.prepare(%s::vector(384)::real[], x.centre, 1) FROM packedlists.indexes x WHERE x.name = 'arxiv_acl'), 50) FROM packedlists.arxiv_acl_runs r WHERE key = %s AND chunk < %s",lambda i:(txt(Q[i]),k,n),150)
