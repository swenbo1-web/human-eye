"""Robust mixture check using shared per-vertex quadratic forms.

Inputs are normalized by positive z, with response scaled by square root
of projected area. Linearize *target normals* only, include rounding and
varying attached shadow boundaries. The illuminant and the target may
both be adversarial. Neither is assumed to have finite support.
"""
from math import isqrt
from pathlib import Path
import numpy as np
import lamp_proof as lp
import ray_space as rs
import proof_io as io
from paths import need,encoded,hashed

S=1<<27


def project(face,p,unit,t,v):
    # sqrt(projected area) * e * S / (||n|| ** (2*t+1)), e = v.p/pz.
    a=lp.dot(v,p)
    n=lp.dot(face,face)
    k=1000*S*abs(a)
    val=isqrt(k*k*face[2]//(2*(unit*p[2])**2*n**(2*t+1)))
    return val if a>=0 else -val


def coefficients(f,p,unit):
    x=max(0,project(f[0],p,unit,0,f[0]))
    y=max(0,project(f[1],p,unit,0,f[1]))
    t=f[2]
    z=project(t,p,unit,0,t)
    slope=[project(t,p,unit,1,q)for q in f[3]]
    alpha,beta=f[4]
    amp=sum(abs(z)+1 for z in slope)
    curve=lp.up(alpha*(abs(z)+1)+beta*amp)
    # Use the fixed nominal horizon in the ray arrangement. On the lit
    # side the signed term is a lower bound, on the dark side zero is.
    # The upper bound interpolates the vertexwise positive parts by
    # convexity. At a horizon either lower bound is valid. The worst slope
    # mismatch costs at most (amp-|z|)_+/2 plus the normalization error.
    d=2*amp
    h=min(d,max(0,z+amp))
    g=[h*s//d for s in slope]
    error=curve+lp.up(max(0,amp-abs(z)),2)+6
    return x-max(0,z),y-max(0,z),*g,error


def table(row,width):
    _,_,j,ans,y,c,r,real=row
    faces,den=lp.face_table(j.xyz,y,c,j.patch,set(ans),False)
    rows=[]
    for f in faces:
        old,new=[lp.det(*(lp.units(source[i],den)for i in f.verts))for source in (j.xyz,y)]
        t=f.raw
        need(f.curves is not None and old[2]==new[2]==t[2]and t[2]>0)
        q=lp.dot(t,t)
        derivs=[tuple(q*z-lp.dot(u,t)*p for z,p in zip(u,t))for u in f.noise]
        rows.append((old,new,t,derivs,f.curves))
    rays=rs.horizon([q[:3]for q in rows],width)
    dst=np.array([f.verts for f in faces],int)
    fields=np.asarray([[coefficients(f,p,den)for f in rows]for p in rays],dtype=np.int64)
    m=fields[:,:,0]
    n=fields[:,:,1]
    d=m-n
    # One box coefficient for each vertex (shared across all incidents),
    # and one projected residual per face (can vary with the illuminant).
    pairs=[]
    for i in np.unique(dst):
        a,b=np.where(dst==i)
        pairs.append((d[:,a],fields[:,a,b+2]))
    for k in range(len(rows)):
        pairs.append((d[:,k:k+1],fields[:,k:k+1,5]))
    # Products x x' and y y' have row errors |x|+|y| and one per
    # component for their two cross remainders. d also truncates <1.
    need(np.max(abs(fields))<1<<40 and len(rows)<100000)
    budget=np.sum(abs(fields),axis=(1,2))+len(rows)
    return rays,m,n,pairs,budget


def size(v):
    return max(sum(x*x for x in row)for row in v.tolist())


def check(row,width,doc):
    rays,m,n,pairs,budget=table(row,width)
    need(doc['rays']==hashed(encoded(rays)))
    r=len(rays)
    sizes=doc['columns']
    need(len(pairs)==len(sizes))
    blocks=io.unpack(doc['basis'],'<i4').astype(np.int64).reshape((r,-1))
    z=io.unpack(doc['support'],'<i4').astype(np.int64).reshape((r,-1))
    # For each coefficient C=L R'+R L', use a submitted P,N to cover
    # its absolute quadratic form by P P' + N N' + |C-P P'+N N'|.
    # The last term is an entrywise absolute value. Cauchy protects every
    # partial dot product, the whole subtraction, and the absolute value.
    total=size(m)+size(n)+size(z)+2*int(budget.max())
    for (d,h),(s,t)in zip(pairs,sizes):
        need(type(s)is int and type(t)is int and min(s,t)>=0)
        total+=size(d)+size(h)
    # A row's total norm over the blocks bounds the sum of absolute
    # componentwise inner products even after regrouping columns.
    total+=2*size(blocks)
    need(total<2**63)
    lower=m@m.T-n@n.T-z@z.T-budget[:,None]-budget[None,:]
    col=0
    for (d,h),(s,t)in zip(pairs,sizes):
        p=blocks[:,col:col+s]
        col+=s
        v=blocks[:,col:col+t]
        col+=t
        pos=p@p.T
        neg=v@v.T
        lhs=d@h.T
        lower-=pos+neg+np.abs(lhs+lhs.T-pos+neg)
    need(col==blocks.shape[1]and int(lower.min())>0)
    return dict(lower_pm=int(lower.min())*10**12//S**2,rays=r,columns=col,terms=len(pairs),
           faces=m.shape[1],support=z.shape[1],largest_integer=total)
