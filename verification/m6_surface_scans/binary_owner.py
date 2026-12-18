"""Trial a bit, retaining full precision in the owner and proofs in the research vault.

Only the pre-determined three challenge locations are exercised. This
run is not an attempt to set a policy for the user's arbitrary assets.
"""
from pathlib import Path
from fractions import Fraction as F
import secrets,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,pin,save,read,verify,loaded,ensure_isolated,sources_lock,verify_sources,hashed,encoded
import verify_bit as vb
from verify_bit import bw,ls,io,sw,ui
import lamp_owner
import lab,pack
import numpy as np

CHECK='cc4511e9832344415357cbf6269f35a19efdd9e7887ca84862fe90fc7065d314'


def models(j,a):
    # Reference domain is ±8 micrometres. An otherwise permissible target
    # may produce a code whose response interval sticks out of that box.
    changes={}
    runs=[]
    for i,(sgn,t)in bw.RULES.items():
        z=np.float32((t-.5*sgn)/(1<<20))
        for label,f in [('below',-np.inf),('tie',None),('above',np.inf)]:
            y=z if f is None else np.nextafter(z,np.float32(f))
            name='edge_'+str(i)+'_'+label
            changes[name]=[[i,float(y)]]
            runs.append((name,i))
        for h in [-1,1]:
            y=np.float32(j.target[i,2]+h*.00000799)
            q=round(float(y)*(1<<20))
            if q not in ls.pc.ps.alphabet(j,i):
                name='outside_'+str(i)
                changes[name]=[[i,float(y)]]
                runs.append((name,i))
                break
    first=sorted(a)[0]
    changes['other']=[[first,float(j.target[first,2])]]
    need(a[first]!=round(j.target[first,2]*(1<<20)))
    runs.append(('other',849))
    runs.extend(('actual',i)for i in bw.RULES)
    return changes,runs


def classify(packet,signal,authority):
    """Only called on response bytes retained by this owner. No arbitrary files."""
    need(type(packet)is dict and set(packet)=={'request','compatible'})
    need(packet['request']==signal and type(signal)is str and len(signal)==32)
    b=packet['compatible']
    need(b is None or type(b)is bool)
    name='unknown'if b is None else 'verified_option'if b else 'no_joint_candidate'
    return dict(status=name,choice=authority['key']if b else None,permission=False,edits=0)


def negative(payload,signal,spec):
    false=[
        dict(payload,request='z'*32),dict(payload,compatible=1),
        dict(payload,compatible='true'),dict(payload,height=0),dict(payload,edit=True),
        {'compatible':True},None,
    ]
    for p in false:
        try:
            classify(p,signal,spec)
        except ValueError:
            continue
        raise ValueError('bad decision record')
    return len(false)


def owners(root,sub):
    ensure_isolated()
    need(Path(sub).name==sub and sub.startswith('bit_control_'))
    folder=root/sub
    folder.mkdir()
    start=time.perf_counter()
    check=pin(root/'BIT_RECHECK.json')
    need(check['sha256']==CHECK and loaded(check)['binary']==vb.BINARY)
    settings=bw.menu()
    record=lamp_owner.receipt(root)
    binary=read(root/'runtime/DEPLOY.json')['blender']
    j,a,_,_,_=ui.br.inputs()
    changes,runs=models(j,a)
    methods=sources_lock([HERE/n for n in ('binary_owner.py','binary_host.py','binary_witness.py',
                    'verify_bit.py','ONE_BIT.md','native_probe.py','response_host.py','lab.py')])
    book={i:dict(predicate=pred,key=settings[i]['sha256'])for i,pred in bw.RULES.items()}
    prior=save(folder/'PRIOR.json',dict(methods=methods,receipts=check,items=book,prior=sorted(a.items()),
                   registration=record['original'],case=lamp_owner.CASE,runs=runs))
    cal=folder/'calibration'
    cal.mkdir()
    p=save(cal/'READ.json',dict(reference=record,modifications=changes))
    first=lab.batch(cal,'build',binary,HERE/'binary_host.py','build',verify(p),p['sha256'])
    catalogue=pin(cal/'ARTIFACTS.json')
    specimens=loaded(catalogue)|{'actual':record}
    keys=set()
    tasks=[]
    for slot,(label,i)in enumerate(runs):
        directory=folder/('slot_%02d'%slot)
        directory.mkdir()
        ref=specimens[label]
        q=secrets.token_hex(16)
        need(q not in keys)
        keys.add(q)
        receipt=save(directory/'READ.json',dict(request=q,reference=ref,position=i,calibration=prior))
        launch=lab.batch(directory,'cold',binary,HERE/'binary_host.py','read',verify(receipt),receipt['sha256'])
        rx=pin(directory/'OBSERVATION.json')
        answer=loaded(rx)
        choice=classify(answer,q,book[i])
        row=save(directory/'CONSUMED.json',dict(start=receipt,received=rx,decision=choice,
                 rejections=negative(answer,q,book[i]),host=launch))
        tasks.append(dict(label=label,position=i,receipt=row,private=pin(directory/'PRIVATE.json')))
        print(slot,label,i,choice['status'],flush=True)
    verify_sources(methods)
    index=save(folder/'CLOSED.json',dict(created=catalogue,prior=prior,place=first,
               rows=tasks,elapsed_s=time.perf_counter()-start))
    return index


if __name__=='__main__':
    print(owners(Path(sys.argv[1]).resolve(),sys.argv[2]))
