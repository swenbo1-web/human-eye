"""Stronger separation for finding a hypothetical, successful response."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,pin,save,sources_lock,need,loaded,read,verify_sources
from possible_answers import Explorer,check,pc,ck,pack

BASE='759b760cd8629e2824e2277c139f9b2b2d6a7bcff85dedc55e249c0cfe9785dc'


def find(j,current,start,seed=6829,initial=None):
    now=time.perf_counter()
    s=Explorer(j,seed=seed,initial=initial)
    rng=s.generator
    best=[]
    checked=set()
    rank=lambda key:s.rank(key,11)
    for item in start:
        values=dict(item['reply'])
        k=tuple(values[i]for i in s.free)
        checked.add(k)
        rank(k)
    cache=s.cache
    for _ in range(2):
        for rep,v in enumerate(s.seeds(26)):
            rank(v)
        chosen=sorted([(r,k) for k,(m,r)in cache.items()],reverse=True)
        # Distinct restarts, not three copies of the same always-failing cell.
        stops=[chosen[0][1]]
        for score,key in chosen[1:]:
            if min(sum(abs(x-y)>1 for x,y in zip(key,z)) for z in stops)>=4:
                stops.append(key)
                if len(stops)>=2:
                    break
        for z in stops:
            q=list(z)
            for sweep in range(2):
                before=tuple(q)
                for b in rng.permutation(len(q)):
                    t=s.catalog[s.free[b]]
                    if not sweep:
                        opts=[t[0],t[-1],t[len(t)//2]]
                    else:
                        opts=[t[max(0,min(len(t)-1,t.index(q[b])+delta))]for delta in (-3,-1,1,3)]
                    def v(x):
                        copy=q[:]
                        copy[b]=x
                        return rank(copy)
                    q[b]=max([q[b],*opts],key=v)
                if before==tuple(q):
                    break
        choices=sorted([(r,k)for k,(m,r)in cache.items()if k not in checked],reverse=True)
        verdicts=[]
        for forecast,key in choices:
            if verdicts and min(sum(x!=y for x,y in zip(key,z))for z in verdicts)<2:
                continue
            verdicts.append(key)
            checked.add(key)
            q=s.score(key)
            rec=check(j,current,q)
            best.append(dict(forecast=forecast,reply=list(q.items()),validation=rec))
            print('candidate',forecast,rec['status'],flush=True)
            if rec['status']=='constructed':
                return dict(cost=s.count,elapsed_s=time.perf_counter()-now,attempts=best)
            if len(verdicts)>=2:
                break
    return dict(cost=s.count,elapsed_s=time.perf_counter()-now,attempts=best)


def run(root,dep,label):
    need(label.startswith('possible_')and Path(label).name==label)
    path=root/'prospect'/label
    path.mkdir()
    a=pc.io.unbox(HERE/'prospect.json.gz',ck.CHARTS)
    capture=pin(root/'prospect/intake_001/REGISTERED.json')
    need(capture['sha256']==a['source'])
    reg=loaded(capture)
    p=pc.io.unbox(HERE/'possible.json.gz',BASE)['cases']
    work=[k for k,row in p.items()if row['attempts'][-1]['validation']['status']!='constructed']
    flag=save(path/'LOCK.json',dict(config=pin(HERE/'CONTINUATIONS.md'),methods=sources_lock(list(HERE.glob('*.py'))),
                order=work,prior=ck.CHARTS,digest=BASE,stamp=time.time_ns()))
    pc.ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    pc.ps.rt.cones.runtime(dep)
    output={}
    for k in work:
        print(k,flush=True)
        view=pc.ps.ic.inf.view(root,reg,k)
        row=find(pc.job(a,k),view,p[k]['attempts'])
        output[k]=save(path/(k+'.json'),row)
        print(row['elapsed_s'],flush=True)
    verify_sources(loaded(flag)['methods'])
    raw=save(path/'SUMMARY.json',dict(lock=flag,records=output))
    pack.export(path/'refined.json.gz',dict(schema=1,units='metres',purpose='counterfactual',
                raw=raw['sha256'],catalog=BASE,cases={k:loaded(v)for k,v in output.items()}))
    return pin(path/'refined.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
