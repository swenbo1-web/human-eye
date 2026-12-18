"""Operator for W. Execute after the three original arms and before unsealing."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,verify_sources,sources_lock,pin,need,save,verify,read,loaded,ensure_isolated
import prospect_names,prospect_clock
import prospect_owner as po
import lab,pack


def worker(root,dep,where,entry,portfolio,step,jobs):
    folder=where/('study_'+str(step))
    folder.mkdir()
    content=save(folder/'BATCH.json',jobs)
    msg=save(folder/'REQUEST.json',dict(charts=entry['charts'],registry=entry['registry'],portfolio=portfolio,
             arm='H'if step else '_',step=step,batch=content,issued_ns=time.time_ns()))
    verify_sources(entry['methods'])
    run=lab.python(folder,'solver',HERE/'alternate_worker.py',root,dep,verify(msg),msg['sha256'])
    if run['returncode']:
        print(verify(run['log']).read_text('utf8')[-1200:],flush=True)
    need(run['returncode']==0)
    verify_sources(entry['methods'])
    index=pin(folder/'OUTCOMES.json')
    post=loaded(index)
    need(post['request']==msg and set(post['outcomes'])==set(jobs))
    print('W',step,len(jobs),post['counts'],'elapsed',round(read(folder/'solver.receipt.json')['elapsed_s'],3),flush=True)
    return index


def execute(root,dep,pre,seal):
    base=root/'prospect'
    forecast=pin(base/'alternate_plans/ISSUED.json')
    h=base/'response_prospect'
    ref=pin(h/'SEALED.json')
    need(forecast['sha256']==pre and ref['sha256']==seal)
    prior=loaded(forecast)
    log=loaded(loaded(prior['raw'])['lock'])
    verify_sources(log['rules'])
    done=loaded(ref)
    conf=loaded(done['protocol'])
    need(conf['screen']==log['screen']and prior['time_ns']<=conf['stamp_ns'])
    need(not(h/'response_reveal').exists())
    verify_sources(conf['methods'])
    need(set(prior['windows'])<=set(log['stopped']))
    planned=prior['windows']
    loaded_gate=loaded(loaded(conf['screen'])['screen'])
    need(loaded_gate['disposition']==log['stopped'])
    out=base/'response_alternates'
    out.mkdir()
    methods=sources_lock(list(HERE.glob('*.py')))
    lock=save(out/'LOCK.json',dict(arm='W',history=ref,plan=forecast,methods=methods,start_ns=time.time_ns()))
    prospect_names.install()
    po.sensor.record=prospect_clock.duration
    issued=loaded(done['issued'])['cases']
    jobs={k:dict(source=issued[k]['file']['sha256'],history=[])for k in planned}
    elapsed=[]
    chain=[]
    at=time.perf_counter()
    for step in (0,1,4,16):
        tic=time.perf_counter()
        if step:
            jobs=po.additional(conf,'H',step,chain[-1],issued,out)
        if not jobs:
            break
        chain.append(worker(root,dep,out,conf,forecast,step,jobs))
        elapsed.append(time.perf_counter()-tic)
    need(not(h/'response_reveal').exists())
    verify_sources(methods)
    active=set(planned)
    for r in chain:
        cases=loaded(r)['outcomes']
        need(set(cases)==active)
        active={k for k,v in cases.items()if loaded(v)['next']['H']['decision']=='ask'}
    need(not active)
    return save(out/'FINISHED.json',dict(evidence=lock,chain=chain,elapsed_s=time.perf_counter()-at,
                seconds=elapsed,completed_ns=time.time_ns()))


if __name__=='__main__':
    ensure_isolated()
    print(execute(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),*sys.argv[3:]))
