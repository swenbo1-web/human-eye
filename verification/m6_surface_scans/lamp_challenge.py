"""Independent signed-light counterexample checker using integer radical intervals.

Reconstruct the given action directly. Use the grid of height bounds from
the measurements, not the post-disclosure sample, for the robustness claim.
"""
from math import isqrt,lcm
from itertools import chain
from paths import need
import numpy as np

RAD=10**24


def encoded(x,d):
    n,r=float(x).as_integer_ratio()
    need(d%r==0)
    return d//r*n


def value(a,b,c,p):
    x0,y0,z0=a
    x1,y1,z1=b
    x2,y2,z2=c
    x=(y1-y0)*(z2-z0)-(y2-y0)*(z1-z0)
    y=(x2-x0)*(z1-z0)-(x1-x0)*(z2-z0)
    z=(x1-x0)*(y2-y0)-(x2-x0)*(y1-y0)
    need(z>0)
    h=RAD*max(0,x*p[0]+y*p[1]+z*p[2])
    k=x*x+y*y+z*z
    f=isqrt(h*h//k)
    need(f*f*k<=h*h<(f+1)**2*k)
    return f,f+int(f*f*k!=h*h),z


def square(left,right):
    lo=left[0]-right[1]
    hi=left[1]-right[0]
    return min(lo*lo,hi*hi) if hi<0 or lo>0 else 0,max(lo*lo,hi*hi)


def inspect(xyz,on,src,patch,query,limit,proof,exact):
    direction=proof['point']
    need(len(direction)==3 and all(type(x)is int for x in direction))
    x,y,z=direction
    need(z>0 and abs(x)<=limit*z and abs(y)<=limit*z)
    ids=sorted(set(i for tri in patch.tolist()if any(on[i,2]!=xyz[i,2]for i in tri)for i in tri))
    vals=proof['flags']
    need(len(ids)==len(vals) and all(type(v)is int and v in [-1,0,1]for v in vals))
    if exact:
        need(not any(vals))
    unit=lcm(2_000_000,*(float(x).as_integer_ratio()[1]for ar in [xyz,src,on]for x in ar.ravel()))
    flags=dict(zip(ids,vals))
    before={}
    after={}
    goal={}
    for i,s in flags.items():
        before[i]=[encoded(v,unit)for v in xyz[i]]
        after[i]=[encoded(v,unit)for v in on[i]]
        goal[i]=[encoded(v,unit)for v in src[i]]
        need(before[i][:2]==after[i][:2]==goal[i][:2])
        goal[i][2]+=s*(unit//(2_000_000 if i in query else 125_000))
    lower=upper=original=final=0
    for a,b,c in patch.tolist():
        if any(on[i,2]!=xyz[i,2]for i in (a,b,c)):
            u,w,t=[value(g[a],g[b],g[c],direction)for g in (before,after,goal)]
            p,q=square(u,t)
            r,s=square(w,t)
            scale=u[2]
            lower+=scale*(p-s)
            upper+=scale*(q-r)
            original+=scale*q
            final+=scale*s
    bottom=2*(x*x+y*y+z*z)*(RAD*unit)**2
    factor=10**18
    need(upper<0)
    return dict(minimum_pm=lower*factor//bottom,maximum_pm=-((-upper*factor)//bottom),
                before_ceiling_pm=-((-original*factor)//bottom),
                after_ceiling_pm=-((-final*factor)//bottom))
