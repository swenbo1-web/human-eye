"""A conservative bit budget BEFORE the reference uncertainty is resolved.

With irradiance normalized by a unit z component, roundoff in x,y,t has
step <= k. Linear error in the gain is bounded by the perimeter
k*(|x-t|+|y-t|+|x-y|) = 2k*range(x,y,t). The remainder is at most
k^2. Bound that range without making independent changes inside a pixel.
"""
from fractions import Fraction as F
from math import isqrt
import numpy as np
from sensor_target import D,Q,S
from paths import need
import verify_pixel as vp
import sensor_projection as sp


class Ranges:
    def __init__(self,B):
        self.B=B
        s=B.s
        self.base=s.exposure(3,B.L)
        self.step=max((isqrt((a*a+b*b+c*c)*Q**2//c**2)+1)for a,b,c in B.L)
        self.table={}
        self.priced={}
        self.edges=[]
        self.area=[]
        self.mask=set()
        old,new=s.tables[0],s.tables[2]
        for r in (0,2):
            for f in s.narrow[r]:
                if any(old[i,2]!=new[i,2]for i in f):
                    self.mask.update(p for p,_ in vp.pixels(s,[s.shapes[r][i]for i in f]))
        ordered={}
        for k,f in enumerate(B.incidence):
            a=sum((v for i,v in vp.pixels(s,[s.xy[j]for j in f])if i in self.mask),F(0))
            self.area.append(a)
            for i,j in sp.cycle(f):
                if (j,i) in ordered:
                    other=ordered.pop((j,i))
                    # The integral of the absolute edge movement over
                    # a row is <= row height times horizontal radius.
                    m=F(0)
                    for row,x,y,span in sp.strip(s.xy[i],s.xy[j]):
                        l,b,r,u=s.box
                        if b<=row<u:
                            low,high=sp.nonzero_line(min(x,y)-s.rad,max(x,y)+s.rad,l,r)
                            if any((row-b)*s.cols+t-l in self.mask for t in range(low,high)):
                                m+=span*s.rad
                    if m:
                        self.edges.append((k,other,m))
                else:
                    ordered[i,j]=k
        # s.chart has separately proved that unpaired edges stay out.
        need(all(not sp.test_rect(s.xy[i],s.xy[j],(s.box[0]-s.rad,s.box[1],
                         s.box[2]+s.rad,s.box[3]))for i,j in ordered))

    def price(self,x):
        if x not in self.priced:
            a=x.numerator
            h=x.denominator
            b=h-a
            irradiance=self.B.start,self.B.end,self.base
            value=0
            # First term, compare the three images at the nominal target.
            for i in self.mask:
                t=[a*m[i][0]+b*m[i][1]for m in irradiance]
                value+=max(t)-min(t)+2*h
            base=F(value,h*D)
            # At fixed nominal projected positions, change the radiance.
            # Every active face's angular amplitude, nominal included, is
            # bounded on 3 continuous height axes by the nodal extrema.
            drift=F(0)
            ranges=[]
            for (lo,hi,_),area in zip(self.B.table,self.area,strict=True):
                low=max(0,min(lo[:,0]*a+lo[:,1]*b))
                high=max(hi[:,0]*a+hi[:,1]*b)
                ranges.append((low,high))
                i=len(lo)//2
                need(self.B.grid[i]==(self.B.n//2,)*3)
                lower=a*lo[i,0]+b*lo[i,1]
                upper=a*hi[i,0]+b*hi[i,1]
                drift+=area*max(high-lower,upper-low)
            # Then move edges while keeping the changed radiance fixed.
            # Shared edge primitives have opposite signs and cost only
            # the difference of the neighboring radiances.
            delta=F(0)
            for f,g,move in self.edges:
                low,high=ranges[f]
                u,v=ranges[g]
                delta+=move*max(high-u,v-low)
            self.priced[x]=base,drift/(Q*h),delta/(Q*h)
        return sum(self.priced[x])

    def knots(self,x,y,prices):
        if (x,y)not in self.table:
            self.table[x,y]=[F(self.B.check(*v,b),S)
                for v,b in zip(((x,x),(x,y),(y,y)),prices,strict=True)]
        return self.table[x,y]

    def admit(self,certificate,bits):
        need(1<=bits<=30)
        step=F(self.step,Q*((1<<bits)-1))
        cost=len(self.mask)*step**2
        start=F(0)
        floor=None
        for piece in certificate['cells']:
            end=F(piece['end'])
            need(0<=start<end<=1)
            a,b,c=self.knots(start,end,piece['prices'])
            u,v=self.price(start),self.price(end)
            lower=(a-2*step*u-cost,b-step*(u+v)-cost,c-2*step*v-cost)
            mix,margin=sp.stationary(lower)
            floor=margin if floor is None else min(margin,floor)
            start=end
        need(start==1)
        return floor


def budget(B,certificate):
    r=Ranges(B)
    rates={str(b):int(r.admit(certificate,b)*10**12//1)for b in (8,9,10,11,12,13,14,15,16,17,18,19)}
    return dict(crop=B.s.box,pixels=len(r.mask),segments=len(r.table),bounds_e12=rates,
        first_proved=min(int(k)for k,v in rates.items()if v>0),
        midpoint_radiance_ranges=list(map(float,r.priced[F(1,2)])))
