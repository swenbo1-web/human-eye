"""Reject proportional fallback even between the grid levels.

These certificates concern only scalar multiples of the specified encoded
stroke. There is no claim about different spatial profiles. Units are mm.
"""
from math import lcm,isqrt
from fractions import Fraction as F
import numpy as np
import scalar_stop as st
import mixed_bounds as mb
from paths import need

S=10**12
TICKS=100000
ALLOW=F(1,10**6)


def mass(row):
    _,_,j,_,y,c,_,_=row
    moving=np.flatnonzero(y[:,2]!=j.xyz[:,2])
    # Endpoints and any intermediate Z stay strictly below 2^-8 m.
    # With < 0.0006 m increments, half a binary32 ulp at each of
    # encoding, subtraction, weight, multiplication and summation
    # together is < 1e-9 m. No change at fixed vertices.
    need(np.max(abs(j.xyz[moving,2]))<.0038 and np.max(abs(y[moving,2]))<.0038)
    need(max(abs(y[:,2]-j.xyz[:,2]))<.00061)
    den=lcm(*(float(v).as_integer_ratio()[1]for a in (j.xyz,y,c)for v in a.ravel()))
    tri=j.patch.tolist()
    nodes=sorted(set(v for f in tri for v in f))
    x,v,t=(mb.mesh(a,nodes,den)for a in (j.xyz,y,c))
    q=np.zeros(3,dtype=object)
    phi=p=0
    for f in tri:
        n=isqrt(st.square(mb.graph(t,f)))
        a=[1000*(t[i][2]-x[i][2])for i in f]
        z=[1000*(v[i][2]-x[i][2])for i in f]
        base=sum(a)**2+st.square(a)
        joint=sum(a)*sum(z)+sum(l*r for l,r in zip(a,z))
        q+=np.array([base,-2*joint,sum(z)**2+st.square(z)],object)*n
        phi+=base*(n+1)
        p+=n
    need(q[2]>0)
    initial=F(phi,12*p*den**2)
    def upper(n):
        # Lower bound the entire residual norm on [0,n/TICKS].
        s=min(F(n,TICKS),max(F(0),F(-q[1],2*q[2])))
        d=F(q[0]+s*q[1]+s*s*q[2],12*(p+len(tri))*den**2)
        need(d>=0)
        return st.sqrtup(initial)-isqrt(d.numerator*S*S//d.denominator)+int(ALLOW*S)
    lo=0
    hi=TICKS+1
    while hi-lo>1:
        m=(hi+lo)//2
        if upper(m)<21*10**9:
            lo=m
        else:
            hi=m
    need(lo>0 and upper(lo)<21*10**9)
    return lo,upper(lo)


class Darkness:
    def __init__(self,row,candidate):
        e,u=mb.edges(row,candidate['flags'],False)
        lights=candidate['lights']
        q=mb.interval(e,u,lights,3)
        need(len(lights)>0)
        self.level=isqrt(q['before'][1]*S)+1
        v,w=st.error(row,e,u)
        # The sum of incident strengths is normalized by positive Z.
        # Reprice the angular Lipschitz constant using the actual lamps
        # if they lie inside the coarser sqrt(19) bound.
        energy=sum(isqrt(st.square(g)*S**2)+1 for g in lights)
        scale=sum(g[2]for g in lights)
        d=isqrt(19*S*S)*scale
        self.speed=st.ceildiv(v*energy,d)
        self.eps=st.ceildiv(w*energy,d*10)
        self.scale=2*(scale*u*mb.RAD)**2
        self.lamps=lights
        self.cells=[(x,tuple(b-a for a,b in zip(x,y)),mb.score(t,lights))for x,y,t in e]

    def lower(self,a,b):
        # a,b are exact proportions. Reconstruct each middle normal
        # without writing coordinates or requiring a binary32 midpoint.
        m=(a+b)/2
        w=m-a
        d,r=m.denominator,m.numerator
        gap=0
        for x,v,target in self.cells:
            n=tuple(l*d+i*r for l,i in zip(x,v))
            gap+=x[2]*mb.square(mb.score(n,self.lamps),target)[0]
        current=isqrt(gap*10**6*S*S//self.scale)
        return current-self.level-self.eps-st.ceildiv(w.numerator*self.speed,w.denominator)


def certify(row,markers,maxdepth=18):
    start,limit=mass(row)
    checks=[Darkness(row,f)for f in markers]
    # Midpoints guide the subdivision only. A leaf requires strict
    # deterioration over its full real interval, including both edges.
    todo=[(F(start,TICKS),F(1),0)]
    calls=pieces=0
    count=[0]*len(checks)
    gap=None
    while todo:
        a,b,k=todo.pop()
        winner=False
        for i,s in enumerate(checks):
            calls+=1
            cur=s.lower(a,b)
            if cur>0:
                count[i]+=1
                gap=min(gap,cur)if gap is not None else cur
                pieces+=1
                winner=True
                break
        if winner:
            continue
        if k==maxdepth:
            return dict(status='open',location=float((a+b)/2))
        m=(a+b)/2
        todo.extend(((a,m,k+1),(m,b,k+1)))
    need(gap and gap>0)
    return dict(status='excluded',through=start,uniform_low_pm=limit,leaves=pieces,covered=count,
                residual_gap=gap,calls=calls)
