"""Exploratory replay only. Uses the known M set to design future conditional questions."""
from pathlib import Path
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,read,loaded,pin,need,sources_lock,verify_sources,ensure_isolated
import pivot_scan as ps
import posterior_run as pr
import prune

ic=ps.ic


def trial(root,dep,label,option):
    need(label.startswith('prune_')and Path(label).name==label)
    dst=root/'museum'/label
    dst.mkdir()
    a,b,cases=ps.vi.inputs()
    check=pin(root/'INTENT_RECHECK.json')
    need(check['sha256']==ps.MARK)
    summary=loaded(check)['cases']
    order=[(k,s)for k in a['ordered'] for s in (0,1)if
              summary[k]['complete'][s]['status']=='constructed'and
              summary[k]['prior'][s]['status']!='constructed']
    need(len(order)==36)
    origin=read(root/'museum/response_museum/LOCK.json')['registration']
    registry=loaded(origin)
    ic.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    ic.rt.cones.runtime(dep)
    stamp=save(dst/'LOCK.json',dict(methods=sources_lock(list(HERE.glob('*.py'))),stamp_ns=time.time_ns(),
          developer='after_reveal',order=order,option=option,prior=check))
    data={}
    count=Counter()
    for k,s in order:
        j,t=ic.inf.setup(a,b,k)
        view=ic.inf.view(root,registry,k)
        nodes=ic.inf.choices(j)
        if option=='blend':
            prior=prune.order(j[s],nodes)
        else:
            from prune_alternate import design
            prior=design(j[s],nodes,option)
        ids=prior['ids']
        need(len(set(ids))==len(ids)==16 and set(ids)<=set(nodes))
        t0=time.perf_counter()
        ctx=ic.inf.read_at((j[s],)*2,(t[s],)*2,ids)
        result=ic.attempt(((j[s],)*2,(t[s],)*2,ids,ctx),0,'center',view)
        old=summary[k]['center'][s]['status']
        new=result['status']
        count[(old,new)]+=1
        name=k+'_'+str(s)
        data[name]=save(dst/(name+'.json'),dict(plan=prior,record=result,prior=old))
        print(name,old[0]+new[0],round(prior['seconds'],3),round(time.perf_counter()-t0,3),flush=True)
    verify_sources(loaded(stamp)['methods'])
    print(save(dst/'RESULTS.json',dict(lock=stamp,records=data,
             totals={u+'-'+v:q for (u,v),q in count.items()})))
    print(count)


if __name__=='__main__':
    ensure_isolated()
    trial(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),*sys.argv[3:])
