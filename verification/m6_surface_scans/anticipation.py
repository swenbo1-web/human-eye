"""Before requesting more values, look for *sufficient* proofs that none will help.

All supports concern a named PL target and a prescribed future address set.
This is a research relaxation. A failed exclusion proves nothing.
"""
from fractions import Fraction as F
from collections import defaultdict
from itertools import product
from math import isqrt,lcm,gcd,floor,ceil
import math,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import prospect_protocol as pc
import certified_band as cb
import surface_stress as ss
import duality as du
from trajectory import dot,chord_vectors
from lattice import GRID,integer
import lattice_audit

TAU=F(21,1000)
R=pc.ps.rt.R
EPS=cb.EPS
ROOT=10**12
HEAD=10**9
SIGNS=tuple(product((-1,1),repeat=3))


def chart(j,answers,future):
    """If at most one future observation affects a face, keep a common inner box of
    possible slopes. If it affects two or three vertices, omit this face here.
    """
    pending=set(future)-set(answers)
    m=pc.ps.model(j,answers)
    need(pending<=set(m.base))
    m.future=sorted(pending)
    m.pending=pending
    m.original_rows=m.rows
    m.rows={}
    m.slots={}
    m.parallel={}
    one=floor(R*m.unit/1000)
    need(one>0 and F(one*1000,m.unit)<=R)
    c0=m.nominal[0]
    toward=j.sign
    m.best={}
    m.worst={}
    for i in m.base:
        d=toward*(c0[i]-m.base[i][2])
        if i in pending:
            m.best[i]=d+m.pulse-one
            m.worst[i]=d-m.pulse+one
            if i in m.initial:
                m.vertex[i]=min(F(3,5),F((d+m.pulse-2*one)*1000,m.unit))
        else:
            m.best[i]=m.worst[i]=d
    for f,(tri,n,quotes)in m.original_rows.items():
        count=len(pending.intersection(tri))
        if count>1 or count and set(tri)&m.known:
            continue
        if not count:
            array=quotes
            radii=[m.pulses[i]for i in tri]
        else:
            array=[]
            radii=[one]*3
            for _,bits in m.choices:
                raw=tuple(c0[i]+toward*(2*b-1)*one for i,b in zip(tri,bits))
                z={i:(*m.base[i][:2],val)for i,val in zip(tri,raw)}
                array.append((chord_vectors(z,tri),raw))
        m.rows[f]=tri,n,array
        present=set()
        for k,(v,z)in enumerate(array):
            if v not in present and dot(v,n)>0:
                m.slots[f,k]=v
                present.add(v)
        if set(tri).intersection(m.initial):
            d=[c0[i]-m.base[i][2] for i in tri]
            p=max(t-r for t,r in zip(d,radii))
            if p<=min(t+r for t,r in zip(d,radii)):
                m.parallel[f]=['common',p]
    m.joins=cb.join(m)
    return m


def cap(m,group):
    if not set(group)<=set(m.initial):
        return F(0)
    amount=min(m.vertex[i]for i in group)
    if len(group)==1:
        return amount
    meters=[m.jobs[0].sign*integer(m.jobs[0].xyz[i,2])for i in group]
    peak=lattice_audit.scan(meters,floor(amount*GRID/1000))[0]
    return F(1000*peak,GRID)


def limits(m):
    linked=ss.pairs.combine([m.rows[f][0]for f in m.parallel])
    free=set(m.closure()['remaining'])
    output=[]
    for g in linked:
        if set(g)<=free:
            u=cap(m,g)
            if u>0:
                output.append((list(g),u))
        free.difference_update(g)
    output.extend(([i],m.vertex[i])for i in sorted(free))
    return output


def span(a,b):
    return a*a if a>=0 else b*b if b<=0 else 0


def areas(m,tri):
    """An enclosure of all admissible doubled areas for the canonical completion.

    Future heights use any still admissible *center*. For the other vertices,
    a robust method must in particular pass the current central completion.
    """
    j=m.jobs[0]
    points={i:(*m.base[i][:2],m.nominal[0][i])for i in tri}
    mid=chord_vectors(points,tri)
    ceiling=isqrt(dot(mid,mid)*ROOT**2)+1
    affected=[i for i in tri if i in m.pending]
    if not affected:
        return ceiling-1,ceiling
    hi=0
    proj=None
    for signs in product((0,1),repeat=len(affected)):
        q=points.copy()
        for i,s in zip(affected,signs):
            v=m.best[i] if s else m.worst[i]
            x,y,z=m.base[i]
            q[i]=(x,y,z+j.sign*v)
        w=chord_vectors(q,tri)
        hi=max(hi,dot(w,w))
        prod=dot(w,mid)
        proj=prod if proj is None else min(proj,prod)
    lo=max(mid[2]*ROOT,proj*ROOT**2//ceiling)
    return lo,isqrt(hi*ROOT**2)+1


class Value:
    """Tangent bound for improving upon any already known movement a.

    For ||.|| the unnormalised area norm and arbitrary p, u=d-p, v=p-a,
      ||d-a|| - ||d-y|| <= (<u,y-a> + ||v||²/2) / ||u|| .
    Both sides are to be divided by sqrt(total area). The unknown completion d
    changes *both* depth and face area, so numerator and denominator are enclosed.
    """
    def __init__(self,m):
        self.m=m
        self.items=[(tri,*areas(m,tri))for tri,n,_ in m.original_rows.values()]
        self.amount=sum(lo for _,lo,_ in self.items)
        need(self.amount>0)

    def cut(self,ids,p,a):
        m=self.m
        unit=m.unit
        probe=defaultdict(int,p)
        old=defaultdict(int,a)
        total=0
        gradient=defaultdict(int)
        extra=0
        need(all(type(k)is int and type(x)is int and x>=0 for k,x in p.items()))
        need(all(type(k)is int and type(x)in (F,int)and x>=0 for k,x in a.items()))
        for tri,lo,hi in self.items:
            u=[m.worst[i]-probe[i] for i in tri]
            w=[m.best[i]-probe[i] for i in tri]
            v=[probe[i]-old[i]for i in tri]
            su,sw=sum(u),sum(w)
            total+=lo*(span(su,sw)+sum(span(x,y)for x,y in zip(u,w)))
            extra+=hi*(sum(v)**2+dot(v,v))
            for i,x,y in zip(tri,u,w):
                low=su+x
                high=sw+y
                extra-=2*old[i]*low*(lo if low>=0 else hi)
                gradient[i]+=high*(hi if high>=0 else lo)
        div=isqrt(12*self.amount*total)
        need(div>0)
        # Upper bound on the positive part. Combine supports before taking max(0,...).
        return F(extra*1000,2*div*unit),{i:F(gradient[i],div)for i in ids}


def encode(m,y):
    """Encode an exact start or a convenient dual probe in the chart's integer units."""
    if y is None:
        return {}
    j=m.jobs[0]
    raw=pc.io.endpoint(j,y)
    out={}
    for i in np.flatnonzero(raw!=j.xyz[:,2]).tolist():
        val=j.sign*(F(float(raw[i]))-F(float(j.xyz[i,2])))*m.unit
        need(val>0)
        out[i]=val
    return out
