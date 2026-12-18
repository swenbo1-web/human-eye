"""Compare integer survey plans BEFORE the owner produces the undisclosed targets.

A rejected list does not license an expanded selection. This module is for
a fixed offline research problem where the larger address domain was given
ahead of time. All proposals have the same cardinality. No move is output.
"""
from pathlib import Path
import math,sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import locks
from sensing import DiskBank,available
import conditional_cost as cc
import exchange
import screen_gate as sg

TRAIN=(0,-1,1)
TEST=(2,-2,3,-3,4,-4,5,-5)


def marginal(j,quota):
    # One hypothetical surface. Break ties by distance, never by test identity.
    price=cc.Propose((j,j),(j,j),1)
    result=price.compute(6)
    values=dict(result['weights'])
    ids=sorted(price.pricer.selectable,key=lambda i:(
        -round(values.get(i,0.),8),float(np.linalg.norm(j.mm[i,:2])),i))
    return ids[:quota],result['weights']


def forecast(j,options):
    b=DiskBank(j,TEST)
    values=[]
    for k in range(len(TEST)):
        engine=locks.Test(b,k)
        q=[float(engine.run(b.columns[p],refine=1)[0]) for p in options]
        need(all(math.isfinite(x)for x in q))
        values.append(q)
    return [list(q)for q in zip(*values)]


def choose(x,k):
    # The cap prevents a very favorable simulated response from drowning
    # out multiple adverse ones. This is only a question order, not a test.
    a=sum(min(.026,max(0.,w))for w in x)
    b=sum(w>.022 for w in x)
    return (-round(a+.001*b,8),-b,k)


def options(j,quota):
    variants=exchange.propose(j,codes=TRAIN,beam=3,quota=quota)
    model,a=marginal(j,quota)
    raw=[variants['ids'],model,*variants['initial'][1:]]
    items=[]
    for points in raw:
        ids=sorted(set(points))
        if ids not in items and len(ids)==quota and ids!=sorted(sg.region(j)):
            items.append(ids)
    return items,dict(sensitivity=variants,cost_weights=a)


def decide(j,prior):
    at=time.perf_counter()
    initial=sg.region(j)
    first=sg.replay(j,initial,prior)
    need(first['outcome']==sg.SKIP)
    nodes=available((j,j),[])
    quota=len(initial)
    need(set(initial)<=set(nodes))
    record=dict(initial=initial,bound_pm=first['bound_pm'],count=len(nodes),plans=[],scores=[],checked=[])
    if len(nodes)>quota:
        options0,details=options(j,quota)
        scores=forecast(j,options0)if options0 else []
        order=sorted(range(len(options0)),key=lambda i:choose(scores[i],i))
        record.update(plans=options0,scores=scores,order=order,search=details)
        for k in order:
            ids=options0[k]
            need(len(ids)==quota and set(ids)<=set(nodes))
            v=sg.screen(j,ids)
            record['checked'].append(v)
            if v['outcome']==sg.DEFER:
                return dict(record,proposed=ids,seconds=time.perf_counter()-at)
            r=sg.replay(j,ids,v['receipt'])
            need(r['outcome']==sg.SKIP and r['bound_pm']==v['bound_pm'])
    return dict(record,proposed=None,seconds=time.perf_counter()-at)
