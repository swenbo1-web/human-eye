"""Post hoc paired mechanism check on the exact admitted geometry. No repeated original trial."""
import sys
import time
import traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import (HERE,ensure_isolated,save,need,pin,verify,loaded,read,HERE as V,
                   sources_lock,verify_sources)
import lab
import normal_run
from cross_factory import design


def freeze(root):
    original=pin(root/'face01/MEASURED.json')
    hold=pin(root/'challenge/recovery01/results/PREDICTIONS.json')
    need(original['sha256']=="852003ef08d76e26b349e226ef923e04a11c446d615f1786aa06e18f60e3222d")
    need(hold['sha256']=="f8eee7db617af24a8a96ec84b5eecca30e044f207fc93b076f2b9910ef8d3738")
    files=normal_run.method()
    files.update(sources_lock(HERE/f for f in (
       'CROSSOVER.md','cross_inputs.py','cross_factory.py','registry.py','shape.py','intake.py')))
    plans={}
    for site,record in sorted({**loaded(original)['sites'],**loaded(hold)['sites']}.items()):
        study=loaded(record)
        if study["status"]!="checked":
            continue
        known=study.get("post",study)
        need(known['D']['can_reach'] in ('constructive','excluded'))
        folder=root/("transfer" if site[0]=="H" else "challenge" if site[0]=="J" else "")
        src=folder/'trial01'/site/'sources'
        stage=read(src/'BUILD_PLAN.json')
        prior="T" if site[0]=="J" else "Q"
        roles=dict(current='current',base='Q' if prior=='T' else 'T',ellipse='E',modulated='W')
        obj={k:read(src/r/'SOURCE.json') for k,r in [('current','current'),('historical','base')]}
        plan=dict(stage,shapes=list(roles),roles=roles,prior=prior,original=obj,scope=pin(src/'SCOPE.json'),
                  factory=pin(HERE/'cross_factory.py'),admitted=record)
        plan.pop("formula",None)
        design(plan)
        plans[site]=plan
    need(len(plans)==31)
    out=root/'crossover'
    out.mkdir()
    return save(out/'LOCK.json',dict(source=[original,hold],sites=plans,files=files,
             label="mechanism_only",time_ns=time.time_ns()))


def one(out,site,spec):
    folder=out/site
    folder.mkdir()
    src=folder/'sources'
    src.mkdir()
    t=time.perf_counter()
    stage="build"
    record={}
    try:
        record["build"]=save(src/'BUILD_PLAN.json',spec)
        launch=lab.batch(src,"factory",spec["binary"],verify(spec["factory"]),src,record["build"]["sha256"])
        record["closed"]=save(src/'CLOSED.json',launch)
        stage="registration"
        reg=lab.python(folder,"register",V/'registry.py',folder,record["build"]["sha256"])
        need(reg["returncode"]==0,stage)
        record['plans']=pin(folder/'plans/INDEX.json')
        stage="native_measurement"
        record["receipts"]=dict(base=lab.capture(folder,record,'base'))
        stage="closed"
    except (OSError,ValueError) as exc:
        record['error']=str(exc)
        traceback.print_exc()
    return save(folder/'RAW.json',dict(record,stage=stage,elapsed_s=time.perf_counter()-t))


def measure(root,h,min_index,max_index):
    out=root/'crossover'
    lock=pin(out/'LOCK.json')
    need(lock["sha256"]==h)
    meta=loaded(lock)
    verify_sources(meta["files"])
    a,b=int(min_index),int(max_index)
    need(1<=a<=b<=len(meta['sites']))
    values={}
    for site in sorted(meta['sites'])[a-1:b]:
        ref=one(out,site,meta["sites"][site])
        values[site]=ref
        q=loaded(ref)
        print(site,q['stage'],round(q['elapsed_s'],2),flush=True)
        if q['stage']!='closed':
            break
    verify_sources(meta["files"])
    return save(out/('batch_%02d_%02d.json'%(a,b)),dict(results=values,lock=lock))


if __name__=="__main__":
    ensure_isolated()
    mode,directory,*args=sys.argv[1:]
    print(dict(freeze=freeze,measure=measure)[mode](Path(directory).resolve(strict=True),*args))
