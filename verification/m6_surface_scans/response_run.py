"""Owner of the non-centered reading study. Response preparation and sealing."""
from pathlib import Path
import sys,time,secrets,random
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,read,loaded,need,verify,encoded,hashed,ensure_isolated,sources_lock,verify_sources
import lab,response_trial as rt


def variations(jobs,seed):
    a,b=jobs
    ids=np.flatnonzero(np.minimum(a.demand,b.demand)>.04).tolist()
    need(set(rt.IDS)<=set(ids))
    x,y=a.mm[ids,:2].T
    one=np.full_like(x,.006)
    tilt=one*np.clip(x/4.,-1.,1.)
    blob=one*np.exp(-(x*x+y*y)/8.)
    rng=random.Random(seed)
    def field():
        return np.asarray([rng.choice((-.006,.006))for _ in ids])
    shapes=[(one*0,one*0),(one,one),(-one,-one),(one,-one),(-one,one),
            (tilt,tilt),(tilt,-tilt),(blob,blob)]+[(field(),field())for _ in range(8)]
    order=rng.sample(range(16),16)
    labels={f'U{i:02d}':k for i,k in enumerate(order)}
    return ids,labels,{k:[v.tolist()for v in shapes[n]]for k,n in labels.items()}


def create(root,name):
    need(Path(name).name==name and name.startswith('response_'))
    out=root/name
    out.mkdir()
    jobs,_=rt.baseline()
    seed=secrets.token_hex(32)
    ids,labels,cases=variations(jobs,seed)
    reg=root/'trial01/G23/sources'
    cfg=save(out/'CREATION.json',dict(cases=cases,eligible=ids,
             references=[pin(reg/t/'SOURCE.json')for t in ['base','smooth']]))
    secret=save(out/'KEY.json',dict(seed=seed,conditions=labels))
    rules=sources_lock([HERE/'RESPONSES.md']+list(HERE.glob('*.py')))
    lock=save(out/'LOCK.json',dict(created_ns=time.time_ns(),methods=rules,
             setup=cfg,unopened=secret,terms=pin(HERE/'RESPONSES.md'),
             selected=rt.IDS,prior=rt.rc.READING,reads_per_pair=12))
    return out


def record(out,tag,binary,op,src):
    return lab.batch(out,tag,binary,HERE/'response_host.py',op,verify(src),src['sha256'])


def collect(root,out,dep):
    lock=read(out/'LOCK.json')
    verify_sources(lock['methods'])
    for k in ('setup','unopened','terms'):
        verify(lock[k])
    binary=read(root/'runtime/DEPLOY.json')['blender']
    record(out,'make',binary,'make',lock['setup'])
    choices=read(out/'SOURCES.json')
    req=save(out/'REQUESTS.json',{k:dict(records=r,ids=rt.IDS,call=secrets.token_hex(16))
                                    for k,r in choices.items()})
    q=save(out/'CAPTURE.json',dict(requests=req,output='SIX.json'))
    record(out,'read',binary,'tick',q)
    delivered=issue(loaded(req),read(out/'SIX.json'))
    items=save(out/'DELIVERED.json',delivered)
    verify_sources(lock['methods'])
    print('sealed inputs',items,flush=True)
    r=lab.python(out,'plan',HERE/'response_trial.py',root,dep,verify(items),items['sha256'])
    print(verify(r['log']).read_text('utf-8',errors='replace')[-1400:],flush=True)
    need(r['returncode']==0)
    verify_sources(lock['methods'])


def issue(requests,responses):
    need(set(requests)==set(responses))
    results={}
    for k,r in requests.items():
        answer=responses[k]
        ids=r['ids']
        need(answer['call']==r['call'] and answer['ids']==ids and len(answer['answers'])==2)
        bindings=[verify(p['file']) and p['file']['sha256']for p in r['records']]
        for n,entry in enumerate(answer['answers']):
            need(entry['source']==bindings[n]and entry['side']==n)
        ticket=dict(ids=ids,binding=bindings,call=r['call'],payload=hashed(encoded(answer)))
        results[k]=dict(ticket=ticket,values=answer)
    return results


if __name__=='__main__':
    ensure_isolated()
    root=Path(sys.argv[1]).resolve(strict=True)
    collect(root,create(root,sys.argv[3]),Path(sys.argv[2]).resolve(strict=True))
