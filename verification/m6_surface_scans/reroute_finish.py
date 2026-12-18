"""Additional posterior pressure after first plan. No score from the hidden trial is changed."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,save,loaded,read,sources_lock,verify_sources,ensure_isolated
import reroute as rr
from reroute import ps,inf,va,fm,pack,cc
import retrospective as rx
import verify_posterior as pv
import placement_run as second
import numpy as np

ARCHIVE='9fe60b057d3d48d3609bba0d3f6d687043aae3748b58989b9a932d945b40b796'


def inputs():
    a,js,names=rr.cases()
    rows=va.after.vr.io.unbox(HERE/'reroute.json.gz',ARCHIVE)['cases']
    need(set(names)==set(rows))
    return a,js,rows


def follow(k,j,t,row,view):
    prior=row['test']
    trials=[]
    base=va.inputs()[2][k]['tests']['addresses']
    y=va.after.vr.io.key(j.xyz,base['row']['key'])
    seed=(y.astype(float)-j.xyz[:,2])*j.sign*1000
    for level,steps in ((1,21),(2,16)):
        start=time.perf_counter()
        model=rx.Solve((j,j),(t,t),level,seed)
        plan=model.compute(steps)
        lower=fm.minimum(model.pricer.proof(plan['prices']),model.pricer.out)
        part=rr.answer(j,t,plan['ranked'][:16],view)
        note=dict(plan=plan,lower=lower,level=level,steps=steps,test=part,seconds=time.perf_counter()-start)
        trials.append(note)
        print(k,level,lower['minimum'],part['status'],round(note['seconds'],2),flush=True)
        if lower['minimum']>16 or part['status']=='constructed':
            break
        if level==1:
            sample=second.binary(model)
            note['binary']=sample
            if sample['indices']:
                candidate=rr.answer(j,t,sample['indices'],view)
                note['examined']=candidate
                print(k,sample['status'],len(sample['indices']),candidate['status'],flush=True)
                if candidate['status']=='constructed':
                    break
    return trials


def run(root,dep,label):
    ps.rt.cones.runtime(dep)
    ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    a,jobs,data=inputs()
    path=root/'prospect'/label
    need(Path(label).name==label and label.startswith('reroute_'))
    path.mkdir()
    reg=pin(root/'prospect/intake_001/REGISTERED.json')
    need(a['source']==reg['sha256'])
    unresolved=[k for k,r in data.items()if r['test']['status']!='constructed'and r['lower']['minimum']<=16]
    need(set(unresolved)=={'P171v-split','P230v-split'})
    lock=save(path/'LOCK.json',dict(order=unresolved,source=ARCHIVE,registry=reg,stamp_ns=time.time_ns(),
                                    method=sources_lock(list(HERE.glob('*.py')))))
    records={}
    for k in unresolved:
        j,t,tag=jobs[k]
        trials=follow(k,j,t,data[k],inf.view(root,loaded(reg),k))
        records[k]=save(path/(k+'.json'),dict(phase=tag,trials=trials))
    verify_sources(loaded(lock)['method'])
    raw=save(path/'CLOSED.json',dict(lock=lock,cases=records))
    pack.export(path/'reroute_finish.json.gz',dict(schema=1,units='metres',source=ARCHIVE,
               closed=raw['sha256'],cases={k:loaded(v)for k,v in records.items()}))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
