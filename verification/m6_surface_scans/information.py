"""Retrospective value of *all* admissible answers. No selection policy sees these arrays."""
from pathlib import Path
from collections import Counter
from fractions import Fraction as F
import sys,time,traceback
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,read,save,pin,loaded,verify,ensure_isolated,sources_lock,verify_sources
import museum_plan as mp
import museum_worker as mw
import verify_museum as vm
import validation_run as va
import next_read as nr
import response_trial as rt
import verify_band as vb
import transition_search as tr
import pack

CHECK='f184f51e211c6693310982c4044d5f45198e941b7ed7a59cd58e608db5569d10'
SCOPES=('addresses','exact_addresses','whole')


def setup(assets,data,k):
    jobs=mw.jobs(assets,k)
    truth=vm.actual(k,jobs,data['salt'],data['heldout'][k])
    return jobs,truth


def choices(jobs):
    return nr.available(jobs,[])


def read_at(jobs,truth,nodes,exact=False):
    raw=[]
    for j,t in zip(jobs,truth,strict=True):
        z=t.target[nodes,2]
        value=z if exact else np.rint(z*mp.PERIOD)/mp.PERIOD
        raw.append(rt.adjusted(j,nodes,value))
    return tuple(raw)


def ranges(jobs,truth,scope):
    need(scope in SCOPES)
    if scope=='whole':
        ids=np.flatnonzero(jobs[0].moving).tolist()
    else:
        ids=choices(jobs)
    exact=scope=='exact_addresses'
    asked=read_at(jobs,truth,ids,exact)
    if exact:
        return ids,rt.cb.Band(asked,ids)
    return ids,rt.fr.reading(asked,ids,rt.R)


def view(root,registry,k):
    q=loaded(registry['cases'][k.split('-')[0]])['intake']
    return va.reopen(q['origin'])[0]


def solve(m,current,facets=512):
    z=rt.br.attempt(m,current,facets)
    if z['status']=='unknown'and 'key'in z:
        if type(m)is not rt.cb.Band:
            z['adverse']=rt.rc.test(m.jobs,sorted(m.known),rt.R,z)
    return z


def run(root,dep,label):
    need(Path(label).name==label and label.startswith('limit_'))
    start=time.perf_counter()
    path=root/'museum'/label
    path.mkdir()
    check=pin(root/'MUSEUM_RECHECK.json')
    need(check['sha256']==CHECK)
    assets,data=vm.inputs()
    s=loaded(check)
    d=read(root/'museum/response_museum/LOCK.json')
    registry=loaded(d['registration'])
    need(assets['source']==d['registration']['sha256'])
    rt.intake.install(read(root/'runtime/DEPLOY.json'))
    rt.cones.runtime(dep)
    lock=save(path/'LOCK.json',dict(confirmed=check,prior=vm.MEASUREMENTS,
              methods=sources_lock([HERE/'INFORMATION_LIMIT.md']+list(HERE.glob('*.py'))),
              stamp_ns=time.time_ns()))
    all_cases={}
    sums={g:Counter()for g in SCOPES}
    for k in assets['ordered']:
        oracle=s['cases'][k]['oracle']['status']
        if oracle=='excluded':
            all_cases[k]={'complete_target_already_excluded':True}
            for v in sums.values():
                v['excluded_by_truth']+=1
            continue
        now=view(root,registry,k)
        jobs,truth=setup(assets,data,k)
        rows={}
        for role in SCOPES:
            t=time.perf_counter()
            idx,m=ranges(jobs,truth,role)
            try:
                reply=solve(m,now)
                result=rt.gate(reply)
            except (ValueError,ArithmeticError,RuntimeError)as err:
                reply=dict(status='unverified',reason=type(err).__name__+' '+str(err))
                result='unverified'
                save(path/(k+role+'_TRACE.json'),dict(trace=traceback.format_exc()))
            rows[role]=dict(ids=idx,result=reply,status=result,elapsed_s=time.perf_counter()-t)
            sums[role][result]+=1
        print(k,{h:w['status']for h,w in rows.items()},flush=True)
        all_cases[k]=dict(details=save(path/(k+'.json'),rows))
    verify_sources(loaded(lock)['methods'])
    print(sums)
    finish=save(path/'RESULTS.json',dict(method=lock,rows=all_cases,summary=sums,seconds=time.perf_counter()-start))
    pack.export(path/'limits.json.gz',dict(measurements=vm.MEASUREMENTS,source=finish['sha256'],
             cases={k:loaded(item['details'])for k,item in all_cases.items()if 'details'in item}))
    return finish


if __name__=='__main__':
    ensure_isolated()
    args=sys.argv
    print(run(Path(args[1]).resolve(strict=True),Path(args[2]).resolve(strict=True),args[3]))
