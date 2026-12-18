"""Coordinate descent over permitted reference corners and finite light mixtures.

Both the active-set search and the reference search are heuristic. Only
an exactly enclosed negative numerator is ever accepted as a witness.
"""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import ray_space as g,ray_split,sky_run,mixed_bounds as mb,several
from paths import HERE,pin,save,verify_sources,sources_lock,ensure_isolated,need
import pack

SKY='7e959017975e725c0f0cc89b20ecdb5f1b69df30f9b2e7a30ee5cd3aa19cadb1'


def best_targets(c,lights):
    m=np.asarray(lights,float)
    m/=m[:,2].sum()
    ns,nt=c.n,c.w
    diff=lambda n:np.maximum(0,n@m.T).sum(axis=1)
    cost=c.a*(diff(ns)-diff(nt))
    terms=[]
    for signs in np.array(several.lp.BITS):
        f=c.v+np.einsum('fvi,v->fi',c.e,signs)
        f/=np.linalg.norm(f,axis=1)[:,None]
        terms.append(cost*diff(f))
    return np.column_stack(terms)


def greedy(g,lights,starts):
    u=best_targets(g,lights)
    ids=np.arange(len(u))
    where=np.zeros((len(g.nodes),len(u)),dtype=np.int32)
    where[g.dst.ravel(),np.repeat(ids,3)]=np.tile([4,2,1],len(u))
    best=-np.inf
    pick=None
    for a in starts:
        code=np.asarray(a)>0
        old=code.astype(np.int32)@where
        for _ in range(160):
            trials=old^where
            table=u[ids,trials].sum(axis=1)
            v=np.argmax(table)
            if table[v]<=u[ids,old].sum()+1.e-17:
                break
            old=trials[v]
            code[v]=not code[v]
        score=u[ids,old].sum()
        if score>best:
            best=score
            pick=(code.astype(int)*2-1).tolist()
    return pick


def choose(row,w,initial,seed=54):
    rng=np.random.default_rng(seed)
    c=several.trial(row,False)
    smallest=np.inf
    result=None
    explored=set()
    initial=list(initial)
    initial+=[[0]*len(c.nodes),[1]*len(c.nodes),[-1]*len(c.nodes)]
    initial+=rng.choice([-1,1],size=(3,len(c.nodes))).tolist()
    for item in initial:
        s=item
        for _ in range(8):
            v=tuple(s)
            if v in explored:
                break
            explored.add(v)
            q,den=mb.edges(row,s,False)
            faces=[f for f in q if f[0]!=f[1]]
            rays=g.horizon(faces,w)
            a,b=g.responses(faces,den,rays)
            start,_=ray_split.worst2(a,b)
            weights,y,lower,n=ray_split.optimize(a,b,start)
            lights=ray_split.witness(np.flatnonzero(weights),rays,weights)
            if y<smallest:
                smallest=y
                result=dict(lights=lights,flags=s,value=float(y))
            if y<0.:
                return dict(status='adverse',record=result,attempts=len(explored),audit=mb.verify(row,result,w,False))
            s=greedy(c,lights,[s]+rng.choice([-1,1],size=(2,len(s))).tolist())
    return dict(status='open',record=result,attempts=len(explored))


def run(q,d):
    need(q==d.parent and d.name.startswith('sky_attack_'))
    t=time.perf_counter()
    d.mkdir()
    sources=sources_lock([HERE/f for f in ('sky_challenge.py','sky_run.py','ray_space.py','ray_split.py',
                'mixed_bounds.py','several.py','MULTIPLE.md')])
    head=save(d/'PLAN.json',dict(source=SKY,scripts=sources))
    cases=several.io.unbox(HERE/'sky.json.gz',SKY)['values']
    grid=several.io.unbox(HERE/'cross_lights.json.gz',sky_run.GRID)['values']
    bag={}
    for row in several.cases():
        k=row[0]
        for detail,item in zip(grid[k]['rows'],cases[k],strict=True):
            if item['status']!='open':
                continue
            need(not detail['known'])
            r=detail['width']
            result=choose(row,r,[detail['data']['search']['flags']])
            bag[f'{k}_{r}']=result
            print(k,r,result['attempts'],result['status'],len(result['record']['lights']),
                         result['record']['value'],round(time.perf_counter()-t,3),flush=True)
    verify_sources(sources)
    end=save(d/'SUMMARY.json',dict(start=head,bag=bag,seconds=time.perf_counter()-t))
    f=d/'sky_attack.json.gz'
    pack.export(f,dict(schema=1,units='metres',source=end['sha256'],prior=SKY,records=bag))
    return pin(f)


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    print(run(q,(q/sys.argv[2]).resolve()))
