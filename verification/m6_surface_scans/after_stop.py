"""Offline audit of other query lists. Uses only P after its original reveal."""
from pathlib import Path
import sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,verify_sources,sources_lock,ensure_isolated,read,pin,save,loaded
import verify_rapid as vr
import verify_prospect as vp
from prospect_protocol import ps
import pack

inf=ps.ic.inf
CODES=('addresses','exact_addresses','complete')


def inputs():
    a,d=vp.load()
    reserved=vr.af.unpack(HERE/'fast.json.gz',vr.FAST)
    active={}
    for k in a['ordered']:
        terminal=[d['measurements'][d['histories'][k][t][-1]]['evidence']['status']for t in ('C','H')]
        need(terminal[0]==terminal[1])
        if terminal[0]=='constructed':
            continue
        j=vp.ec.pc.job(a,k)
        t=vp.ec.truth(d,k,j)
        active[k]=(j,t,'foreclosed' if k in reserved['stopped']else 'observed')
    need(len(active)==24)
    return a,active


def readings(j,t):
    return {i:round(float(t.target[i,2])*ps.period)for i in inf.choices((j,j))}


def assess(j,t,name,current):
    if name=='complete':
        r=ps.ic.mp.oracle((t,t),current)
        return dict(row=r,status=r['status'])
    if name=='addresses':
        ans=readings(j,t)
        r=ps.test(j,ans,current)
        if r['status']=='unknown'and 'key'in r.get('row',{}):
            m=ps.model(j,ans)
            extra=ps.ic.mp.hp.tighten(m,r['row'],current,ps.rt.R)
            r.update(status=extra['status'],supplement=extra)
        return dict(r,locations=list(ans))
    ids,m=inf.ranges((j,j),(t,t),name)
    r=inf.solve(m,current)
    return dict(row=r,status=r['status'],locations=ids)


def run(root,dep,folder):
    path=root/'prospect'/folder
    need(folder.startswith('other_')and Path(folder).name==folder)
    a,tasks=inputs()
    reg=pin(root/'prospect/intake_001/REGISTERED.json')
    need(a['source']==reg['sha256'])
    ps.rt.cones.runtime(dep)
    ps.rt.intake.install(read(root/'runtime/DEPLOY.json'))
    path.mkdir()
    lock=save(path/'LOCK.json',dict(setting=pin(HERE/'AFTER_STOP.md'),
               files=sources_lock(list(HERE.glob('*.py'))),order=list(tasks),
               registration=reg,prospect=vp.DIGEST,fast=vr.FAST,time_ns=time.time_ns()))
    records={}
    for k,(j,t,tag)in tasks.items():
        curr=inf.view(root,loaded(reg),k)
        notes={}
        for code in CODES:
            when=time.perf_counter()
            try:
                note=assess(j,t,code,curr)
            except (ValueError,ArithmeticError,RuntimeError,TypeError,KeyError,AssertionError)as exc:
                note=dict(status='failure',kind=type(exc).__name__,trace=traceback.format_exc())
            notes[code]=dict(note,seconds=time.perf_counter()-when)
            if note['status']=='constructed':
                break
        records[k]=save(path/(k+'.json'),dict(phase=tag,tests=notes))
        print(k,tag,[v['status']for v in notes.values()],flush=True)
    verify_sources(loaded(lock)['files'])
    issued=save(path/'CLOSED.json',dict(lock=lock,cases=records))
    cases={k:loaded(v)for k,v in records.items()}
    for contents in cases.values():
        for v in contents['tests'].values():
            v.pop('trace',None)
    pack.export(path/'after_stop.json.gz',dict(schema=1,units='metres',stamp=issued['sha256'],
                 trial=vp.DIGEST,fast=vr.FAST,cases=cases))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
