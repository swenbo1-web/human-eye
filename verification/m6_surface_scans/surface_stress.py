"""Find nonnegative stresses on arbitrary families of target normal cones.

A search failure is silent. Replay uses no optimization, matrix inversions
or floating tolerances. The math only concerns non-degenerate graph faces.
"""
from pathlib import Path
from collections import defaultdict
import math,sys
from fractions import Fraction as F
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import dot,chord_vectors
import paired_stress as pairs
import cones
import certified_band as cb


def projection(m):
    parts=pairs.combine([m.rows[f][0]for f in m.parallel])
    start=set(m.closure()['remaining'])
    reps={int(h):int(h)for h in start}
    for group in parts:
        if not set(group)<=start:
            for v in group:
                reps.pop(v,None)
        else:
            reps.update({v:group[0]for v in group})
    return reps


def value(m,rep,f,k):
    tri,n,choices=m.rows[f]
    need(type(k)is int and 0<=k<len(choices) and n[2]>0)
    t=choices[k][0]
    need(dot(n,t)>0)
    return pairs.gradient(m,f,k)


def rows(m,rep):
    labels=[]
    columns=[]
    coord=sorted(set(rep.values()))
    if not coord:
        return labels,columns
    for f,k in sorted(m.slots):
        tri,n,quotes=m.rows[f]
        group=[rep.get(i)for i in tri]
        if len(set(group))<2 or dot(n,quotes[k][0])<=0:
            continue
        g=value(m,rep,f,k)
        col=tuple(sum(g[i]for i in tri if rep.get(i)==r)for r in coord)
        columns.append(col)
        labels.append((f,k))
        if not any(col):
            return labels,columns
    for r in coord:
        columns.append(tuple(int(i==r)for i in coord))
        labels.append((None,r))
    return labels,columns


def integer_kernel(columns):
    """One-dimensional circuit. Dimension is checked over the rationals."""
    size=len(columns)
    if size==1:
        return [1]if not any(columns[0])else None
    piv={}
    for row in zip(*columns,strict=True):
        v=list(row)
        for i in sorted(piv):
            if not v[i]:
                continue
            old=piv[i]
            v=[old[i]*x-v[i]*y for x,y in zip(v,old)]
            g=math.gcd(*v)
            if g:
                v=[x//g for x in v]
        i=next((s for s,x in enumerate(v)if x),None)
        if i is not None:
            piv[i]=v
    if len(piv)!=size-1:
        return None
    w=[F(1)]*size
    for i in sorted(piv,reverse=True):
        row=piv[i]
        w[i]=-sum((x*y for x,y in zip(w[i+1:],row[i+1:])),F())/row[i]
    if min(w)<=0:
        return None
    d=math.lcm(*(p.denominator for p in w))
    q=[int(p*d)for p in w]
    g=math.gcd(*q)
    need(g>0 and all(dot(q,h)==0 for h in zip(*columns)))
    return [t//g for t in q]


def suggest(labels,columns):
    if not any(f is not None for f,k in labels):
        return None
    for i,c in enumerate(columns):
        if not any(c):
            return [[*labels[i],1]]
    a=np.array([[p/max(map(abs,c))for p in c]for c in columns]).T
    n=len(columns)
    A=np.vstack([a,-a,np.ones(n)])
    rhs=np.r_[np.zeros(2*len(a)),1.]
    for r in range(4):
        cost=np.array([0. if f is None else -1.-((i+7)**r%113)/128
                       for i,(f,k)in enumerate(labels)])
        try:
            raw,_=cones.optimize(A,rhs,np.zeros(n),np.full(n,2.),cost)
        except (ValueError,ArithmeticError):
            continue
        if sum(raw)<1.e-6:
            break
        for tol in (1.e-12,1.e-9,1.e-7,0.):
            used=np.flatnonzero(raw>tol).tolist()
            if not used:
                continue
            w=integer_kernel([columns[i]for i in used])
            if w:
                return [[*labels[i],v]for i,v in zip(used,w)]
    return None


def apply(m,proof,rep):
    before=len(set(rep.values()))
    sums=defaultdict(int)
    matched=set()
    for f,k,w in proof:
        need(type(w)is int and w>0 and type(k)is int)
        if f is None:
            need(k in rep.values())
            sums[k]+=w
        else:
            need(type(f)is int and f in m.rows)
            tri=m.rows[f][0]
            g=value(m,rep,f,k)
            for i in tri:
                if i in rep:
                    sums[rep[i]]+=g[i]*w
            matched.add(f)
    need(matched and not any(sums.values()),'positive stress does not cancel')
    for f in sorted(matched):
        m.parallel[f]=['stress']
    extra=cb.join(m)
    count=len(set(projection(m).values()))
    need(count<before,'no new restriction')
    return dict(active=before,remaining=count,forced=sorted(matched),
                propagated=sum(len(p)for p in extra),rows=proof)


def reduce(m):
    audit=[]
    for t in range(len(m.initial)+1):
        rep=projection(m)
        cert=suggest(*rows(m,rep))
        if not cert:
            break
        audit.append(apply(m,cert,rep))
    return audit


def replay(m,certificates):
    for block in certificates:
        result=apply(m,block['rows'],projection(m))
        need(result==block)
