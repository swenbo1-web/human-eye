"""Seek *legal hypothetical*, not actual, responses that preclude a universal early stop."""
from pathlib import Path
from collections import Counter
from itertools import product
import sys,time,traceback
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,pin,save,loaded,sources_lock,verify_sources,need,ensure_isolated
import prospect_protocol as pc
import prospect_check as ck
import pack
import focus_value as fv

NAMES=('P180v-base','P180v-split','P222v-base','P230v-base','P230v-split',
       'P280v-base','P280v-split','P281v-split','P322v-split','P330v-base')


class Explorer:
    def __init__(self,j,seed=19,initial=None):
        self.j=j
        self.known=dict(initial or {})
        self.ids=pc.window(j)
        self.model=fv.Local(j,self.ids)
        self.catalog={i:pc.ps.alphabet(j,i)for i in self.ids}
        self.free=[i for i in self.ids if i not in self.known]
        self.mids=np.rint(j.target[self.free,2].astype(float)*pc.ps.period).astype(int)
        self.generator=np.random.default_rng(seed)
        self.cache={}
        self.read=set()
        self.model.radii[self.ids]=fv.R
        for i,code in self.known.items():
            self.model.prior[i]=self.model.delta*(code/fv.TICK-j.xyz[i,2])
        self.count=0

    def rank(self,q,n):
        key=tuple(map(int,q))
        item=self.cache.get(key)
        if item is not None and item[0]>=n:
            return item[1]
        self.model.prior[self.free]=self.model.delta*(np.asarray(q)/fv.TICK-self.j.xyz[self.free,2])
        score,x=self.model.problem(None,None,steps=n)
        self.cache[key]=(n,score)
        self.count+=1
        return score

    def seeds(self,trials):
        rng=self.generator
        hi=np.array([self.catalog[i][-1]for i in self.free])
        lo=np.array([self.catalog[i][0]for i in self.free])
        for k in (-1,0,1):
            yield (lo,self.mids,hi)[k+1].copy()
        xy=self.j.mm[self.free,:2]
        d=self.j.demand[self.free]
        v=(self.j.xyz[self.free,2]-self.j.xyz[self.free,2].mean())*1000
        for h in (*xy.T,d,v,np.linalg.norm(xy,axis=1)):
            for sign in (-1,1):
                yield np.where((h-h.mean())*sign>=0,hi,lo)
        for i in range(trials):
            codes=rng.integers(lo,hi+1)if i%2 else np.where(rng.integers(0,2,len(lo)),hi,lo)
            yield codes

    def score(self,key):
        q=np.array(key)
        full=dict(zip(self.free,map(int,q)))
        full.update(self.known)
        return dict(sorted(full.items()))

    def best(self,rounds=2,n=3,trials=28):
        seq=sorted([(self.rank(q,n),tuple(map(int,q)))for q in self.seeds(trials)],reverse=True)
        for _,key in seq[:rounds]:
            q=np.array(key)
            value=self.rank(q,n)
            for k in self.generator.permutation(len(q)):
                codes=self.catalog[self.free[k]]
                for code in [codes[0],codes[-1],(codes[0]+codes[-1])//2]:
                    alt=q.copy()
                    alt[k]=code
                    improved=self.rank(alt,n)
                    if improved>value+1.e-9:
                        q,value=alt,improved
        candidates=sorted(((r,k)for k,(m,r)in self.cache.items()if m>=n),reverse=True)
        return [(score,self.score(k))for score,k in candidates]


def check(j,current,query):
    need(set(query)==set(pc.window(j)))
    need(all(v in pc.ps.alphabet(j,i)for i,v in query.items()))
    try:
        return pc.ps.test(j,query,current,sides=512)
    except Exception:
        return dict(status='failure',trace=traceback.format_exc())


def challenge(j,current,initial=None):
    t=time.perf_counter()
    solver=Explorer(j,initial=initial)
    attempts=[]
    ranking=solver.best()
    first=time.perf_counter()
    for score,q in ranking[:3]:
        verified=check(j,current,q)
        attempts.append(dict(forecast=score,reply=list(q.items()),validation=verified))
        if verified['status']=='constructed':
            break
    return dict(attempts=attempts,cost=solver.count,seconds=[first-t,time.perf_counter()-first])


def run(root,dep,label):
    path=root/'prospect'/label
    need(label.startswith('possible_')and Path(label).name==label)
    path.mkdir()
    a=pc.io.unbox(HERE/'prospect.json.gz',ck.CHARTS)
    capture=pin(root/'prospect/intake_001/REGISTERED.json')
    need(capture['sha256']==a['source'])
    reg=loaded(capture)
    plan=save(path/'LOCK.json',dict(config=pin(HERE/'CONTINUATIONS.md'),methods=sources_lock(list(HERE.glob('*.py'))),
                order=NAMES,prior=ck.CHARTS,stamp=time.time_ns()))
    pc.ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    pc.ps.rt.cones.runtime(dep)
    output={}
    for k in NAMES:
        view=pc.ps.ic.inf.view(root,reg,k)
        j=pc.job(a,k)
        row=challenge(j,view)
        output[k]=save(path/(k+'.json'),row)
        print(k,row['cost'],np.round(row['seconds'],2),[(round(x['forecast'],5),x['validation']['status'])for x in row['attempts']],flush=True)
    verify_sources(loaded(plan)['methods'])
    raw=save(path/'SUMMARY.json',dict(lock=plan,records=output))
    pack.export(path/'possible.json.gz',dict(schema=1,units='metres',purpose='counterfactual',
                raw=raw['sha256'],catalog=ck.CHARTS,cases={k:loaded(v)for k,v in output.items()}))
    return pin(path/'possible.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
