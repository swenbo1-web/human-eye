"""Blinded X acquisition. Z uses H internally and gets its own independent requests.

The gate consumes only the named nominal chart. A full non-skipped zero-question
assessment is rebuilt under Z in a new worker. C/H reuse their common prior.
All movement tests remain unchanged. There is no Blender editing of a source.
"""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,pin,read,loaded,save,need,verify,verify_sources
import later_inputs as pi
import prospect_owner as po
import prospect_protocol as pc
import prospect_names
import prospect_clock
import fast_run
import audit_fast
import lab

METHODS=('C','H','Z')
RUNS=(('H','Z','C'),('Z','H','C'),('C','H','Z'))


def nominal(root,sub,digest,stamp):
    pi.use()
    prospect_names.install()
    po.sensor.record=prospect_clock.duration
    seed=pin(root/'prospect/validation/SELECTION_LOCK.json')
    need(seed['sha256']==stamp and loaded(seed)['seed']==pi.SEED)
    po.LOCK=stamp
    po.SITES=pin(root/'prospect/validation/specimens/SITES.json')['sha256']
    info=po.open_nominal(root,sub,digest)
    need(info['prior']==seed and root.name=='x')
    return info


def prepare(root,dep,sub,digest,stamp):
    info=nominal(root,sub,digest,stamp)
    folder=root/'prospect'
    gate=folder/'screen_001'
    proof=fast_run.screen(verify(info['charts']),digest,dep,gate)
    report=loaded(proof)
    item=report['pack']
    before=time.perf_counter()
    audit=audit_fast.check(verify(info['charts']),digest,verify(item),item['sha256'])
    elapsed=time.perf_counter()-before
    need(set(audit['bounds_pm'])==set(report['disposition']))
    return save(gate/'APPROVED.json',dict(screen=proof,trial=info,cost=elapsed,
               independent=audit,approved_ns=time.time_ns()))


def worker(root,dep,where,info,arm,step,jobs):
    folder=where/('study_'+str(step)+arm)
    folder.mkdir()
    content=save(folder/'BATCH.json',jobs)
    msg=save(folder/'REQUEST.json',dict(charts=info['charts'],registry=info['registry'],arm=arm,step=step,
             batch=content,issued_ns=time.time_ns()))
    verify_sources(info['methods'])
    run=lab.python(folder,'solver',HERE/'later_worker.py',root,dep,verify(msg),msg['sha256'])
    if run['returncode']:
        print(verify(run['log']).read_text('utf8')[-1400:],flush=True)
    need(run['returncode']==0)
    verify_sources(info['methods'])
    index=pin(folder/'OUTCOMES.json')
    post=loaded(index)
    need(post['request']==msg and set(post['outcomes'])==set(jobs))
    print(where.name,arm,step,len(jobs),post['counts'],'elapsed',round(read(folder/'solver.receipt.json')['elapsed_s'],3),flush=True)
    return index


def experiment(root,dep,sub,digest,stamp,pre):
    info=nominal(root,sub,digest,stamp)
    screen=pin(root/'prospect/screen_001/APPROVED.json')
    need(screen['sha256']==pre)
    ready=loaded(screen)
    for k,v in ready['trial'].items():
        if k not in ('stamp_ns','methods'):
            need(v==info[k])
    verify_sources(ready['trial']['methods'])
    gate=loaded(ready['screen'])
    stop=set(gate['disposition'])
    need(stop==set(ready['independent']['bounds_pm'])and stop<=set(info['order']))
    out=root/'prospect'/'response_prospect'
    out.mkdir()
    other=out/'independent_z'
    other.mkdir()
    stamp=save(out/'LOCK.json',dict(info,screen=screen,orderings=RUNS))
    base=time.perf_counter()
    issued=po.make(root,out,info)
    cases=loaded(issued)['cases']
    need(set(cases)==set(info['order']))
    init={k:dict(source=r['file']['sha256'],history=[])for k,r in cases.items()}
    events=[]
    def run(code,step,fn):
        t=time.perf_counter()
        ret=fn()
        events.append(dict(code=code,step=step,receipt=ret,seconds=time.perf_counter()-t))
        return ret
    main=run('CH',0,lambda:worker(root,dep,out,info,'_',0,init))
    short=run('Z',0,lambda:worker(root,dep,other,info,'_',0,{k:v for k,v in init.items() if k not in stop}))
    chains={'C':[main],'H':[main],'Z':[short]}
    for sequence,level in zip(RUNS,pc.early.STAGES,strict=True):
        for key in sequence:
            where=other if key=='Z'else out
            arm='H'if key=='Z'else key
            def visit():
                batch=po.additional(info,arm,level,chains[key][-1],cases,where)
                if batch:
                    return worker(root,dep,where,info,arm,level,batch)
            res=run(key,level,visit)
            if res:
                chains[key].append(res)
            save(where/('STAGE_'+key+str(level)+'.json'),dict(status=events[-1],chain=chains[key]))
    for code in METHODS:
        arm='H'if code=='Z'else code
        opened=set(info['order'])-(stop if code=='Z'else set())
        for item in chains[code]:
            outcomes=loaded(item)['outcomes']
            need(set(outcomes)==opened)
            opened={k for k,v in outcomes.items()if loaded(v)['next'][arm]['decision']=='ask'}
        need(not opened)
    verify_sources(info['methods'])
    return save(out/'SEALED.json',dict(protocol=stamp,issued=issued,elapsed_s=time.perf_counter()-base,
                events=events,policies=chains,finished_ns=time.time_ns()))


if __name__=='__main__':
    ensure_isolated()
    mode,root,dep,*args=sys.argv[1:]
    print({'gate':prepare,'trial':experiment}[mode](Path(root).resolve(strict=True),Path(dep).resolve(strict=True),*args))
