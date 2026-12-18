"""Check all 67 fresh 16-read captures using exact IEEE values and open code.

No live asset, optimizer, decision cache, or original data directories required.
The supporting all-response proofs use the separate 'last' and 'partition'
checks with the dependencies named there.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import budget_owner as bo
import receiver16 as rc
from paths import need,HERE,save,ensure_isolated,hashed,encoded
from verify_instrument import even,state
from verify_swaps import ev,vr,ls,io,ui

DATA='95679cc1143a5fd074c7af21ef17a2158a0d8e1ffb0364672537218d85cef5c0'
ROOT='4dedeee06af758ffdfe570ff6d25f0a390f820df3df75b3f77af12868c928c5c'


def check():
    a=io.unbox(HERE/'last_cases.json.gz',DATA)
    j,base,options=bo.m.calibration()
    on=vr.actuals()['X']
    true=ls.old.truth(on,ev.CASE,j)
    need(a['source']==ROOT and dict(a['prior'])==base)
    need(len(base)==15 and 850 not in base and j.locked[849]and not j.locked[834])
    ranges={n:ev.checked(j,base,n)for n in [834,849,850]}
    names=set()
    seen=set()
    counts=Counter()
    rows=[]
    invalid=0
    for rec in a['records']:
        i=rec['i']
        name=rec['label']
        h=rec['private']
        ids=sorted(base)+[i]
        need(ids==h['locations']and len(set(ids))==16)
        z=[F(x)for x in h['depths_m']]
        ticks=[even(x*2**20)for x in z]
        q=ticks[-1]
        need(h['ticks']==ticks and (name,i)not in names)
        names.add((name,i))
        next_key=options.get(i)
        offered=a['options'][str(i)]
        key=next_key['key']['sha256']if next_key else None
        need(offered==dict(key=key,relation=next_key['relation']if next_key else None))
        xy=true.target.copy()
        if name in ('actual','wrong_state'):
            need(h['current']==on['source'][ev.CASE])
        elif name=='changed':
            xy[ids[0],2]=j.target[ids[0],2]
        elif name.startswith('omitted_'):
            need(i==849 and 850 not in ids)
            xy[850,2]=np.float32(j.target[850,2]+int(name.split('_')[-1])*.00000799)
        elif name.startswith('code_'):
            need(name==f'code_{i}_{q}'and q in ranges[i])
            xy[i,2]=q/2**20
        elif name.startswith('outside_'):
            xy[i,2]=np.float32(j.target[i,2]+int(name.split('_')[-1])*.00000799)
            need(q not in ranges[i])
        else:
            sg,t=next_key['relation']
            v=F(2*t-sg,2**21)
            offset={'below':1,'tie':0,'above':-1}[name.split('_')[-1]]
            need(v<0 and int(np.float32(z[-1]).view('<u4'))==int(np.float32(v).view('<u4'))+offset)
            xy[i,2]=float(z[-1])
        need(xy[ids,2].tolist()==[float(x)for x in z])
        need(np.max(abs(xy-j.target))<=.000008)
        need(hashed(xy.astype('<f4').tobytes())==h['state']['world'])
        need(hashed(j.tri.astype('<i4').tobytes())==h['state']['faces'])
        reason=None
        if name=='wrong_state':
            reason='source_changed'
        elif dict(zip(ids[:-1],ticks[:-1]))!=base:
            reason='prior_changed'
        elif q not in ranges[i]:
            reason='out_of_contract'
        # Enumerated positive set, independent of the owner's threshold code.
        b=None if reason else (i,q)in {(834,-328),(834,-327),(849,-1000),(849,-999),(849,-998),(849,-997)}
        wire=encoded(rec['signal'])+b'\n'
        op=rec['decision']
        context=op['binding']
        r=rec['signal']['request']
        need(set(rec['signal'])=={'request','compatible'}and rec['signal']['compatible']is b)
        need(h['why']==reason and r not in seen and rec['bytes']==len(wire))
        need(h['outcome']==hashed(wire)and h['calibration']==a['plan'])
        need(context==dict(digest=hashed(wire),key=key,position=i,request=r,plan=a['plan']))
        need(op['tx']==hashed(encoded(context)+b'\n'+wire)and op['code']==0)
        seen.add(r)
        decision=rc.accept(context,wire)
        bad=bo.malformed(context,wire)
        invalid+=bad
        status='unknown'if b is None else 'verified_option'if b else 'no_joint_candidate'
        need(op['rejections']==bad==12)
        need(decision==op['answer']==dict(choice=key if b else None,permission=False,edits=0,status=status))
        counts[status]+=1
        row=dict(name=name,i=i,reply=q,bit=b,decision=status,bytes=len(wire),reason=reason)
        if b:
            option=io.key(j.xyz,next_key['key'])
            u=ui.ex.stroke.Problem(j.xyz,xy,j.tri,np.flatnonzero(j.moving),j.support,j.sign)
            row['geometry']=state.validate(u,option)
            row['key']=key
            need(row['geometry']['gain_mm']>.021 and option[849]==j.xyz[849,2])
        rows.append(row)
    expect={('actual',i)for i in ranges}|{(f'code_{i}_{q}',i)for i,v in ranges.items()for q in v}
    expect|={(f'edge_{i}_{side}',i)for i in options for side in ['below','tie','above']}
    expect|={(f'outside_{i}_{s}',i)for i in ranges for s in [-1,1]}
    expect|={(name,849)for name in ('changed','wrong_state','omitted_-1','omitted_1')}
    need(names==expect and len(rows)==len(seen)==67 and counts['unknown']==8)
    d={v['i']:v['bit']for v in rows if v['name']=='actual'}
    need(d=={850:False,834:False,849:True})
    return dict(counts=dict(counts),rows=rows,data=DATA,invalid=invalid,seconds=a['seconds'],
                dependencies=['last','partition','codes','exchange','twilight'])


if __name__=='__main__':
    ensure_isolated()
    out=check()
    print(out['counts'],out['invalid'],out['rows'][-1])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),out))
