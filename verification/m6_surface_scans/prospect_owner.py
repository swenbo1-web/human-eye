"""Prepare P. Each horizon locks its additional requests before the cold read.

This is a local research blinding scheme, not a security boundary. Workers are
fed only the named stream, its receipts, the nominal chart and current scene.
The owner alone handles the hidden files and salt until final decisions close.
"""
from pathlib import Path
import sys,secrets,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,loaded,save,read,pin,need,verify,encoded,hashed,verify_sources,ensure_isolated
import prospect_inputs as pi
import prospect_protocol as pc
import response_run as sensor
import lab

LOCK='c1fb44eded98065a0ff3b71ad903793e59fef246336a6229c7f759fa4b4327a0'
SITES='dc8e4f114c03266de8a6b37ca163a38628aadb596e95b98c196630e6d81d7e00'


def open_nominal(root,sub,digest):
    need(Path(sub).name==sub and sub.startswith('intake_'))
    home=root/'prospect'
    path=home/sub
    chart=pin(path/'prospect.json.gz')
    need(chart['sha256']==digest)
    a=pc.io.unbox(verify(chart),digest)
    registered=pin(path/'REGISTERED.json')
    need(registered['sha256']==a['source'])
    reg=loaded(registered)
    need(reg['selected']==a['ordered'] and len(reg['cases'])==pi.TOTAL*3)
    note=loaded(reg['lock'])
    verify_sources(note['files'])
    need(a['measurements']==note['measured']['sha256'])
    origin=loaded(loaded(note['measured'])['lock'])
    verify_sources(origin['files'])
    need(origin['assignment']['sha256']==SITES)
    seed=loaded(origin['assignment'])['lock']
    need(seed['sha256']==LOCK)
    plan=loaded(seed)
    verify_sources(plan['files'])
    need(pin(home/'PRIVATE.json')['sha256']==plan['secret_sha256'])
    return dict(charts=chart,registry=registered,prior=seed,blender=loaded(plan['runtime'])['blender'],
                methods=pi.tools(),order=a['ordered'],stamp_ns=time.time_ns())


def make(root,out,info):
    salt=read(root/'prospect/PRIVATE.json')['randomness']
    catalog=pc.io.unbox(verify(info['charts']),info['charts']['sha256'])
    table={}
    for k in info['order']:
        name,tag=k.split('-')
        j=pc.job(catalog,k)
        ids,z=pc.shifts(j,salt,k)
        raw=root/'prospect/validation/trial01'/name/'sources'/tag/'SOURCE.json'
        need(ids)
        table[k]=dict(nodes=ids,height=[z],inputs=[pin(raw)])
    config=save(out/'UNSEEN.json',dict(jobs=table,origin=info['charts'],moment_ns=time.time_ns()))
    lab.batch(out,'make',info['blender'],HERE/'prospect_host.py',verify(config),config['sha256'])
    return pin(out/'ISSUED.json')


def worker(root,dep,out,info,arm,step,batch):
    where=out/('study_'+str(step)+arm)
    where.mkdir()
    order=save(where/'BATCH.json',batch)
    msg=save(where/'REQUEST.json',dict(charts=info['charts'],registry=info['registry'],arm=arm,step=step,
                      batch=order,issued_ns=time.time_ns()))
    verify_sources(info['methods'])
    run=lab.python(where,'solver',HERE/'prospect_worker.py',root,dep,verify(msg),msg['sha256'])
    if run['returncode']:
        print(verify(run['log']).read_text('utf8')[-1800:],flush=True)
    need(run['returncode']==0)
    verify_sources(info['methods'])
    index=pin(where/'OUTCOMES.json')
    post=loaded(index)
    need(post['request']==msg and set(post['outcomes'])==set(batch))
    print(arm,step,len(batch),'terms',post['counts'],'worker',round(run['elapsed_s'],3),flush=True)
    return index


def additional(info,arm,step,previous,files,out):
    choices=loaded(previous)['outcomes']
    asks={}
    contexts={}
    for k,item in choices.items():
        note=loaded(item)
        order=note['next'][arm]
        if order['decision']!='ask':
            continue
        fresh=order['plan']['additional']
        prior=order['plan']['previous']
        source=note['source']['source']
        need(order['plan']['step']==min(step,len(note['window'])))
        need(prior==[i for i,z in note['prior_heights']]and source==files[k]['file']['sha256'])
        ctx=pc.message(secrets.token_hex(16),k,arm,order['plan']['step'],source,prior,fresh)
        asks[k]=dict(call=ctx['call'],ids=fresh,records=[files[k]])
        contexts[k]=ctx
    if not asks:
        return {}
    land=out/('response_'+str(step)+arm)
    land.mkdir()
    commit=save(land/'COMMIT.json',dict(previous=previous,questions=contexts,time_ns=time.time_ns()))
    bundle=save(land/'REQUESTS.json',asks)
    spec=save(land/'CAPTURE.json',dict(requests=bundle,output='TICKS.json',commit=commit))
    run=sensor.record(land,'tick',info['blender'],'tick',spec)
    verify_sources(info['methods'])
    ticks=read(land/'TICKS.json')
    need(set(ticks)==set(contexts))
    tasks={}
    for k,value in ticks.items():
        ctx=contexts[k]
        ticket=dict(context=ctx,values=value,payload=hashed(encoded([ctx,value])))
        pc.verify_reply(ticket)
        known=loaded(choices[k])['source']['history']
        tasks[k]=dict(source=ctx['source'],history=[*known,save(land/(k+'.json'),ticket)])
    count=sum(len(t['ids'])for t in asks.values())
    save(land/'SENT.json',dict(demand=count,reads=len(asks),capture=spec,ticks=pin(land/'TICKS.json'),items=tasks))
    print(arm,step,len(asks),'new scalars',count,'read',round(run['elapsed_s'],3),flush=True)
    return tasks


def experiment(root,dep,sub,digest):
    out=root/'prospect'/'response_prospect'
    info=open_nominal(root,sub,digest)
    out.mkdir()
    stamp=save(out/'LOCK.json',info)
    rolled=time.perf_counter()
    issued=make(root,out,info)
    cases=loaded(issued)['cases']
    need(set(cases)==set(info['order']))
    init={k:dict(source=r['file']['sha256'],history=[])for k,r in cases.items()}
    common=worker(root,dep,out,info,'_',0,init)
    chains={a:[common] for a in pc.ARMS}
    for level in pc.early.STAGES:
        for arm in pc.ARMS:
            batch=additional(info,arm,level,chains[arm][-1],cases,out)
            if batch:
                step=worker(root,dep,out,info,arm,level,batch)
                chains[arm].append(step)
    for arm,items in chains.items():
        need(all(loaded(c)['next'][arm]['decision']!='ask'for c in loaded(items[-1])['outcomes'].values()))
    verify_sources(info['methods'])
    return save(out/'SEALED.json',dict(protocol=stamp,issued=issued,policies=chains,end_ns=time.time_ns(),
                elapsed_s=time.perf_counter()-rolled))


if __name__=='__main__':
    ensure_isolated()
    print(experiment(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),*sys.argv[3:]))
