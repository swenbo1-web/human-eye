"""Arbitrary power ratios of fixed lamps, with joint uncertain vertex heights.

A certificate is a sequence of integer incidence prices for every quadratic
Bernstein coefficient on a complete power partition. No fitted target values,
extreme signs, discrete ground truth or optimizer statuses are trusted.
"""
from itertools import product
from math import isqrt
from fractions import Fraction as F
import numpy as np
import proof_io as io
import lamp_proof as lp
from paths import need

Q=10**15
UNIT=10**12


def signed(v,p):
    a=lp.dot(v,p)
    h=isqrt((a*Q)**2//(lp.dot(v,v)*p[2]**2))
    return h if a>=0 else -h-int(a<0)


def ceil(a,b):
    return -((-a)//b)


def bounds(face,grid,n,p):
    # Heights h_k in [-1,1] have N uniformly spaced bins. Sample
    # numerators are -N,-N+2,...,N. Convex interpolation of the
    # positive part gives an upper bound. A single supporting sign
    # chosen at each bin center gives a lower bound throughout that bin.
    t=face.raw
    e=face.noise
    a=lp.dot(t,p)
    rad=sum(abs(lp.dot(h,p))for h in e)
    need(all(h[2]==0 for h in e))
    # ||d²(n/|n|)/ds²|| <= (2/sqrt(3))*|n'|²/n.z².
    # Linear interpolation of a function with second derivative bounded
    # by H on a bin of length 2/N costs at most H/(2N²). Sum the 3 axes.
    loss=ceil(59*436*Q*sum(lp.dot(d,d)for d in e),10000*n*n*t[2]**2)
    need(loss<Q//5)
    lows=[]
    highs=[]
    for u in grid:
        w=lp.add(tuple(v*n for v in t),lp.metric(e,u))
        b=signed(w,p)
        sign=lp.dot(w,p)
        # If every incident bin has the same sign, the support is
        # determined. Otherwise a common lower value works for both.
        v=b if sign>rad else 0 if sign<-rad else min(0,b)
        lows.append(v-loss)
        highs.append(max(b+1,0)+loss)
    return lows,highs


class Cages:
    def __init__(self,row,lights,n):
        need(2<=n<=16 and type(n)is int)
        for x,y,z in lights:
            need(all(type(t)is int for t in (x,y,z))and z>0 and max(abs(x),abs(y))<=3*z)
        self.size=n
        self.lights=lights
        _,_,j,ans,y,c,*_=row
        faces,unit=lp.face_table(j.xyz,y,c,j.patch,set(ans),False)
        self.grid=list(product(range(-n,n+1,2),repeat=3))
        self.rules=[]
        for f in faces:
            x,w=(lp.det(*(lp.units(arr[i],unit)for i in f.verts))for arr in (j.xyz,y))
            need(w[2]==x[2]==f.raw[2]>0)
            a,b=([max(0,signed(t,p))for p in lights]for t in (x,w))
            d=[s-h for s,h in zip(a,b)]
            u=[s+h for s,h in zip(a,b)]
            costs=[bounds(f,self.grid,n,l)for l in lights]
            self.rules.append((f.verts,x[2],d,u,costs))
        self.metric=2*unit**2

    def lower(self,a,b,record):
        h=sum(a)
        z=sum(b)
        need(len(a)==len(b)==len(self.lights)and min(*a,*b)>=0 and h>0 and z>0)
        den=self.metric*(2*h*z*Q**2)
        # Submitted transfer slopes have units 1e-12 mm² per unit height
        # parameter. Exact residual cancellation is *not* assumed.
        rates=io.unpack(record,'<i8').reshape((len(self.rules),3)).tolist()
        offset={}
        amount=0
        for (ids,area,d,m,values),r in zip(self.rules,rates,strict=True):
            aa=sum(x*y for x,y in zip(d,a))
            bb=sum(x*y for x,y in zip(d,b))
            med=aa*sum(x*y for x,y in zip(m,b))+bb*sum(x*y for x,y in zip(m,a))
            factor=[aa*v+bb*u for u,v in zip(a,b)]
            choice=[v[int(p>=0)]for p,v in zip(factor,values)]
            # Absolute truncation of d,m divided by Q is <=2/Q.
            # |d|<=4.36, |m-2T|<=8.72 at every actual height. Apply
            # truncation before enclosing T. 128/(2Q) covers both.
            safe=med-128*h*z*Q
            scale=area*10**6*UNIT
            def billed():
                for node,coeff in zip(self.grid,zip(*choice),strict=True):
                    cost=sum(p*v for p,v in zip(factor,coeff))
                    yield self.size*((safe-2*cost)*scale//den)-lp.dot(r,node)
            amount+=min(billed())
            for i,v in zip(ids,r):
                offset[i]=offset.get(i,0)+v
        return amount//self.size-sum(abs(s)for s in offset.values())


def verify(row,lights,document):
    # Every source mixture on the closed line is a nonnegative
    # combination of the interval endpoints. All three coefficients
    # are nonnegative for the same height realization, whatever it is.
    need(len(lights)==2)
    obj=Cages(row,lights,document['bins'])
    total=0
    a=F(0)
    floor=None
    for b0,prices in document['panels']:
        b=F(b0)
        need(a<b<=1)
        v,w=([s.numerator,s.denominator-s.numerator]for s in (a,b))
        for (u,p),data in zip(((v,v),(v,w),(w,w)),prices,strict=True):
            lo=obj.lower(u,p,data)
            need(lo>0,('unsettled coefficient',a,b,lo))
            total+=1
            floor=min(floor,lo)if floor is not None else lo
        a=b
    need(a==1)
    return dict(bins=obj.size,light_intervals=total//3,lower_pm=floor,faces=len(obj.rules),
                vertex_enclosures=len(obj.grid)*total*len(obj.rules))
