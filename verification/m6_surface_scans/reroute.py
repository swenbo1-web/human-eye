"""Posterior location test on one known goal. All responses have already been revealed."""
from pathlib import Path
import sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,save,loaded,read,sources_lock,verify_sources,ensure_isolated
import conditional_cost as cc
import factor_min as fm
import verify_after as va
from verify_after import inf,ps
import pack


def cases():
    a,jobs,data=va.inputs()
    tasks=[k for k in a['ordered'] if k in jobs and data[k]['tests']['addresses']['status']=='constructed']
    need(len(tasks)==11)
    return a,jobs,tasks


def answer(j,t,loc,current):
    q=va.after.readings(j,t)
    need(len(loc)==len(set(loc))and set(loc)<=set(q))
    ans={i:q[i]for i in loc}
    v=ps.test(j,ans,current)
    return dict(v,locations=loc)


def run(root,dep,label):
    ps.rt.cones.runtime(dep)
    ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    a,jobs,order=cases()
    path=root/'prospect'/label
    need(Path(label).name==label and label.startswith('reroute_'))
    path.mkdir()
    registry=pin(root/'prospect/intake_001/REGISTERED.json')
    need(a['source']==registry['sha256'])
    lock=save(path/'LOCK.json',dict(goal=pin(HERE/'AFTER_STOP.md'),order=order,settings=[1,14],
          registry=registry,original=va.ARCHIVE,stamp_ns=time.time_ns(),method=sources_lock(list(HERE.glob('*.py')))))
    records={}
    for k in order:
        start=time.perf_counter()
        j,t,status=jobs[k]
        p=cc.Propose((j,j),(t,t),1)
        plan=p.compute(14)
        q=fm.minimum(p.pricer.terms(plan['prices']),p.pricer.out)
        duration=time.perf_counter()-start
        view=inf.view(root,loaded(registry),k)
        probe=plan['ranked'][:16]
        test=answer(j,t,probe,view)
        print(k,status,q['minimum'],len(plan['weights']),test['status'],round(duration,2),flush=True)
        records[k]=save(path/(k+'.json'),dict(origin=status,plan=plan,lower=q,test=test,search_s=duration))
    verify_sources(loaded(lock)['method'])
    raw=save(path/'SCORE.json',dict(cases=records,lock=lock))
    pack.export(path/'reroute.json.gz',dict(schema=1,units='metres',stage='after_reveal',
        lock=raw['sha256'],cases={k:loaded(v)for k,v in records.items()}))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
