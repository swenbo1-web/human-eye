"""Entrywise integer lower bound after subtracting a proposed PSD Gram matrix.

Input extremes are exact triples. z-normalized irradiance amplitudes are
weighted by sqrt(projected area in mm^2). Difference of floored amplitudes
is within one integer unit, including at the horizon. No eigensolver.
"""
from math import isqrt
from paths import need,hashed,encoded
import numpy as np
import proof_io as io
import ray_space as geom

S=1<<28


def amplitude(f,unit,p):
    x,y,z=p
    n=max(0,x*f[0]+y*f[1]+z*f[2])
    if n==0:
        return 0
    den=2*sum(a*a for a in f)*(unit*z)**2
    num=(1000*S*n)**2*f[2]
    return isqrt(num//den)


def grid(rows,unit,rays):
    a=[]
    b=[]
    for p in rays:
        u=[];v=[]
        for n,w,t in rows:
            need(n[2]==w[2]==t[2]and n[2]>0)
            z=amplitude(t,unit,p)
            u.append(amplitude(n,unit,p)-z)
            v.append(amplitude(w,unit,p)-z)
        a.append(u)
        b.append(v)
    return np.asarray(a,dtype=np.int64),np.asarray(b,dtype=np.int64)


def bound(a,b,h):
    # Even partial dot products cannot exceed this integer per-matrix bound.
    size=a.shape[1]
    maximum=lambda u:max(sum(x*x for x in row)for row in u.tolist())
    total=sum(maximum(z)for z in (a,b,h))
    # Residual budget on each K_ij is row i and j one-norm plus 2*face count.
    e=np.sum(abs(a)+abs(b),axis=1)+size
    need(total+2*int(e.max())<2**63)
    return a@a.T-b@b.T-h@h.T-e[:,None]-e[None,:]


def audit(row,width,code):
    rows,unit,rays=geom.from_real(row,width)
    a,b=grid(rows,unit,rays)
    h=io.unpack(code['factor'],'<i4').astype(np.int64).reshape((len(rays),-1))
    need(0<h.shape[1]<=2*len(rows))
    delta=bound(a,b,h)
    scale=int(delta.min())
    need(scale>0)
    return dict(lower_pm=scale*10**12//(S*S),rays=len(rays),ray_digest=hashed(encoded(rays)),
                columns=h.shape[1],tests=len(rays)*(len(rays)+1)//2)
