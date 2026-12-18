"""Controlled 15+1 measurement for one post-hoc study. Only synthetic copies."""
from pathlib import Path
import sys,time,secrets,subprocess as sp
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
from paths import (pin,need,HERE,loaded,read,save,verify,hashed,ensure_isolated,sources_lock,verify_sources)
import receiver16 as rc
import lab,pack,one_more as m,lamp_owner

UNTOUCHED='354e69f49238d3c4f1441e036134649247e397d7b38992d0b86fb40c81805543'
LAST='d141644242cfdd12e0ad2f22df27508d04854348dabc0f887fbffc4e6a4451fc'


def calendar(j,a,items):
    tests=[]
    mods={}
    def add(tag,i,y):
        need(tag not in mods)
        mods[tag]=[[i,float(y)]]
        tests.append((tag,i))
    # All synthetic files here are variants of the same constructed reference.
    for i,p in items.items():
        for q in m.ls.pc.ps.alphabet(j,i):
            add(f'code_{i}_{q}',i,q/2**20)
        if p['relation'] is not None:
            s,t=p['relation']
            z=np.float32((t-.5*s)/2**20)
            for name,side in [('below',-np.inf),('tie',None),('above',np.inf)]:
                y=z if side is None else np.nextafter(z,np.float32(side))
                add(f'edge_{i}_{name}',i,y)
        for d in [-1,1]:
            add(f'outside_{i}_{d}',i,np.float32(j.target[i,2]+d*.00000799))
    n=min(a)
    need(round(float(j.target[n,2])*2**20)!=a[n])
    mods['changed']=[[n,float(j.target[n,2])]]
    tests.append(('changed',849))
    tests.append(('wrong_state',849))
    for d in (-1,1):
        z=np.float32(j.target[850,2]+d*.00000799)
        mods[f'omitted_{d}']=[[850,float(z)]]
        tests.append((f'omitted_{d}',849))
    tests.extend(('actual',i)for i in (850,834,849))
    return tests,mods


def malformed(binding,wire):
    q=rc.decode(wire)
    tests=[(dict(binding,request='a'*32),wire),(dict(binding,digest='0'*64),wire),
           (dict(binding,position=-1),wire),(binding,wire+b' ')]
    for row in [dict(q,compatible=1),dict(q,compatible='true'),dict(q,authority=True),
                dict(q,height=0),dict(q,request='0'*32),{'compatible':True},[]]:
        mock=rc.encode(row)
        tests.append((dict(binding,digest=hashed(mock)),mock))
    dup=b'{"compatible":false,'+wire[1:]
    tests.append((dict(binding,digest=hashed(dup)),dup))
    for h,body in tests:
        try:
            rc.accept(h,body)
        except ValueError:
            continue
        raise ValueError('invalid state accepted')
    return len(tests)


def receiver(folder,q,prior,i,key,rx):
    # No paths or numerical measurements are passed to the fresh interpreter.
    binding=dict(request=q,plan=prior['sha256'],position=i,key=key,digest=rx['sha256'])
    wire=verify(rx).read_bytes()
    tx=rc.encode(binding)+wire
    p=sp.Popen([sys.executable,'-IB',str(HERE/'receiver16.py')],cwd=folder,stdout=sp.PIPE,
                stderr=sp.PIPE,stdin=sp.PIPE,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
    out,err=p.communicate(tx)
    need(p.returncode==0 and not err)
    answer=rc.decode(out)
    need(answer==rc.accept(binding,wire))
    broken=malformed(binding,wire)
    return dict(binding=binding,tx=hashed(tx),answer=answer,pid=p.pid,code=p.returncode,rejections=broken)


def run(root,sub):
    need(Path(sub).name==sub and sub.startswith('last_budget_'))
    t=time.perf_counter()
    folder=root/sub
    folder.mkdir()
    check=pin(root/'PARTITION_RECHECK.json')
    need(check['sha256']==m.PRIOR and pin(root/'untouched_001/END.json')['sha256']==LAST)
    need(pin(HERE/'untouched.json.gz')['sha256']==UNTOUCHED)
    j,a,options=m.calibration()
    items={i:dict(relation=b['relation'],key=b['key']['sha256'])for i,b in options.items()}
    items[850]=dict(relation=None,key=None)
    tasks,mods=calendar(j,a,items)
    record=lamp_owner.receipt(root)
    binary=read(root/'runtime/DEPLOY.json')['blender']
    stamp=sources_lock([HERE/n for n in ('ONE_MORE.md','one_more.py','read16_host.py','receiver16.py',
        'binary_host.py','response_host.py','native_probe.py','lab.py','budget_owner.py','paths.py')])
    head=save(folder/'PRIOR.json',dict(controls=check,extra=LAST,items=items,methods=stamp,prior=sorted(a.items()),
                    tasks=tasks,registration=record['original'],case=lamp_owner.CASE))
    cal=folder/'calibration'
    cal.mkdir()
    line=save(cal/'READ.json',dict(reference=record,modifications=mods))
    first=lab.batch(cal,'build',binary,HERE/'binary_host.py','build',verify(line),line['sha256'])
    catalogue=pin(cal/'ARTIFACTS.json')
    specimens=loaded(catalogue)|{'actual':record,'wrong_state':dict(record,stamps=loaded(catalogue)['changed']['stamps'])}
    records=[]
    unique=set()
    for slot,(name,i)in enumerate(tasks):
        d=folder/f'slot_{slot:02d}'
        d.mkdir()
        q=secrets.token_hex(16)
        need(q not in unique)
        unique.add(q)
        tx=save(d/'READ.json',dict(request=q,position=i,reference=specimens[name],calibration=head))
        host=lab.batch(d,'cold',binary,HERE/'read16_host.py',verify(tx),tx['sha256'])
        rx=pin(d/'SIGNAL.json')
        reply=receiver(d,q,head,i,items[i]['key'],rx)
        audit=pin(d/'PRIVATE.json')
        item=save(d/'END.json',dict(host=host,request=tx,signal=rx,decision=reply,audit=audit))
        records.append(item)
        if (slot+1)%10==0 or slot>=len(tasks)-3:
            print(slot,name,i,reply['answer'],round(time.perf_counter()-t,3),flush=True)
    verify_sources(stamp)
    return save(folder/'CLOSED.json',dict(plan=head,created=catalogue,build=first,receipts=records,elapsed_s=time.perf_counter()-t))


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),sys.argv[2]))
