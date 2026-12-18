"""Local, upper envelope screening. Never used as permission to move."""
from pathlib import Path
from fractions import Fraction as F
import time,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import anticipation as az
import future_bound as fb
import angular_future as af
from future_bound import ag,tr


def build(m,count=32,limit=None,rounds=26):
    groups=az.limits(m)
    if not groups:
        return {}
    j=m.jobs[0]
    ids=np.array(sorted(i for g,_ in groups for i in g),dtype=int)
    P,upper,extra,b=fb.quantities(m,ids,groups,limit)
    envelope=af.Supports(m,ids,count)
    matrix=np.vstack([envelope.mat,extra])
    rhs=np.r_[envelope.rhs,b]
    ns=len(matrix)
    oracle=(j,j)
    points=[np.zeros(len(ids))]
    cuts=None
    if any(set(ids).intersection(m.rows[f][0])for f,k in m.slots):
        cuts=tr.Cuts(m,ids,2048,None)
    for step in range(rounds):
        if cuts is not None and cuts.rows:
            a,r,_=cuts.problem()
            mat,high=np.vstack([a,matrix]),np.r_[r,rhs]
        else:
            mat,high=matrix,rhs
        x,value,prices,money=tr.constrained(oracle,ids,(mat,high,None),points,P,upper)
        g,k=ag.scoring(j,ids,x)
        extra_now=cuts.separate(x)if cuts is not None else 0
        if (not extra_now and value<=g@x+k+2.e-8)or step==rounds-1:
            break
        points.append(x)
    if cuts is None:
        result=dict(face=[],objective=[dict(weight=float(y),probe=ag.compress(points[i//2],ids))
                       for i,y in enumerate(money)if y>1.e-11])
    else:
        d=prices[:-ns]
        total=sum(len(v) for _,v,_,_,_ in cuts.rows)
        result=cuts.prices(points,np.pad(d,(0,total-len(d))),money)
    result.update(angular=envelope.prices(prices[-ns:-len(b)]),
                  total=float(prices[-len(b)]),sweep=float(prices[-1])if len(b)>1 else 0.,
                  untrusted_nominal=float(value),iterations=step+1)
    return result


def checked(m,price,limit=None):
    groups=az.limits(m)
    if not groups:
        need(price=={})
        return F(0)
    top,budget,sweep=fb.caps(m,limit)
    ids=sorted(i for g,_ in groups for i in g)
    c,g=fb.support(m,ids,price['face'])
    c+=af.sum_support(m,price['angular'],g)
    envelope=az.Value(m)
    weight=F(0)
    for row in price['objective']:
        z=F(row['weight'])
        probe={int(i):round(F(x)*m.unit/1000)for i,x in row['probe'].items()}
        need(z>0 and probe.keys()<=set(ids))
        b,h=envelope.cut(ids,probe,{})
        c+=z*b
        weight+=z
        for i,v in h.items():
            g[i]+=z*v
    u=F(price['total'])
    v=F(price['sweep'])
    need(weight>0 and min(u,v)>=0)
    c+=u*budget
    need(v==0 or sweep is not None)
    if v:
        c+=v*sweep
    w=fb.volume(m)
    for group,cap in groups:
        c+=min(top,cap)*max(F(0),sum(g[i]-u-v*w[i] for i in group))
    return max(F(0),c/weight)


def run(j,answer,allowed,count=32,limit=None):
    t=time.perf_counter()
    m=az.chart(j,answer,allowed)
    steps=az.ss.reduce(m)
    a=time.perf_counter()
    price=build(m,count,limit)
    b=time.perf_counter()
    bound=az.du.up(checked(m,price,limit))
    return dict(price=price,stress=steps,model=fb.compact(m),upper_mm=bound,
            seconds=[a-t,b-a,time.perf_counter()-b])
