"""Exact checker for specified multi-light counterexamples, distinct from the search."""
from math import isqrt,lcm
from fractions import Fraction as F
from paths import need
from lamp_challenge import RAD,square
import numpy as np


def mesh(matrix,indices,unit):
    out={}
    for i in indices:
        out[i]=[]
        for v in matrix[i]:
            a,b=float(v).as_integer_ratio()
            need(unit%b==0)
            out[i].append(a*(unit//b))
    return out


def graph(chart,face):
    a,b,c=(chart[i]for i in face)
    u,v,w=(e-p for p,e in zip(a,b))
    x,y,z=(e-p for p,e in zip(a,c))
    q=u*y-v*x
    need(q>0)
    return (v*z-w*y,w*x-u*z,q)


def score(n,lights):
    # Exact real amplitude is sum of positive parts divided by |n|.
    s=sum(t*t for t in n)
    amp=sum(max(0,sum(x*y for x,y in zip(n,p,strict=True)))for p in lights)
    v=(RAD*amp)**2
    k=isqrt(v//s)
    need(s*k*k<=v<s*(k+1)**2)
    return k,k+(s*k*k<v)


def edges(row,flags,measured):
    _,_,j,ans,on,c,r,t=row
    tri=[f for f in j.patch.tolist()if any(j.xyz[i,2]!=on[i,2]for i in f)]
    ids=sorted({i for f in tri for i in f})
    base=t if measured else c
    den=lcm(2_000_000,*(float(v).as_integer_ratio()[1]for g in [j.xyz,on,base]for v in g.ravel()))
    x,y,z=(mesh(g,ids,den)for g in (j.xyz,on,base))
    for i,m in zip(ids,flags,strict=True):
        need(type(m)is int and m in (-1,0,1)and(not measured or m==0))
        need(x[i][:2]==y[i][:2]==z[i][:2])
        z[i][-1]+=m*(den//(2_000_000 if i in ans else 125_000))
    return [(graph(x,f),graph(y,f),graph(z,f))for f in tri],den


def interval(rows,unit,lights,width):
    need(len(lights)>0)
    sz=0
    for x,y,z in lights:
        need(all(type(w)is int for w in (x,y,z))and z>0)
        need(max(abs(x),abs(y))<=z*width)
        sz+=z
    old_min=old_max=new_min=new_max=0
    for u,v,t in rows:
        need(u[2]==v[2]==t[2])
        a,b,c=(score(m,lights)for m in (u,v,t))
        lo,hi=square(a,c)
        pl,ph=square(b,c)
        old_min+=u[2]*lo
        old_max+=u[2]*hi
        new_min+=u[2]*pl
        new_max+=u[2]*ph
    den=2*(sz*unit*RAD)**2
    unit0=10**18
    floors=lambda a,b:[a*unit0//den,-((-b*unit0)//den)]
    return dict(before=floors(old_min,old_max),after=floors(new_min,new_max),
                gain=floors(old_min-new_max,old_max-new_min))


def verify(row,record,width,measured):
    lights=record['lights']
    need(len(lights)>=2 and len(set(tuple(x)for x in lights))==len(lights))
    rows,den=edges(row,record['flags'],measured)
    mixed=interval(rows,den,lights,width)
    each=[interval(rows,den,[p],width)for p in lights]
    need(mixed['gain'][1]<0 and all(y['gain'][0]>0 for y in each))
    return dict(mixed=mixed,separate=each,faces=len(rows))
