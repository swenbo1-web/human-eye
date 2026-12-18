"""Recover only the unconsumed packets of the first C query set. No new reads at 1C."""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,pin,read,verify,loaded,verify_sources,hashed,encoded,need,ensure_isolated
import prospect_names
import prospect_owner as po
import lab

pc=po.pc
FIRST={
    'LOCK.json':'ad9785c6718ab0a663db2e33309af0bd41d232b809058f6081efd350ccf884aa',
    'ISSUED.json':'47bdcc7cc0762673cd151c703bf51f5404374d3d7e3d7e4e1ac7e9caf77f85b7',
    'study_0_/OUTCOMES.json':'c2e41f1af220468dcded8c6a56d6e49b8f9268304e57f3b7b580c0e7e8dd2d1b',
    'response_1C/COMMIT.json':'10a2cbd395abf56925bc84e91ea9d75bd5063e07d27c799bd01f9e8e5c961fcb',
    'response_1C/TICKS.json':'6cdab52e1b974a6cac746f03bea06b3454ad8a87dfe7c831d85cd119de916096'
}


def collect(folder):
    stamps={s:pin(folder/s)for s in FIRST}
    need({k:r['sha256']for k,r in stamps.items()}==FIRST)
    info=loaded(stamps['LOCK.json'])
    verify_sources(info['methods'])
    batch=loaded(stamps['study_0_/OUTCOMES.json'])
    cast=loaded(stamps['ISSUED.json'])['cases']
    d=folder/'response_1C'
    shot=pin(d/'CAPTURE.json')
    packet=loaded(shot)
    need(packet['commit']==stamps['response_1C/COMMIT.json'])
    plan=loaded(packet['commit'])
    need(plan['previous']==stamps['study_0_/OUTCOMES.json'])
    req=loaded(packet['requests'])
    need(not read(d/'tick.receipt.json')['returncode']and not (d/'SENT.json').exists())
    arms=plan['questions']
    raw=loaded(stamps['response_1C/TICKS.json'])
    need(set(arms)==set(req)==set(raw)and len(raw)==38)
    ticket={}
    for k,c in arms.items():
        p=loaded(batch['outcomes'][k])
        ids=p['next']['C']['plan']['additional']
        need(ids==p['window'][:1])
        need(c==pc.message(c['call'],k,'C',1,cast[k]['file']['sha256'],[],ids))
        need(req[k]==dict(call=c['call'],ids=ids,records=[cast[k]]))
        ticket[k]=dict(context=c,values=raw[k],payload=hashed(encoded([c,raw[k]])))
    try:
        pc.verify_reply(ticket[next(iter(ticket))])
        raise ValueError('missing original failure')
    except TypeError as e:
        reason=str(e)
        need("unexpected keyword argument 'case'" in reason)
    prospect_names.install()
    for t in ticket.values():
        pc.verify_reply(t)
    return stamps,info,shot,ticket,reason


def solver(root,dep,out,methods,arm,step,items):
    where=out/('study_'+str(step)+arm)
    where.mkdir()
    work=save(where/'BATCH.json',items)
    rec=save(where/'REQUEST.json',dict(charts=methods['charts'],registry=methods['registry'],
                    arm=arm,step=step,batch=work,issued_ns=time.time_ns()))
    verify_sources(methods['methods'])
    check=lab.python(where,'solver',HERE/'prospect_accept.py',root,dep,verify(rec),rec['sha256'])
    if check['returncode']:
        print(verify(check['log']).read_text('utf8')[-1000:],flush=True)
    need(check['returncode']==0)
    evidence=pin(where/'OUTCOMES.json')
    answers=loaded(evidence)
    need(answers['request']==rec and set(answers['outcomes'])==set(items))
    print(arm,step,len(items),answers['counts'],round(check['elapsed_s'],3),flush=True)
    return evidence


def start(root,dep):
    out=root/'prospect/response_prospect'
    refs,info,shot,pre,error=collect(out)
    methods=po.pi.tools()
    mark=save(out/'RECOVERY.json',dict(error=error,where='verify_reply on initial C receipts, before issuing',
            original=refs,resume_ns=time.time_ns(),changes='map case and stream to the two positional arguments',
            guard=methods,code=pin(HERE/'prospect_names.py'),range='same tickets and source identities'))
    live=out/'response_1C'
    working={k:dict(source=t['context']['source'],history=[save(live/(k+'.json'),t)])for k,t in pre.items()}
    save(live/'SENT.json',dict(demand=len(pre),reads=len(pre),capture=shot,ticks=refs['response_1C/TICKS.json'],items=working))
    chains={s:[refs['study_0_/OUTCOMES.json']]for s in pc.ARMS}
    issued=refs['ISSUED.json']
    files=loaded(issued)['cases']
    start=time.perf_counter()
    for level in pc.early.STAGES:
        for arm in pc.ARMS:
            verify_sources(methods)
            batch=working if (level,arm)==(1,'C')else po.additional(info,arm,level,chains[arm][-1],files,out)
            if batch:
                chains[arm].append(solver(root,dep,out,info,arm,level,batch))
    for arm,items in chains.items():
        need(all(loaded(c)['next'][arm]['decision']!='ask'for c in loaded(items[-1])['outcomes'].values()))
    verify_sources(methods)
    return save(out/'SEALED.json',dict(protocol=refs['LOCK.json'],issued=issued,policies=chains,end_ns=time.time_ns(),
                recovery=mark,resumed_s=time.perf_counter()-start))


if __name__=='__main__':
    ensure_isolated()
    print(start(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True)))
