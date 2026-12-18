"""Necessary and sufficient test components for the independent per-vertex target box.

The parity-generated jobs provide only normal constraints. Neither objectives
nor mass integrals are taken from their auxiliary caches.
"""
from fractions import Fraction as F
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import mixture as mx
import agreement as ag
import agreement_bound as ab
import normal_barrier as barrier
import normal_bound as nb
import duality as du


def closure(jobs,views):
    # A strictly positive dot product makes the original angular superlevel
    # set a pointed cone. Equality with the tangent at the starting normal
    # requires a parallel normal, hence (fixed XY) a common translation.
    remaining=set(ab.models(jobs))
    n=len(remaining)
    history=[]
    seen=set()
    cuts=[]
    origin=ag.zero(jobs[0])
    for index,j in enumerate(views):
        for f,ids,a in barrier.edges(j,origin):
            relevant=(f,tuple((x>0)-(x<0) for x in a))
            if relevant not in seen:
                cuts.append((index,f,ids,a))
                seen.add(relevant)
    while True:
        new={}
        for side,f,ids,a in cuts:
            keep=[(i,s)for i,s in zip(ids,a) if i in remaining]
            if len(keep)==3 or any(s>0 for i,s in keep):
                continue
            for v,_ in keep:
                new.setdefault(str(v),[side,f])
        if not new:
            break
        history.append(new)
        remaining.difference_update(map(int,new))
    return dict(eligible=n,remaining=sorted(remaining),layers=history,forced=n-len(remaining),
                necessary_rows=len(cuts),cover=len(views))


def upper(jobs,views,guard,charges):
    need(guard==closure(jobs,views))
    ids=set(guard["remaining"])
    if not ids:
        return dict(upper_mm=0.,forced=True)
    targets=[du.exact_targets(j) for j in jobs]
    hi={i:min(d[i] for d in targets) for i in ids}
    coeff={i:F(0) for i in ids}
    total,weight=F(0),F(0)
    for line in charges["objective"]:
        mass=F(line['weight'])
        need(mass>0 and line['side'] in (0,1))
        q={int(i):F(v) for i,v in line['probe'].items()}
        c,g=ab.tangent(jobs[line['side']],ids,q)
        total+=mass*c
        weight+=mass
        for i in ids:
            coeff[i]+=mass*g[i]
    need(weight>0)
    coords={}
    for line in charges["face"]:
        k=line["side"]
        need(0<=k<len(views))
        j=views[k]
        need(line["face"]in j.support and len(line["w"])==3)
        if k not in coords:
            ids_here=np.unique(j.patch).tolist()
            coords[k]=[mx.exact_xyz(x,ids_here)for x in (j.xyz,j.target)]
        g,b=nb.exact_row(j,*coords[k],line["face"],line["w"])
        amount=F(line["weight"])
        need(amount>=0)
        total+=b*amount
        for i,a in g.items():
            if i in ids:
                coeff[i]-=amount*a
    rest=sum(max(0,w)*hi[i] for i,w in coeff.items())
    bound=(total+rest)/weight
    need(bound>=0)
    return dict(upper_mm=du.up(bound),remainder_mm=du.up(rest/weight),
                supporting_planes=len(charges['face']),tangents=len(charges['objective']))
