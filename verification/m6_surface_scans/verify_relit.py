"""Replay of the post-hoc illumination-constrained stroke search.

Reject wrong inputs or signatures. The viewer/truth is never passed to
a fit. No optimizer or Blender is used in this replay.
"""
from pathlib import Path
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated
import audit_lamp as al
import verify_beam as vb
import verify_lamp as vl
import early_verify as ev
import lighting_sources as ls
import proof_io as io
import numpy as np

DIGEST='3cc22c72ddbfc9221d31b09f42fd72d72ea62bb2c0ca7be4b8cae4a87589067c'


def coverage(j,answers,key,radius):
    z=j.xyz.copy()
    z[:,2]=io.endpoint(j,key)
    center,r=ls.interval(j,answers)
    pieces,unit=al.prepare(j,z,center,answers,False)
    work=[(-radius,radius,-radius,radius,1,0,pieces)]
    cells=cut=0
    lower=None
    while work:
        a,b,c,d,m,depth,data=work.pop()
        pts=[(x,y,m)for x in (a,b)for y in (d,c)]
        sizes=[sum(map(abs,p))for p in pts]
        cells+=1
        order=al.lower(data,pts,sizes)
        if order<=0 and depth>=6 and depth%2==0:
            data=al.cut(data,pts,sizes)
            order=al.lower(data,pts,sizes)
            cut+=1
        if order<=0:
            need(cells<10000 and depth<16, ('open',pts))
            for l,h in ((2*a,a+b),(b+a,b*2)):
                for p,q in ((2*c,c+d),(d+c,d*2)):
                    work.append((l,h,p,q,m*2,depth+1,data))
        else:
            val=10**18*order//(8*al.S*al.S*unit**2*max(al.proj(p,p)for p in pts)*al.B)
            lower=val if lower is None else min(lower,val)
    need(lower>0)
    return dict(minimum_pm=lower,cells=cells,cuts=cut,radius=radius)


def check(j,t,ans,key,trial,radius,strict=True):
    real=ev.geometric(j,t,ans,trial)
    y=io.key(j.xyz,trial['row']['key'])
    dose=(io.endpoint(j,y)-j.xyz[:,2])*1000*j.sign
    if strict:
        prev=(io.endpoint(j,key)-j.xyz[:,2])*1000*j.sign
        need(np.all(0.<=dose)and np.all(dose<=prev))
    lamps=coverage(j,ans,y,radius)
    return dict(geometry=real,lamps=lamps)


def actuals():
    return {p:io.unbox(HERE/z,u)for p,(z,u)in [('P',ls.S),('X',ls.F)]}


def load():
    facts=io.unbox(HERE/'lamps.json.gz',vl.DIGEST)
    rejected=sorted(k for k,v in facts['cases'].items()
                    if v['observed']['decision']['square_3']['status']=='counterexample')
    z=io.unbox(HERE/'redistribution.json.gz',DIGEST)
    need(sorted(z['records'])==rejected and len(rejected)==7 and z['lamps']==vl.DIGEST)
    return z['records'],ls.strokes()


def verify():
    rows,registry=load()
    truths=actuals()
    report={}
    for name,r in rows.items():
        j,ans,old,truth=registry[name]
        goal=ls.old.truth(truths[name[0]],name,j)
        need(np.array_equal(goal.target,truth))
        k0=vb.beam_case.previous(name,j)
        need(np.array_equal(io.endpoint(j,k0),old[:,2]))
        raw=(old[:,2]-j.xyz[:,2])*1000*j.sign
        report[name]=dict(old_total_mm=float(raw.sum()),old_peak_mm=float(raw.max()),answers=len(ans))
        if name==vb.beam_case.CASE:
            arms=['reduce_range']
            need(r['single_light_excludes']==vb.DIGEST and r['upper_pm']<21*10**9)
        else:
            arms=['point','uniform']
        for arm in arms:
            item=r[arm]
            outcome=item['steps'][-1]
            radius=2 if arm=='reduce_range'else 3
            need(item['method']=='point'and item['radius']==radius and outcome['outcome']=='covered')
            need(item['trial']['row']['key']['sha256']==outcome['digest'])
            keep=check(j,goal,ans,k0,item['trial'],radius)
            if arm=='uniform':
                num=outcome['numerator']
                need(0<num<64 and [t['numerator']for t in item['steps']]==list(range(63,num-1,-1)))
                y=io.key(j.xyz,item['trial']['row']['key'])
                h=(io.endpoint(j,y)-j.xyz[:,2])*1000*j.sign
                keep.update(numerator=num,max_encoding_error=float(abs(h-raw*(num/64.)).max()))
            else:
                keep['states']=len(item['steps'])
            print(name,arm,keep['geometry']['minimum_mm'],keep['lamps'],flush=True)
            report[name][arm]=keep
    return dict(known_cases=True,cases=report,source=DIGEST)


if __name__=='__main__':
    ensure_isolated()
    out=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),out))
