"""Finite local height witnesses and exact binary32 endpoint arithmetic.

All integer coordinates in this file are in units of 2^-149 metres.
No source or target positions inferred from a file name or vertex order.
"""
from itertools import combinations,product
from fractions import Fraction as F
from functools import lru_cache
import numpy as np
from paths import need

DEN=1<<149
BITS=tuple(product(range(2),repeat=3))


def unit(x):
    n,d=float(x).as_integer_ratio()
    need(d<=DEN)
    return n*(DEN//d)


def quantum(t):
    return 1<<max(0,abs(t).bit_length()-24)


def closest_scaled(x,den=1):
    # For x/den immediately below a power of two, the scale is the
    # previous exponent. Rounding up then lands on the power exactly.
    a=abs(x)
    step=quantum(a//den)
    q,r=divmod(a,step*den)
    if 2*r>step*den or 2*r==step*den and q%2:
        q+=1
    return q*step*(1 if x>=0 else -1)


def corners(center,r):
    R={.008:F(1,125000),.0005:F(1,2000000)}[float(r)]
    height=F(float(center))
    lo,hi=(height-R)*DEN,(height+R)*DEN
    def inside(x):
        u=closest_scaled(x.numerator,x.denominator)
        if u>x:
            u-=quantum(u-(u>0))
        need(u<=x<u+quantum(u+(u<0)) and u%quantum(u)==0)
        return u
    return -inside(-lo),inside(hi)


def det(a,b):
    return a[0]*b[1]-a[1]*b[0]


def convex(points):
    for i,(x,y) in enumerate(points):
        if x==y==0:
            return [[i,1]]
    for i,j in combinations(range(8),2):
        a,b=points[i],points[j]
        if det(a,b)==0 and a[0]*b[0]+a[1]*b[1]<0:
            return [[i,abs(b[0])+abs(b[1])],[j,abs(a[0])+abs(a[1])]]
    for i,j,k in combinations(range(8),3):
        a,b,c=[points[p]for p in (i,j,k)]
        l,r,t=det(b,c),det(c,a),det(a,b)
        if min(l,r,t)>0 or max(l,r,t)<0:
            return [[i,abs(l)],[j,abs(r)],[k,abs(t)]]


def child_vectors(f,points,P,current,tc,rounded):
    # Denominator 4 * DEN for both inputs, including the unrounded reference.
    h={int(v):int(i)for i,v in enumerate(f)}
    z=[]
    for p in points:
        stencil=[h[int(a)]for a in P[p]]
        B=[sum(t[l]for l in stencil)for t in tc]
        if rounded:
            B=[4*closest_scaled(b,4)for b in B]
        z.append([b-4*current[p]for b in B])
    return [(b-a,c-a)for a,b,c in zip(*z)]


def records(row,reg):
    key,role,j,ans,on,c,r,t=row
    T,parent,P,exact,native,cap=reg
    u=[unit(z) for z in native[0][:,2]]
    mm=on[:,2]!=j.xyz[:,2]
    ic=np.flatnonzero(mm[j.tri].any(1)[parent])
    flat={}
    rings={}
    for i0 in ic:
        i=int(i0)
        p=int(parent[i])
        group=j.tri[p].tolist()
        if p not in rings:
            limits=[corners(c[v,2],r[v])for v in group]
            rings[p]=[tuple(l[q]for l,q in zip(limits,w))for w in BITS]
        samples=rings[p]
        # Convex combinations use the same nonnegative coefficients
        # on the three corners of this child only.
        sol=[]
        for rounded in (False,True):
            cases=child_vectors(group,T[i],P,u,samples,rounded)
            if any(min(t)>0 or max(t)<0 for t in zip(*cases)):
                break
            weights=convex(cases)
            if weights is None:
                break
            sol.append(weights)
        if len(sol)==2:
            flat[i]=sol
    return flat


def components(T,flat):
    sets={}
    for i in flat:
        verts=set(T[i].tolist())
        for v in tuple(verts):
            verts.update(sets.get(v,()))
        for v in verts:
            sets[v]=verts
    return sorted(set(tuple(sorted(b))for b in sets.values()))


def parts(z,limit,direction):
    # d is a nonnegative integer, 0..limit inclusive. All changes
    # of |z + direction*d| exponent are at +/- powers of two.
    end=limit+1
    points={0,end}
    for h in z:
        offset=direction*h
        for i in range(24,max(abs(offset),abs(offset+limit)).bit_length()):
            B=1<<i
            for p in (B-offset,1-B-offset):
                if 0<p<=limit:
                    points.add(p)
    points=sorted(points)
    return [(a,b-1)for a,b in zip(points,points[1:])]


def endpoint(z,limit,sign):
    """Largest common shift whose final positions are all representable."""
    need(sign in (-1,1)and limit>=0)
    grid=parts(z,limit,sign)
    tried=0
    for a,b in reversed(grid):
        units=[quantum(x+sign*a)for x in z]
        need(all(step==quantum(x+sign*b)for step,x in zip(units,z)))
        k=max(units)
        residue=(-sign*z[units.index(k)])%k
        d=b-(b-residue)%k
        tried+=1
        if d>=a and all((x+sign*d)%step==0 for step,x in zip(units,z)):
            ok=all(closest_scaled(x+sign*closest_scaled(d))==x+sign*d for x in z)
            return d,ok,tried,len(grid)
    raise ArithmeticError("baseline must be representable")
