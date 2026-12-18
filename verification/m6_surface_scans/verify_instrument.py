"""Decode saved IEEE words with integer arithmetic. Rebuild all 16 observations."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,hashed,encoded,save,ensure_isolated
import binary_owner as owner
import binary_capture
from binary_owner import io,ls,bw,ui,vb
import verify_math as state

DATA='b676421d28968720c177a775d78570bc73215867f5d6643b9e6bbeb2166266b2'


def even(x):
    q,r=divmod(x.numerator,x.denominator)
    return q+int(2*r>x.denominator or 2*r==x.denominator and q%2)


def facts():
    a=io.unbox(HERE/'bit_cases.json.gz',DATA)
    j,base,_,_,_=ui.br.inputs()
    key=vb.vc.ev.CASE
    calibration=io.unbox(HERE/'binary.json.gz',vb.BINARY)
    controlled={(r['i'],r['x']):r['result']['key']for r in calibration['rows']}
    on=vb.vc.vr.actuals()['X']
    true=ls.old.truth(on,key,j)
    need(a['source']==binary_capture.SOURCE and dict(a['prior'])==base)
    need({int(i):tuple(z['predicate'])for i,z in a['items'].items()}==bw.RULES)
    names=set()
    unique=set()
    work=[]
    totals=Counter()
    for row in a['cases']:
        i=row['i']
        name=row['label']
        h=row['audit']
        fixed=sorted(base)
        ids=fixed+[i]
        need(ids==h['locations']and len(set(ids))==17)
        z=[F(v)for v in h['depths_m']]
        ticks=[even(v*(1<<20))for v in z]
        need(ticks==h['ticks'])
        xy=true.target.copy()
        if name=='actual':
            need(h['current']==on['source'][key])
        elif name=='other':
            xy[fixed[0],2]=j.target[fixed[0],2]
        elif name=='outside_'+str(i):
            xy[i,2]=float(z[-1])
            need(abs(F(xy[i,2])-F(j.target[i,2]))*1000<=F(8,1000))
        else:
            s,q=bw.RULES[i]
            tie=F(2*q-s,1<<21)
            bits=int(np.float32(tie).view('<u4'))
            # Values are negative normal numbers, so the adjacent greater
            # bit pattern is the next smaller real number.
            offset={'below':1,'above':-1,'tie':0}[name.split('_')[-1]]
            need(int(np.float32(z[-1]).view('<u4'))==bits+offset and tie<0)
            xy[i,2]=float(z[-1])
        need((name,i)not in names)
        names.add((name,i))
        need([float(v)for v in z]==xy[ids,2].tolist())
        need(hashed(xy.astype('<f4').tobytes())==h['state']['world'])
        need(hashed(j.tri.astype('<i4').tobytes())==h['state']['faces'])
        q=ticks[-1]
        ok=all(base[n]==u for n,u in zip(fixed,ticks[:-1]))
        which=None if ok else 'prior_changed'
        if ok and q not in vb.vc.ev.checked(j,base,i):
            which='out_of_contract'
        need(h['why']==which)
        bit=(i,q)in controlled if which is None else None
        msg=row['message']
        data=encoded(msg)+b'\n'
        need(len(data)==row['bytes']and hashed(data)==h['outcome'])
        need(set(msg)=={'request','compatible'}and msg['compatible']is bit)
        need(msg['request']==row['memo']and row['memo']not in unique)
        unique.add(row['memo'])
        d=a['items'][str(i)]
        act=owner.classify(msg,row['memo'],d)
        bad=owner.negative(msg,row['memo'],d)
        need(bad==row['bad']==7 and act==row['decision']and
             act['permission']is False and act['edits']==0)
        result=dict(name=name,i=i,q=q,bit=bit,decision=act['status'],bytes=len(data))
        totals[act['status']]+=1
        if bit:
            y=io.key(j.xyz,controlled[i,q])
            need(hashed(y.astype('<f4').tobytes())==act['choice'])
            job=ui.ex.stroke.Problem(j.xyz,xy,j.tri,np.flatnonzero(j.moving),j.support,j.sign)
            result['geometry']=state.validate(job,y)
            result['key']=act['choice']
            need(result['geometry']['gain_mm']>.021)
        else:
            need(act['choice']is None)
        work.append(result)
    need(len(work)==16 and len(unique)==16 and len(names)==16)
    need(totals==Counter(verified_option=6,no_joint_candidate=6,unknown=4))
    return dict(cases=work,counts=dict(totals),rejected_malformed=7*len(work),record=DATA,
                cold_s=a['host_s'],solver_free=True)


if __name__=='__main__':
    ensure_isolated()
    out=facts()
    print(out['counts'],out['cold_s'],out['cases'][-1])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),out))
