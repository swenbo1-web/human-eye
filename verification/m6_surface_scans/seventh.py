"""Offline enumeration. Only the sensor uses the full truth. All answers are retrospective."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,loaded,read,save,need,ensure_isolated,sources_lock,verify_sources
import next_read as nr
import response_trial as rt
import response_oracle as ro
import response_score as rs
import height_proof as hp
import pack


def emit(trial,ids):
    # Only a list of scalar pairs leaves the simulated sensor.
    ans=[]
    for j in trial:
        ans.append([round(F(float(j.target[i,2]))*2**20)for i in ids])
    return ans


def supply(jobs,ids,obs):
    out=[]
    for j,p in zip(jobs,obs,strict=True):
        z=[]
        for i,tick in zip(ids,p,strict=True):
            h=F(tick,2**20)
            need(abs(F(float(j.target[i,2]))-h)*1000+rt.R<=rt.cb.EPS)
            z.append(float(h))
        out.append(rt.adjusted(j,ids,z))
    return tuple(out)


def try_one(estimated,ids,current):
    row=rt.replan(estimated,ids,current)
    if rt.gate(row)=='unknown'and 'key'in row:
        m=rt.fr.reading(estimated,ids,rt.R)
        certificate=hp.tighten(m,row,current,rt.R)
        return dict(status=certificate['status'],original=row,supplement=certificate)
    return dict(status=rt.gate(row),original=row)


def run(root,dep,folder,reuse=''):
    need(Path(folder).name==folder and folder.startswith('seventh_'))
    out=root/folder
    rt.cones.runtime(dep)
    rt.intake.install(read(root/'runtime/DEPLOY.json'))
    view=rt.u.snapshot(root,rt.TAG)
    inputs=rt.io.unbox(HERE/'responses.json.gz',ro.HASH)['cases']
    jobs,_=rt.baseline()
    ids=rt.IDS
    all_ids=nr.available(jobs,ids)
    cases=sorted([k for k,r in inputs.items()if rt.gate(r['predicted']['intervals'])=='excluded'])
    need(len(all_ids)==52 and len(cases)==13)
    if not reuse:
        out.mkdir()
        lock=save(out/'LOCK.json',dict(posthoc=True,study=ro.HASH,start_ns=time.time_ns(),
              methods=sources_lock([HERE/'SEVENTH.md']+list(HERE.glob('*.py'))),
              cases=cases,additional=all_ids))
    else:
        lock=pin(out/'LOCK.json')
        need(lock['sha256']==reuse)
    rules=loaded(lock)['methods']
    verify_sources(rules)
    trials={}
    start=time.perf_counter()
    for k in cases:
        t=inputs[k]
        truth=rs.realized(jobs,t['truth'])
        need(emit(truth,ids)==[a['values']for a in t['inputs']['values']['answers']])
        results={}
        for i in all_ids:
            chosen=ids+[i]
            obs=emit(truth,chosen)
            area=out/(k+'_'+str(i)+'.json')
            if area.exists() and reuse:
                item=read(area)
                need(item['additional']==i and item['case']==k and item['ticks']==obs)
            else:
                a=time.perf_counter()
                estimated=supply(jobs,chosen,obs)
                q=try_one(estimated,chosen,view)
                item=dict(additional=i,case=k,ticks=obs,elapsed_s=time.perf_counter()-a,result=q)
                save(area,item)
            results[str(i)]=pin(area)
        trials[k]=results
        print(k,Counter(loaded(p)['result']['status']for p in results.values()),
              round(time.perf_counter()-start,2),flush=True)
    verify_sources(rules)
    rec=save(out/'ALL.json',dict(lock=lock,rows=trials))
    pack.export(out/'seven.json.gz',dict(schema=1,units='metres',source=rec['sha256'],
                previous=ro.HASH,cases={k:{i:loaded(p)for i,p in t.items()}for k,t in trials.items()}))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),*sys.argv[3:])
