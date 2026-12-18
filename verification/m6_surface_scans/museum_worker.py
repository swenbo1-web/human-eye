"""Numerical worker. Never opens the private challenge targets, other replies, or hidden seed."""
from pathlib import Path
from collections import Counter
import sys,time,traceback
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,read,save,pin,loaded,verify,ensure_isolated
import museum_plan as mp
import proof_io as io
import validation_run as va
import cones,intake


def jobs(snapshot,k):
    a,s=k.split('-')
    world=snapshot['worlds'][a]
    need(snapshot['pairs'][k]==['base',s])
    return tuple(io.parse(world,t)for t in ('base',s))


def perform(mode,src,v,key,payload,view):
    if mode=='base':
        return mp.decide(v,None,view)
    if mode=='select':
        return mp.location(v,key.split('~')[1],payload)
    if mode=='decide':
        return mp.decide(v,payload,view)
    raise ValueError(mode)


def run(src,dep,rec):
    d=Path(rec['path']).parent
    lock=loaded(rec)
    raw=io.unbox(verify(lock['charts']),lock['charts']['sha256'])
    mode=lock['mode']
    work=loaded(lock['worklist'])
    need(mode in ('base','select','decide'))
    need(raw['source']==lock['registration']['sha256'])
    cones.runtime(dep)
    if mode!='select':
        world=loaded(lock['registration'])
        intake.install(read(src/'runtime/DEPLOY.json'))
    table={}
    start=time.perf_counter()
    prev=None
    for code,token in work.items():
        need(Path(code).name==code)
        save_as=d/(code+'.json')
        name=code.split('~')[0]
        a=name.split('-')[0]
        if prev!=name:
            v=jobs(raw,name)
            view=None
            if mode!='select':
                q=loaded(world['cases'][a])['intake']
                view,_,_=va.reopen(q['origin'])
                need(np.array_equal(v[0].xyz,view.world))
            prev=name
        p=None if token is None else loaded(token)
        if save_as.exists():
            need(read(save_as)['request']==rec)
            table[code]=pin(save_as)
            continue
        t=time.perf_counter()
        try:
            data=perform(mode,src,v,code,p,view)
        except (ValueError,ArithmeticError,RuntimeError,AssertionError,np.linalg.LinAlgError)as exc:
            data=dict(status='unverified',error=type(exc).__name__+': '+str(exc))
            save(d/(code+'_TRACE.json'),dict(trace=traceback.format_exc()))
        record=dict(request=rec,code=code,seconds=time.perf_counter()-t,result=data)
        table[code]=save(save_as,record)
        print(code,record['result']['status'],round(record['seconds'],3),flush=True)
    summary=Counter(loaded(p)['result']['status']for p in table.values())
    save(d/'OUTCOMES.json',dict(request=rec,ordered=table,duration=time.perf_counter()-start,
              summary=summary,closed_ns=time.time_ns()))


if __name__=='__main__':
    ensure_isolated()
    argv=sys.argv
    src=pin(argv[3])
    need(src['sha256']==argv[4])
    run(Path(argv[1]).resolve(strict=True),Path(argv[2]).resolve(strict=True),src)
