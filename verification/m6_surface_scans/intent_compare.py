"""Isolating the price of target ambiguity from that of sparse metric information."""
from pathlib import Path
from collections import Counter
import sys,time,traceback
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,save,HERE,pin,loaded,read,sources_lock,verify_sources,ensure_isolated
import information as inf
import museum_plan as mp
import pack

vm=inf.vm
rt=inf.rt
MODES=('prior','center','admissible','complete')
PLACED='fafedb83d81ef0793b14b58d484e98ed8c1280aca74cce4379f216ce9013f0c1'


def setup(a,b,k):
    jobs,truth=inf.setup(a,b,k)
    q=b['cases'][k]['arms']['C']
    need(len(q)==1)
    raw=q[0]['response']
    ids=raw['ticket']['ids']
    need(ids==inf.nr.ranks(jobs,[])['nearest'][:16])
    from_host=rt.pending(jobs,raw['values'],raw['ticket'])
    calc=inf.read_at(jobs,truth,ids)
    need(all(np.array_equal(h.target,v.target)for h,v in zip(from_host,calc)))
    return jobs,truth,ids,from_host


def state(bundle,s,mode):
    jobs,truth,ids,readback=bundle
    need(s in (0,1)and mode in MODES)
    j=jobs[s]
    actual=(truth[s],)*2
    if mode=='complete':
        return sorted(set(j.patch.ravel().tolist())),actual,actual
    if mode=='prior':
        return [],(j,)*2,actual
    if mode=='center':
        return ids,(readback[s],)*2,actual
    pts=inf.choices(jobs)
    return pts,inf.read_at((j,)*2,actual,pts),actual


def attempt(bundle,s,mode,view):
    t=time.perf_counter()
    ids,ctx,_=state(bundle,s,mode)
    if mode=='complete':
        raw=mp.oracle(ctx,view)
        report=dict(row=raw,status=raw['status'])
    else:
        raw=rt.replan(ctx,ids,view)
        report=dict(row=raw,status=rt.gate(raw))
        if report['status']=='unknown'and 'key' in raw:
            m=rt.fr.reading(ctx,ids,rt.R)
            add=mp.hp.tighten(m,raw,view,rt.R)
            report.update(status=add['status'],supplement=add)
    return dict(**report,locations=ids,seconds=time.perf_counter()-t)


def run(root,dep,label):
    rt.intake.install(read(root/'runtime/DEPLOY.json'))
    rt.cones.runtime(dep)
    path=root/'museum'/label
    need(Path(label).name==label and label.startswith('intent_'))
    path.mkdir()
    a,b=vm.inputs()
    previous=pin(root/'PLACEMENT_RECHECK.json')
    need(previous['sha256']==PLACED)
    origin=read(root/'museum/response_museum/LOCK.json')['registration']
    need(origin['sha256']==a['source'])
    registry=loaded(origin)
    stamp=save(path/'LOCK.json',dict(prior=previous,order=a['ordered'],response=vm.MEASUREMENTS,
          registration=origin,methods=sources_lock([HERE/'INTENT.md']+list(HERE.glob('*.py'))),
          time_ns=time.time_ns(),blinded=False))
    counts={mode:Counter()for mode in MODES}
    data={}
    for i,k in enumerate(a['ordered']):
        current=inf.view(root,registry,k)
        bundle=setup(a,b,k)
        rows=[]
        for s in (0,1):
            results={}
            for mode in MODES:
                try:
                    rec=attempt(bundle,s,mode,current)
                except (ValueError,ArithmeticError,RuntimeError)as e:
                    rec=dict(status='failure',exception=str(e),info=traceback.format_exc())
                counts[mode][rec['status']]+=1
                results[mode]=rec
            rows.append(results)
        data[k]=save(path/(k+'.json'),dict(sides=rows))
        print(i+1,k,' '.join(''.join(x[mode]['status'][0]for x in rows)for mode in MODES),flush=True)
    verify_sources(loaded(stamp)['methods'])
    mark=save(path/'RESULTS.json',dict(cases=data,counts=counts,lock=stamp))
    compact={k:loaded(row)['sides']for k,row in data.items()}
    for item in compact.values():
        for group in item:
            for row in group.values():
                row.pop('info',None)
    print(counts)
    pack.export(path/'intent.json.gz',dict(schema=1,units='metres',placed=PLACED,old=vm.MEASUREMENTS,
           source=mark['sha256'],cases=compact))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
