"""Narrow research use. No Blender integration, authority, side effects or downstream action.

The caller must supply an independently registered signed same-topology chart.
An unmatched chart, incomplete evidence or inconclusive bound means defer.
Only a validated full upper certificate can omit queries within the given list.
"""
from fractions import Fraction as F
import hashlib,math,time
import numpy as np
import screen_fast as suggestion
import screen_proof as proof
import screen_split as bins
from paths import need,encoded,hashed

BOUND=F(21,1000)
SKIP='omit_only_this_list'
DEFER='undetermined'
CONTRACT=dict(version=1,units='scene_mm',parameter='positive_toward_named_along_axis',
              support='ordered_signed_single_valued_depth_chart',height_tick_m='2^-20',
              prior_mm='.008',narrow_mm='.0005',threshold_mm='.021',maximum_mm='.6',total_mm='16')


def region(j):
    near=sorted({i for tri in j.tri[j.actual_faces].tolist()for i in tri if j.moving[i]and j.demand[i]>.030})
    return sorted(near,key=lambda i:(float(np.linalg.norm(j.mm[i,:2])),i))[:16]


def fingerprint(j,nodes):
    # Content match is necessary, never sufficient for real scene identity.
    need(len(nodes)==len(set(nodes))and 1<=len(nodes)<=16 and all(type(v)is int for v in nodes))
    need(j.sign in [-1,1] and np.array_equal(j.xyz[:,:2],j.target[:,:2]))
    need(set(nodes)<=set(j.patch.ravel().tolist())and all(j.moving[i]and j.demand[i]>.030 for i in nodes))
    need(np.array_equal(j.patch,j.tri[j.support])and np.array_equal(j.free,np.flatnonzero(~j.locked)))
    need(len(j.free)>0 and not np.any(j.protected[j.free]) and j.xyz.shape==j.target.shape)
    need(np.isfinite(j.xyz).all()and np.isfinite(j.target).all())
    need(np.array_equal(j.demand,1000.*j.sign*(j.target[:,2]-j.xyz[:,2])))
    entries=[]
    for data,dt in ((j.xyz,'<f8'),(j.tri,'<i8'),(j.target,'<f8'),(j.support,'<i8'),
                    (j.free,'<i8'),(j.moving,'u1'),(j.protected,'u1')):
        x=np.asarray(data,dtype=dt)
        entries.append((list(x.shape),hashed(x.tobytes())))
    return hashed(encoded([CONTRACT,j.sign,nodes,entries]))


def validate(p,n):
    need(type(p)is dict and set(p)=={'probe','cuts','budget'})
    need(type(p['probe'])is list and len(p['probe'])==n and type(p['cuts'])is list and len(p['cuts'])<=4096)
    valid=lambda x:type(x)in (float,int)and abs(x)<1.e22 and math.isfinite(x)
    need(all(valid(x)for x in p['probe'])and valid(p['budget'])and p['budget']>=0)
    for q in p['cuts']:
        need(type(q)is list and len(q)in [4,5]and all(valid(x)for x in q))
        need(type(q[0])is int and q[0]>=0 and q[-1]>=0)


def result(chart,nodes,receipt):
    """Recompute the upper bound even with arbitrary untrusted nonnegative prices."""
    need(set(receipt)=={'content','weights','split'}and receipt['content']==fingerprint(chart,nodes))
    need(type(receipt['split'])is bool)
    w=receipt['weights']
    validate(w,len(chart.free))
    verifier=proof.Check(chart,nodes)
    value=verifier.upper(w)
    if receipt['split']:
        value=bins.improve(verifier,w,value)
    need(isinstance(value,F)and value>=0)
    return dict(bound_pm=math.ceil(value*10**9),outcome=SKIP if value<=BOUND else DEFER)


def replay(chart,nodes,receipt):
    try:
        return result(chart,nodes,receipt)
    except (ValueError,TypeError,ArithmeticError,KeyError,IndexError,AttributeError):
        return dict(bound_pm=None,outcome=DEFER)


def pressure(j,nodes,size,rounds):
    lp=suggestion.Fit(j,nodes,resolution=size)
    x=np.zeros(len(j.free))
    scores=[]
    stop='check'
    for iteration in range(rounds):
        v,new,dual=lp.solve(x)
        scores.append(float(v))
        if v<=.020:
            break
        # Iteration and score limits spend computation only. Their values
        # cannot establish infeasibility. All unexamined inputs continue.
        if v>(.040 if iteration==0 else .028):
            stop='defer'
            break
        if iteration+1<rounds:
            lp.insert(new)
            x=new
    return None if stop=='defer'else lp.weights(x,dual),scores


def screen(j,nodes):
    start=time.perf_counter()
    rounds=[]
    try:
        key=fingerprint(j,nodes)
        for n,cnt in [(2,3),(3,4)]:
            t=time.perf_counter()
            w,history=pressure(j,nodes,n,cnt)
            a=time.perf_counter()
            item=dict(level=n,forecast=history,suggestion_s=a-t)
            rounds.append(item)
            if w is None or history[-1]>.023:
                break
            receipt=dict(content=key,weights=w,split=False)
            validate(w,len(j.free))
            m=proof.Check(j,nodes)
            v=m.upper(w)
            item['bound_pm']=math.ceil(v*10**9)
            if v>BOUND and v<F(23,1000):
                receipt['split']=True
                v=bins.improve(m,w,v)
                item['tightened_pm']=math.ceil(v*10**9)
            item['check_s']=time.perf_counter()-a
            if v<=BOUND:
                return dict(receipt=receipt,outcome=SKIP,bound_pm=math.ceil(v*10**9),
                            seconds=time.perf_counter()-start,search=rounds)
            if v>F(23,1000):
                break
    except (ValueError,TypeError,ArithmeticError,IndexError,KeyError,AttributeError,RuntimeError)as exc:
        rounds.append(dict(failure=type(exc).__name__))
    return dict(receipt=None,outcome=DEFER,bound_pm=None,seconds=time.perf_counter()-start,search=rounds)
