"""Small, correlated candidate regions. All forecasts recompute the protected feasible cone.

The scoring input is a signed nominal surface, never a true response field from
another policy. LP values are kept separate from robust gain certificates.
"""
from pathlib import Path
import sys,time,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import focus_value as fv,prune


def around(j,nodes,quota,fixed,style=0):
    p=sorted(nodes)
    fixed=set(fixed)
    need(len(fixed)<quota and fixed<=set(p)and len(p)>=quota)
    xy=j.mm[p,:2]
    heap=[]
    def add(cost):
        rank=sorted(range(len(p)),key=lambda i:(cost[i],p[i]))
        new=set(fixed)
        for i in rank:
            new.add(p[i])
            if len(new)==quota:
                break
        row=tuple(sorted(new))
        if row not in heap:
            heap.append(row)
    dist=np.linalg.norm(xy,axis=1)
    add(dist)
    add(-j.demand[p])
    base=sorted(dist)[quota-1]
    for x,y in [(1,0),(0,1),(-1,0),(0,-1),(1,1),(-1,1),(-1,-1),(1,-1)]:
        delta=base*np.array([x,y])*.49
        add(np.linalg.norm(xy-delta,axis=1))
    # Four ellipses with the same area, all centred on the registered origin.
    for x,y in ((1.,0.),(0.,1.),(.707,.707),(.707,-.707)):
        v=xy@np.array([x,y])
        add(dist**2-.72*v**2)
    if style:
        for u in [1.3,1.7,2.]:
            add(dist+u*base*j.locked[p].astype(float))
            add(dist+u*base*(~j.locked[p]).astype(float))
    return heap


def seed(j,nodes,fixed,code):
    f=fv.Local(j,nodes)
    prune.forecast(f,code)
    for i,v in fixed.items():
        f.radii[i]=fv.EPS
        f.set_answer(i,v)
    return f


def simulate(j,nodes,heaps,fixed,scenarios,steps):
    scores=np.zeros((len(heaps),len(scenarios)))
    for column,code in enumerate(scenarios):
        f=seed(j,nodes,fixed,code)
        p=f.prior.copy()
        for row,choice in enumerate(heaps):
            f.radii[:]=fv.EPS
            f.prior[:]=j.demand
            selected=list(choice)
            f.radii[selected]=fv.R
            f.prior[selected]=p[selected]
            scores[row,column]=f.problem(None,None,steps=steps)[0]
    return scores


def select(j,nodes,budget,fixed,codes=(0,1,-1,2,-2),steps=2):
    start=time.perf_counter()
    options=around(j,nodes,budget,fixed)
    score=simulate(j,nodes,options,fixed,codes,steps)
    # The no-shift layout remains the default on the entire successful plateau.
    # Do not award unlimited value to predicted movement well beyond the gate.
    value=np.minimum(score,fv.GATE*1.25).sum(axis=1)/(len(codes)*fv.GATE*1.25)
    distance=np.array([len(set(t)-set(options[0]))for t in options])
    estimate=value-.006*distance
    ix=int(estimate.argmax())
    if estimate[ix]-estimate[0]<.045:
        ix=0
    answer=list(fixed)+sorted(set(options[ix])-set(fixed))
    return dict(ids=answer,chosen=ix,sets=options,predictions=score.tolist(),
                advantages=estimate.tolist(),seconds=time.perf_counter()-start)


def design(j,nodes,option):
    need(option=='regions')
    return select(j,nodes,16,{})
