"""A certificate on every continuation of a fixed address list.

The dual is constructed numerically and re-evaluated over rational intervals.
strict_value is an offline comparator only. The policy variant never sees
the hidden true target. All heights and caps are in *scene* millimetres.
"""
from pathlib import Path
from fractions import Fraction as F
import time,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import anticipation as az
from anticipation import pc
import transition_search as tr
import agreement_bound as ab
import normal_bound as nb
import agreement as ag
import cones
from trajectory import dot,chord_vectors


def volume(m):
    total={i:0 for i in m.base}
    for tri,n,_ in m.original_rows.values():
        need(n[2]>0)
        for v in tri:
            total[v]+=n[2]
    return {i:F(c*10**6,6*m.unit**2)for i,c in total.items()}


def caps(m,limit_key):
    if limit_key is None:
        return F(3,5),F(16),None
    dx=az.encode(m,limit_key)
    a={i:F(k*1000,m.unit)for i,k in dx.items()}
    w=volume(m)
    top,amount,swept=max(a.values()),sum(a.values()),sum(v*w[i]for i,v in a.items())
    need(0<top<=F(3,5)and 0<amount<=16 and swept>0)
    return top,amount,swept


def compact(model):
    return dict(closure=model.closure()['forced'],parallel=len(model.parallel),
                retained=len(model.rows),total=len(model.original_rows),unknown=model.future)


def support(m,ids,price):
    c=F(0)
    g={i:F(0)for i in ids}
    world={i:tuple(F(v*1000,m.unit)for v in p)for i,p in m.base.items()}
    for row in price:
        w=F(row['weight'])
        f,k=row['face'],row['code']
        need(w>=0 and (f,k)in m.slots and len(row['w'])==3)
        tri,_,corners=m.rows[f]
        target={i:(*world[i][:2],F(z*1000,m.unit))for i,z in zip(tri,corners[k][1])}
        p,h=nb.exact_row(m.jobs[0],world,target,f,row['w'])
        c+=w*h
        for i,v in p.items():
            if i in g:
                g[i]-=w*v
    return c,g


def checked(m,price,previous=None,limit=None,actual=None):
    """Proof of a positive upper bound. Check all reconstructed inequalities."""
    top,budget,sweep=caps(m,limit)
    settings=az.limits(m)
    ids=[i for group,_ in settings for i in group]
    if not ids:
        need(price=={})
        return dict(upper_mm=0.,no_direction=True)
    c,g=support(m,ids,price['face'])
    if actual is not None:
        need(not m.future and previous is None and np.array_equal(m.jobs[0].tri,actual.tri))
    else:
        envelope=az.Value(m)
        start=az.encode(m,previous)
    weight=F(0)
    for line in price['objective']:
        z=F(line['weight'])
        need(z>0)
        point={int(i):F(x) for i,x in line['probe'].items()}
        need(set(point)<=set(ids)and all(v>=0 for v in point.values()))
        if actual is not None:
            b,h=ab.tangent(actual,ids,point)
        else:
            fixed={i:round(x*m.unit/1000) for i,x in point.items()}
            b,h=envelope.cut(ids,fixed,start)
        c+=z*b
        weight+=z
        for i,v in h.items():
            g[i]+=z*v
    need(weight>0)
    total=F(price['total'])
    volume_price=F(price['sweep'])
    need(total>=0 and volume_price>=0)
    c+=total*budget
    if sweep is None:
        need(volume_price==0)
    else:
        c+=volume_price*sweep
    w=volume(m)
    for i in ids:
        g[i]-=total+volume_price*w[i]
    left=F(0)
    for group,cap in settings:
        left+=min(cap,top)*max(F(0),sum(g[i]for i in group))
    res=max(F(0),(c+left)/weight)
    return dict(upper_mm=az.du.up(res),directions=len(settings),active=len(ids),
                weight=az.du.up(weight),remainder=az.du.up(left/weight))


def quantities(m,ids,groups,limit):
    top,budget,sweep=caps(m,limit)
    P=np.zeros((len(ids),len(groups)))
    loc={i:p for p,i in enumerate(ids)}
    limits=[]
    for k,(group,cap)in enumerate(groups):
        limits.append(float(min(cap,top)))
        for i in group:
            P[loc[i],k]=1.
    need(np.all(P.sum(axis=1)==1.))
    A=[np.ones(len(ids))]
    b=[float(budget)]
    if sweep is not None:
        w=volume(m)
        A.append(np.array([float(w[i])for i in ids]))
        b.append(float(sweep))
    return P,np.array(limits),np.asarray(A),np.asarray(b)


def build(m,previous=None,limit=None,actual=None,n=2048,iters=27):
    groups=az.limits(m)
    if not groups:
        return {}
    ids=np.array(sorted(i for g,_ in groups for i in g),dtype=int)
    P,upper,extra,b=quantities(m,ids,groups,limit)
    evaluator=actual if actual is not None else m.jobs[0]
    oracle=(evaluator,evaluator)
    cuts=None
    keep=set(map(int,ids))
    if any(keep.intersection(m.rows[f][0])for f,k in m.slots):
        cuts=tr.Cuts(m,ids,n,None)
    points=[evaluator.motion(previous)[ids] if previous is not None else np.zeros(len(ids))]
    for pass_number in range(iters):
        if cuts is not None and cuts.rows:
            a,r,_=cuts.problem()
            matrix,rhs=np.vstack([a,extra]),np.r_[r,b]
        else:
            matrix,rhs=extra,b
        x,value,dual,prices=tr.constrained(oracle,ids,(matrix,rhs,None),points,P,upper)
        g,k=ag.scoring(evaluator,ids,x)
        extra_now=cuts.separate(x)if cuts is not None else 0
        if (not extra_now and value<=g@x+k+2.e-8)or pass_number==iters-1:
            break
        points.append(x)
    if cuts is None:
        ce=[dict(side=0,weight=float(y),probe=ag.compress(points[i//2],ids))
                       for i,y in enumerate(prices)if y>1.e-11]
        out=dict(face=[],objective=ce)
    else:
        # A last separating pass may have appended rows. Their assigned price is zero.
        d=dual[:-len(b)]
        count=sum(len(v) for mat,v,w,s,i in cuts.rows)
        out=cuts.prices(points,np.pad(d,(0,count-len(d))),prices)
    out.update(total=float(dual[-len(b)]),sweep=float(dual[-1])if len(b)>1 else 0.)
    return out


def bound(j,answer,allowed,previous=None,limit=None,actual=None,stress=True):
    t=time.perf_counter()
    m=az.chart(j,answer,allowed)
    steps=az.ss.reduce(m)if stress else []
    a=time.perf_counter()
    price=build(m,previous,limit,actual)
    b=time.perf_counter()
    proof=checked(m,price,previous,limit,actual)
    return dict(price=price,stress=steps,model=compact(m),bound=proof,
            seconds=[a-t,b-a,time.perf_counter()-b])
