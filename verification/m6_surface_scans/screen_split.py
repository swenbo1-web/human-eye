"""Label-consistent optional refinement of just the non-homogeneous prices.

No optimizer is called. The same angular pressure can be proved either by
individual directions or by their sum. Only exact upper bounds are compared.
"""
from collections import defaultdict
from fractions import Fraction as F
from itertools import product
from math import lcm,ceil
import numpy as np

import screen_proof as sp
from screen_proof import need

COUNT=10**14
TICK=1<<20


def labels(m,i,n=2):
    if i not in m.pending:
        return None
    unit=1000*m.L//TICK
    z=m.xyz[i][2]+m.sign*m.d[i]
    r=15*m.unit
    lo=-(-(z-r)//unit)
    hi=(z+r)//unit
    need(hi-lo+1>=n)
    ordered=sorted((a*unit-z)*m.sign for a in range(lo,hi+1))
    return [(ordered[k*len(ordered)//n]+m.unit,ordered[(k+1)*len(ordered)//n-1]-m.unit)for k in range(n)]


def table(m,face,prices,n=2):
    tri=m.tri[face]
    ids=[i for i in tri if i in m.pending]
    N,B,d,flags=m.differentials[face]
    weight=[F(t[-1])for t in prices]
    v1=sum(x*t[1]for x,t in zip(weight,prices))
    v2=sum(x*t[2]for x,t in zip(weight,prices))
    den=lcm(v1.denominator,v2.denominator)
    axis=int(v1*den),int(v2*den)
    catalog={i:labels(m,i,n)for i in ids}
    costs=[]
    for bits in product(range(n),repeat=len(ids)):
        code=dict(zip(ids,bits))
        bank=defaultdict(list)
        for mask in product((0,1),repeat=3):
            err=[catalog[i][code[i]][b]if i in m.pending else (2*b-1)*16*m.unit for i,b in zip(tri,mask)]
            aim=m.vertex(face,[u+v for u,v in zip(d,err)])
            q=tuple(b for b,c in zip(mask,flags)if c)
            a=sp.metric(N,B,aim)
            bank[q]
            if a is not None:
                bank[q].append(a)
        need(all(bank.values()))
        views=[]
        for group in bank.values():
            combined=min(sp.support(a,axis)for a in group)/den
            if len(prices)>1:
                separated=sum(u*min(sp.support(a,t[1:3])for a in group)for u,t in zip(weight,prices))
                combined=min(combined,separated)
            views.append(combined)
        costs.append(max(views)/m.L)
    return ids,costs


def improve(m,prices,base):
    by_face=defaultdict(list)
    pending=sorted(m.pending)
    need(len(pending)<=16)
    u=F(0)
    for item in prices['cuts']:
        if len(item)==4:
            by_face[item[0]].append(item)
            tri,row,z,w=m.row(item)
            u+=z*w
    universe=np.arange(1<<len(pending),dtype=np.int64)
    total=np.zeros(len(universe),dtype=np.int64)
    ceiling=0
    for f,cell in by_face.items():
        ids,costs=table(m,f,cell,2)
        pos=0
        for i in ids:
            pos=2*pos+((universe>>pending.index(i))&1)
        t=[ceil(v*COUNT)for v in costs]
        ceiling+=max(t)
        need(min(t)>=0 and ceiling<(1<<62))
        total+=np.array(t,dtype=np.int64)[pos]
    q=F(int(total.max()),COUNT)
    return min(base,base-u+q)
