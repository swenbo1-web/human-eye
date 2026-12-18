"""Forecast receivers using only a nominal surface and current protected chart.

The sampler only outputs an order of vertex questions. Prior readouts from
other policies or a retrospective oracle are not arguments of this code.
"""
from pathlib import Path
import sys,time,math,hashlib
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import focus_value as fv


def forecast(engine,scenario):
    for i in engine.options:
        if scenario==0:
            offset=0.
        else:
            name='order-v1/'+str(abs(scenario))+'/'+str(i)
            v=hashlib.sha256(name.encode('ascii')).digest()[0]
            offset=np.sign(scenario)*(.006 if v%2 else -.006)
        engine.set_answer(i,engine.changes(i,offset))


def cost(engine,steps):
    """Compute per-reading directional losses under width expansion.

    Endpoint angular progress is linear in the target graph's *unnormalized*
    normal. The response law and the cone contact multipliers offer different
    surrogates for choosing a position to forget. Neither is certified geometry.
    """
    f=engine
    score,x=f.problem(None,None,steps=steps)
    v=np.r_[x,0.][f.labels]
    delta=np.einsum('fij,fj->fi',f.D,v)
    base=f.current
    t=f.active
    y=f.prior[t]
    w=f.radii[t]
    restored=w<fv.EPS
    center=f.j.demand[t]
    loss=np.zeros(f.j.n)
    price=np.zeros(f.j.n)
    tilt=np.zeros(f.j.n)
    # Directional change due to re-widening each response, distributed
    # over exactly the active rows of the initial supporting-plane LP.
    steep=np.einsum('fij,fj->fi',f.metric,v)
    costate=f.costate.sum(axis=1)
    relief=steep*(y-center)+(fv.EPS-w)*abs(steep)
    scale=np.maximum(np.linalg.norm(steep,axis=1),1.e-12)
    terms=np.maximum(relief,0)*restored
    # Normalization avoids a preference for very small or very oblique faces.
    budget=(steep*y-w*abs(steep)).sum(axis=1)
    frac=np.maximum(0,terms-np.maximum(0,budget[:,None]))/scale[:,None]
    arc=np.linalg.norm(delta,axis=1)/np.linalg.norm(base,axis=1)
    charge=np.maximum(0,terms*costate[:,None])
    for z,a in [(price,charge),(loss,frac),(tilt,frac*np.minimum(arc[:,None],.4))]:
        np.add.at(z,t.ravel(),a.ravel())
    return score,price,loss,tilt


def order(j,nodes,quota=16,scenarios=(0,-1,1),steps=2,feature='blend'):
    t=time.perf_counter()
    need(0<quota<=len(nodes)and len(nodes)==len(set(nodes)))
    scenarios=list(scenarios)
    engines=[]
    for code in scenarios:
        engine=fv.Local(j,nodes)
        forecast(engine,code)
        engines.append(engine)
    trace=[]
    remaining=sorted(nodes)
    while len(remaining)>quota:
        total=np.zeros(j.n)
        values=[]
        for f in engines:
            value,price,margin,tilt=cost(f,steps)
            values.append(value)
            for signal,weight in [(price,1.),(margin,.3),(tilt,.7)]:
                if feature!='blend':
                    if feature==('price'if signal is price else 'margin'if signal is margin else 'tilt'):
                        weight=1.
                    else:
                        continue
                signal[signal<1.e-10]=0.
                if signal.sum()>1.e-10:
                    total+=signal*(weight/signal.sum())
        rank=sorted(remaining,key=lambda i:(round(float(total[i]),10),-round(f.dist[i],10),i))
        drop=min(len(rank)-quota,max(1,min(12,sum(total[i]<1.e-10 for i in rank))))
        for i in rank[:drop]:
            for g in engines:
                g.prior[i]=j.demand[i]
                g.radii[i]=fv.EPS
        trace.append(dict(left=len(rank),removed=rank[:drop],peak=max(total),floor=total[rank[0]],
                          proxy=values))
        remaining=rank[drop:]
    return dict(ids=sorted(remaining),history=trace,seconds=time.perf_counter()-t)
