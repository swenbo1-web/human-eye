"""Primal candidates and outer bounds from the same exposure trades.

No input for a hidden surface, an earlier key or a full measurement table
in solve(). Addresses (and the experiment itself) are post-disclosure.
We try finitely many exposures, then check the entire light window on
any resulting stroke. Invalid proposals are never issued as evidence.
"""
from pathlib import Path
import sys,time,os
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import reilluminate as post
import radiance_price as rp
import agreement as ag
import stroke
import shade_ceiling as sc
from paths import need

THRESHOLD=21_000_000_000


def challenge(v,states,y,k=12):
    h=stroke.encode(v.j,y)
    new=rp.scenario(v.input,v.answers,h)
    lamps=[s['point'] for s in states]+[new['point']]
    on=v.input.xyz.copy()
    on[:,2]=post.io.endpoint(v.input,h)
    field=rp.lamp_search.Trial(v.input.xyz,on,v.center,v.input.patch,v.radius)
    values,signs=field.estimate(lamps,4)
    return [dict(point=list(lamps[r]),samples=[[int(i),int(t)]for i,t in zip(field.nodes,signs[r])if t])
                    for r in np.argsort(values)[:k]if values[r]<-1.e-8]


def fixed(v):
    remaining=v.m.closure()['remaining']
    gone=sorted(set(v.ids.tolist())-set(remaining))
    for i in gone:
        v.upper[v.j.index[i]]=0.
        v.caps[v.tri==i]=0.
    return gone


def refine(v,margin=1.,count=264,div=11,steps=8,min_steps=3):
    # Generate additional adversarial height fields, including for the
    # rays already carrying an active price in the outer LP.
    states=[dict(point=list(x['point']),samples=x['samples'])for x in v.S]
    path=[]
    results=[]
    for _ in range(steps):
        v.lights(states)
        cells=v.sample(count,div)
        w,y,g=v.optimize(cells,cap=60,maximum=margin)
        bad=challenge(v,w['images'],y)
        length=len(states)
        for a in bad:
            if a not in states:
                states.append(a)
        z=.25*v.probe+.75*y
        v.probes(stroke.encode(v.j,z),z)
        estimate=float(g[-1][1]+g[-1][2])
        results.append((estimate,w,y))
        path.append(dict(estimate=estimate,states=length,additional=len(states)-length))
        if length==len(states) and len(results)>=max(2,min_steps) and abs(results[-2][0]-estimate)<1.e-6:
            break
    return results,path


def exterior(j,answers,w,tol=90000,budget=8500,rounds=8):
    """Before updating a cap to zero, prove a necessary common translation.

    If one vertex is fixed and the linearized angular gain is <=0, any
    feasible move must make the Cauchy bound tight. That forces the same
    normal, hence the same movement at all three vertices and no movement.
    """
    b=sc.Bound(j,answers,w)
    frozen=post.ls.pc.ps.model(j,answers).closure()
    layers=frozen['layers']
    for layer in layers:
        for i,entry in layer.items():
            f,code=entry
            G=b.check
            ids=G.tri[f]
            n,(u,v),_,_=G.differentials[f]
            bits=sc.sp.SIGNS[code%8]
            t=G.vertex(f,[G.d[x]+bit*b.radii[x]for x,bit in zip(ids,bits)])
            c=sc.dot(n,t)
            z=sc.dot(n,n)
            gradient=[q*z-p*c for p,q in zip(n,t)]
            first=sc.dot(u,gradient)
            second=sc.dot(v,gradient)
            costs=[-first-second,first,second]
            free=[b.caps.get(x,0)>0 for x in ids]
            need(c>0 and int(i)in ids and not all(free)and b.caps[int(i)]>0)
            need(all(h<=0 or not move for move,h in zip(free,costs)))
        for k in layer:
            i=int(k)
            b.central-=sc.F(b.caps[i],b.L)*max(0,b.grad[i])
            b.caps[i]=0
    note=b.certify(tol,budget,rounds)
    note.pop('faces')
    return dict(note,settings=[tol,budget,rounds],layers=layers)


def propose(j,answers,steps=9):
    # No knowledge of a previous result. Start from a displacement computed
    # using just this list. It has no authority as an accepted stroke.
    start=ag.zero(j)
    seed=post.ba.Rebalance(j,answers,start,limit='original')
    h,_=seed.proposal()
    pool=[rp.scenario(j,answers,h)]
    v=rp.Envelope(j,answers,start)
    gone=fixed(v)
    v.lights(pool)
    v.probes(h,None)
    proposals,path=refine(v,steps=steps,min_steps=4)
    return v,proposals,dict(log=path,forced=gone)


def try_nodes(v,y,checker,history,ratios):
    for p in ratios:
        h=checker.layout.encoded(v.ids,stroke.encode(v.j,y*(p/1000.)))
        note,trial=checker.reason(h)
        history.append(dict(note,permille=p))
        if trial:
            return trial


def solve(j,answers,view):
    """Search at fixed readings. All trials checked with the original robust tests."""
    v,series,meta=propose(j,answers)
    checker=post.Issue(j,answers,ag.zero(j),view,3,'original')
    history=[]
    for ix in dict.fromkeys([len(series)-1,len(series)-2,len(series)-3]):
        if ix<0:
            continue
        estimate,w,y=series[ix]
        trial=try_nodes(v,y,checker,history,(991,994,996,998,989,986,982,976))
        if trial:
            return dict(meta,attempts=history,status='constructed',trial=trial)
    best=min(series,key=lambda q:q[0])
    if best[0]<.0214:
        bound=exterior(j,answers,best[1])
        if bound['upper_pm']<=THRESHOLD:
            return dict(meta,attempts=history,status='excluded',witness=best[1],bound=bound)
    return dict(meta,attempts=history,status='open',witness=best[1])
