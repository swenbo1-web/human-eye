"""Lower bounds for arbitrary linear readings when checking fixed keys.

All unknowns are scaled by the original radius. Use signed scalar
products and clear the irrational normal lengths outwards. A bound valid
for the enlarged polytope below remains valid for the actual kernel.
"""
from fractions import Fraction as F
from pathlib import Path
import sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need
import surface_error as se
import certified_band as cb
import proof_io as io
from trajectory import chord_vectors,dot

TICK=10**12


def plane(n,e,tables):
    # Scale by both normal lengths. T is the affine, non-unit target normal.
    dn=math.isqrt(dot(n,n)<<256)
    de=math.isqrt(dot(e,e)<<256)
    def mul(t):
        a,b=dot(e,t),dot(n,t)
        return a*dn-b*de,abs(a)+abs(b)
    q=[t for t,z in tables]
    center,err=mul(tuple(a+b for a,b in zip(q[0],q[7])))
    co=[]
    for l in [4,2,1]:
        val,h=mul(tuple(a-b for a,b in zip(q[l],q[0])))
        co.append(val)
        err+=h
    scale=max(1,(max(map(abs,co))+TICK-1)//TICK)
    values=[(v+scale//2)//scale for v in co]
    err+=sum(abs(v-w*scale)for v,w in zip(co,values))
    rhs=(center+err+scale-1)//scale
    need(rhs>=0)
    return values,rhs


def inequalities(jobs,key):
    m=se.Tube(jobs,cb.EPS,'independent')
    _,end=m.moved(key)
    rules=[[],[]]
    for f,(tri,n,arms) in m.rows.items():
        e=chord_vectors(end,tri)
        if all(u*n[2]==w*e[2] for u,w in zip(e,n)):
            continue
        for side in (0,1):
            a,b=plane(n,e,arms[8*side:8*side+8])
            if sum(map(abs,a))>b:
                rules[side].append((dict(zip(tri,a)),b))
    for side,j in enumerate(jobs):
        for i in np.flatnonzero(key!=j.xyz[:,2]).tolist():
            gap=min((F(float(j.target[i,2]))-F(float(y[i])))*j.sign*1000
                    for y in (key,io.endpoint(j,key)))
            need(gap>=0)
            if gap<cb.EPS:
                rules[side].append(({i:TICK},math.ceil(gap*TICK/cb.EPS)))
    return rules


def contract(rules,ids,steps):
    # Any kernel vector with infinity-norm at most 1, supported on ids,
    # must also obey all the bounds deduced here.
    upper={i:TICK for i in ids}
    for it in range(steps):
        changed=False
        for row,rhs in rules:
            total=rhs*TICK+sum(abs(v)*upper.get(i,0)for i,v in row.items())
            for i,d in row.items():
                if i not in upper or not d:
                    continue
                b=(total+abs(d)-1)//abs(d)-upper[i]
                need(b>=0)
                if b<upper[i]:
                    upper[i]=b
                    changed=True
        if not changed:
            break
    return upper


def search(rules):
    # Start by ruling out a vector supported at one vertex.
    ids={i for row,rhs in rules for i,v in row.items()if abs(v)>rhs}
    candidates=sorted(ids)
    while True:
        upper=contract(rules,ids,9)
        left={i for i in ids if upper[i]>=TICK}
        if not left:
            break
        # Prefer to drop one variable whose removal contracts many others.
        gain={i:0 for i in left}
        for row,b in rules:
            value={i:abs(v)*upper[i]for i,v in row.items()if i in upper}
            total=sum(value.values())+b*TICK
            for i in set(value)&left:
                gain[i]+=sum(1 for c,h in value.items()if c!=i and c in left and total-value[i]<2*h)
        ids.remove(min(left,key=lambda i:(-gain[i],i)))
    for i in candidates:
        if i in ids:
            continue
        if max(contract(rules,ids|{i},14).values())<TICK:
            ids.add(i)
    upper=contract(rules,ids,14)
    need(max(upper.values(),default=0)<TICK)
    return dict(ids=sorted(ids),bound=len(ids),single=len(candidates),steps=14,ratio=max(upper.values(),default=0))


def prove(jobs,key):
    u,v=inequalities(jobs,key)
    a=search(u)
    b=search(v)
    c=search(u+v)
    return dict(left=a,right=b,same=c,same_positions=max(a['bound'],b['bound'],c['bound']),
                arbitrary_two_readings=(a['bound']+b['bound']+1)//2)
