"""More expensive offline search. Does not change any prior result."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,pin,save,sources_lock,need,loaded,read,verify_sources
from possible_answers import Explorer,check,pc,ck,pack
from possible_refine import BASE

REF='c9fd6c3689ab6fe16fa2e8bc10f191b6419879c1f60614264bd21daacc22a209'
NAMES=('P280v-split','P330v-base','P280v-base')


def try_cell(root,a,reg,prior,new,k,gen):
    view=pc.ps.ic.inf.view(root,reg,k)
    j=pc.job(a,k)
    s=Explorer(j,seed=gen)
    now=time.perf_counter()
    rank=lambda key:s.rank(key,12)
    first=prior[k]['attempts']+new[k]['attempts']
    seen=set()
    for item in first:
        temp=dict(item['reply'])
        cell=tuple(temp[i]for i in s.ids)
        rank(cell)
        seen.add(cell)
    bottom=np.array([s.catalog[i][0]for i in s.ids])
    top=np.array([s.catalog[i][-1]for i in s.ids])
    g=s.generator
    result=[]
    for turn in range(5):
        if turn>=1:
            table=sorted(s.cache,key=rank,reverse=True)[:90]
            for _ in range(90):
                j1,j2=g.integers(len(table),size=2)
                x=np.where(g.integers(0,2,len(top))==1,table[j1],table[j2])
                r=1+turn%3
                dx=g.integers(-r,r+1,len(top))
                y=np.clip(x+dx,bottom,top)
                mask=g.random(len(top))<.17
                y[mask]=g.integers(bottom[mask],top[mask]+1)
                rank(y)
        else:
            for v in s.seeds(84):
                rank(v)
        table=sorted(s.cache,key=rank,reverse=True)
        q=np.array(table[0])
        if turn in (1,3):
            cand=[u for u in table if sum(abs(q-np.array(u))>=3)>=4]
            if cand:
                q=np.array(cand[0])
        for sweep in range(2):
            base=tuple(q)
            for i in g.permutation(16):
                if sweep==0:
                    opts=[bottom[i],top[i],s.mids[i],*g.integers(bottom[i],top[i]+1,size=3)]
                else:
                    opts=np.clip(q[i]+np.array([-3,-2,-1,1,2,3]),bottom[i],top[i])
                def score(val):
                    alt=q.copy()
                    alt[i]=val
                    return rank(alt)
                q[i]=max([q[i],*opts],key=score)
            if tuple(q)==base:
                break
        trial=sorted(s.cache,key=rank,reverse=True)
        key=next(x for x in trial if x not in seen)
        seen.add(key)
        answers=s.score(key)
        r=check(j,view,answers)
        print(k,turn,len(s.cache),rank(key),r['status'],r.get('upper',{}).get('upper',{}).get('upper_mm'),flush=True)
        result.append(dict(forecast=rank(key),reply=list(answers.items()),validation=r))
        if r['status']=='constructed':
            break
    return dict(count=len(s.cache),elapsed_s=time.perf_counter()-now,attempts=result)


def run(root,dep,folder):
    need(folder.startswith('possible_')and Path(folder).name==folder)
    path=root/'prospect'/folder
    path.mkdir()
    a=pc.io.unbox(HERE/'prospect.json.gz',ck.CHARTS)
    capture=pin(root/'prospect/intake_001/REGISTERED.json')
    need(capture['sha256']==a['source'])
    reg=loaded(capture)
    prior=pc.io.unbox(HERE/'possible.json.gz',BASE)['cases']
    source=pc.io.unbox(HERE/'refined.json.gz',REF)['cases']
    plan=save(path/'LOCK.json',dict(config=pin(HERE/'CONTINUATIONS.md'),methods=sources_lock(list(HERE.glob('*.py'))),
                order=NAMES,prior=ck.CHARTS,digests=[BASE,REF],stamp=time.time_ns()))
    pc.ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    pc.ps.rt.cones.runtime(dep)
    result={}
    for num,k in enumerate(NAMES):
        c=try_cell(root,a,reg,prior,source,k,536+num)
        result[k]=save(path/(k+'.json'),c)
    verify_sources(loaded(plan)['methods'])
    raw=save(path/'SUMMARY.json',dict(lock=plan,records=result))
    pack.export(path/'extra_possible.json.gz',dict(schema=1,units='metres',purpose='counterfactual',
                raw=raw['sha256'],catalog=REF,cases={k:loaded(v)for k,v in result.items()}))
    return pin(path/'extra_possible.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
