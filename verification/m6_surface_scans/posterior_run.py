"""How much of the gap can be attributed to placement? No new trial or live questions."""
from pathlib import Path
from collections import Counter
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,loaded,read,pin,sources_lock,verify_sources,ensure_isolated
import conditional_cost as cc
import factor_min as fm
import verify_limits as vl
import pack

inf=vl.inf
vm=inf.vm
rt=inf.rt
CHECK='02e73711381bd8422af7e15c69504a914d8b8802a08e7ccd9e8bbb5b7f929e87'


def settings(root,dep,label):
    rt.intake.install(read(root/'runtime/DEPLOY.json'))
    rt.cones.runtime(dep)
    path=root/'museum'/label
    need(Path(label).name==label and label.startswith('posterior_'))
    path.mkdir()
    checks=pin(root/'LIMIT_RECHECK.json')
    need(checks['sha256']==CHECK)
    a,b=vm.inputs()
    group=loaded(checks)['cases']
    names=[k for k in a['ordered']if group[k]['addresses']['status']=='constructed']
    need(len(names)==9)
    d=read(root/'museum/response_museum/LOCK.json')
    registry=loaded(d['registration'])
    need(a['source']==d['registration']['sha256'])
    lock=save(path/'LOCK.json',dict(prior=checks,targets=vm.MEASUREMENTS,order=names,start_ns=time.time_ns(),
              scripts=sources_lock([HERE/'POSTERIOR.md']+list(HERE.glob('*.py')))))
    return a,b,names,registry,lock,path


def answer(jobs,truth,points,current,facets=512):
    nodes=list(points)
    t=time.perf_counter()
    need(len(set(nodes))==len(nodes) and set(nodes)<=set(inf.choices(jobs)))
    center=inf.read_at(jobs,truth,nodes)
    m=rt.fr.reading(center,nodes,rt.R)
    result=inf.solve(m,current,facets)
    return dict(status=rt.gate(result),ids=nodes,decision=result,elapsed_s=time.perf_counter()-t)


def run(root,dep,label):
    a,b,names,reg,lock,path=settings(root,dep,label)
    counters=[Counter(),Counter()]
    records={}
    for k in names:
        current=inf.view(root,reg,k)
        jobs,truth=inf.setup(a,b,k)
        entries=[]
        for idx,(level,num)in enumerate(((1,14),(2,13))):
            t=time.perf_counter()
            engine=cc.Propose(jobs,truth,level)
            plan=engine.compute(num)
            costs=engine.pricer.terms(plan['prices'])
            dual=fm.minimum(costs,engine.pricer.out)
            elapsed=time.perf_counter()-t
            test=answer(jobs,truth,plan['ranked'][:16],current)
            counters[idx][test['status']]+=1
            entries.append(dict(level=level,steps=num,plan=plan,proof=dual,test=test,elapsed_s=elapsed))
            print(k,level,dual['minimum'],len(plan['weights']),test['status'],round(elapsed,3),flush=True)
        records[k]=save(path/(k+'.json'),dict(results=entries))
    verify_sources(loaded(lock)['scripts'])
    mark=save(path/'RESULTS.json',dict(lock=lock,records=records,counts=counters))
    pack.export(path/'posterior.json.gz',dict(schema=1,units='metres',source=mark['sha256'],
          cases={k:loaded(r)['results']for k,r in records.items()},prior=CHECK))
    return mark


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
