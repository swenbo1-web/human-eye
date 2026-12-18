"""A face support valid *before* the future heights arrive.

For a held stroke w, the signed no-loss expression t·(w/|w|-n/|n|)
is affine in the target heights. One choice of most favorable answer endpoints
simultaneously maximises it at every uncertainty corner. The most favorable
endpoint may depend on the face and on w. We relax to independent face choices.

The pressure on two independent vertex differences is bounded via ellipses.
All accepted rows are rebuilt from integer data. No measured values are imputed.
"""
from fractions import Fraction as F
from itertools import product
from math import isqrt
import numpy as np
from paths import need
from trajectory import chord_vectors,dot
import anticipation as az

SCALE=10**8


def shifts(m,f):
    tri,n,_=m.original_rows[f]
    j=m.jobs[0]
    axis=[]
    for i in tri[1:]:
        p={v:m.base[v]for v in tri}
        x,y,z=p[i]
        p[i]=x,y,z+j.sign
        axis.append(tuple(x-y for x,y in zip(chord_vectors(p,tri),n)))
    need(all(v[2]==0 for v in axis))
    return tri,n,axis


def ranges(m,tri):
    """Integer height center limits, and admissible half width in the same units."""
    q=[]
    J=m.jobs[0]
    delta=m.unit*az.R/1000
    need(delta.denominator==1)
    for i in tri:
        if i in m.pending:
            z=az.pc.ps.alphabet(J,i)
            tick=F(m.unit,az.pc.ps.period)
            low,high=min(z)*tick,max(z)*tick
            need(low.denominator==1 and high.denominator==1)
            q.append(([int(low),int(high)],int(delta)))
        else:
            q.append(([m.nominal[0][i]],m.pulses[i]))
    return q


def all_goals(m,tri):
    choices=ranges(m,tri)
    values=[]
    for pos in product(*(u for u,_ in choices)):
        group=[]
        for signs in az.SIGNS:
            p={i:(*m.base[i][:2],x+s*r) for i,x,s,(_,r) in zip(tri,pos,signs,choices,strict=True)}
            group.append(chord_vectors(p,tri))
        values.append(group)
    return values


def exact_one(n,axis,t,v):
    """Enclose the support of x'Ax<=2b'x. x in integer-height units, not rounded."""
    a=dot(n,n)
    c=dot(n,t)
    if c<=0:
        return None
    u,w=axis
    def form(r,s):
        return c*c*dot(r,s)-a*dot(t,r)*dot(t,s)
    def rhs(r):
        return c*(a*dot(t,r)-c*dot(n,r))
    aa,ab,bb=form(u,u),form(u,w),form(w,w)
    b=rhs(u),rhs(w)
    det=aa*bb-ab*ab
    if aa<=0 or det<=0:
        return None
    def adj(r,s):
        return bb*r[0]*s[0]-ab*(r[0]*s[1]+r[1]*s[0])+aa*r[1]*s[1]
    return F(adj(v,b)+isqrt(adj(v,v)*adj(b,b))+1,det)


def exact_row(m,face,v,groups=None):
    """v acts on (y1-y0,y2-y0), in units of SCALE. Report in mm."""
    tri,n,axis=shifts(m,face)
    need(len(v)==2 and all(type(a)is int for a in v))
    corners=groups if groups is not None else all_goals(m,tri)
    high=F(0)
    for group in corners:
        bound=[exact_one(n,axis,t,v)for t in group]
        ok=[s for s in bound if s is not None]
        need(ok and min(ok)>=0)
        high=max(high,min(ok))
    return dict(zip(tri,(F(-sum(v),SCALE),F(v[0],SCALE),F(v[1],SCALE)),strict=True)),high*F(1000,m.unit*SCALE)


def proposals(m,f,angles):
    """Floating point discovery of supports only. No safety decision here."""
    tri,n,axis=shifts(m,f)
    t=np.asarray(all_goals(m,tri),dtype=float)
    h=np.asarray(n,dtype=float)
    at=np.asarray(axis,dtype=float)
    nz=h[2]
    h/=nz
    at*=m.unit/1000/nz
    t/=nz
    a=h@h
    c=t@h
    d=t@at.T
    b=c[:,:,None]*(a*d-c[:,:,None]*(at@h))
    g=(at@at.T)
    aa=c*c*g[0,0]-a*d[:,:,0]**2
    ab=c*c*g[0,1]-a*d[:,:,1]*d[:,:,0]
    bb=c*c*g[1,1]-a*d[:,:,1]**2
    det=aa*bb-ab*ab
    a1,a2=b[:,:,0],b[:,:,1]
    J=((aa>0)&(det>0)&(c>0))
    den=np.where(J,det,1.)
    p1=(bb*a1-ab*a2)/den
    p2=(aa*a2-ab*a1)/den
    u=angles[None,None,:,0]/SCALE
    w=angles[None,None,:,1]/SCALE
    r=(p1*a1+p2*a2)[:,:,None]/den[:,:,None]
    tv=p1[:,:,None]*u+p2[:,:,None]*w
    tw=bb[:,:,None]*u*u+aa[:,:,None]*w*w-2.*ab[:,:,None]*u*w
    val=np.maximum(0.,tv+np.sqrt(np.maximum(0.,r*tw)))
    upper=np.where(J[:,:,None],val,np.inf).min(axis=1).max(axis=0)
    return upper


class Supports:
    def __init__(self,m,ids,count):
        assert count%8==0 and count>0
        a=2*np.pi*np.arange(count)/count
        self.angles=np.rint(SCALE*np.stack([np.cos(a),np.sin(a)],axis=1)).astype(np.int64)
        d=self.angles.astype(float)/SCALE
        axes=np.c_[-d.sum(axis=1),d]
        rows=[]
        self.pending=[]
        pos={i:z for z,i in enumerate(ids)}
        for f,(tri,n,_)in m.original_rows.items():
            if not m.pending.intersection(tri)or not pos.keys()&set(tri):
                continue
            cap=proposals(m,f,self.angles)
            out=np.zeros((len(cap),len(pos)))
            for slot,i in enumerate(tri):
                if i in pos:
                    out[:,pos[i]]=axes[:,slot]
            use=np.isfinite(cap)&(np.max(out,axis=1)>1.e-10)
            if use.any():
                rows.append((out[use],cap[use]))
                self.pending.extend((f,k)for k in np.flatnonzero(use))
        self.mat=np.vstack([a for a,b in rows])if rows else np.zeros((0,len(ids)))
        self.rhs=np.concatenate([b for a,b in rows])if rows else np.zeros(0)

    def prices(self,dual):
        need(len(dual)==len(self.pending))
        return [dict(face=int(f),v=self.angles[k].tolist(),weight=float(z))
                for (f,k),z in zip(self.pending,dual)if z>1.e-12]


def sum_support(m,price,g):
    c=F(0)
    cache={}
    for row in price:
        f=row['face']
        w=F(row['weight'])
        need(w>=0)
        if f not in cache:
            cache[f]=all_goals(m,m.original_rows[f][0])
        p,h=exact_row(m,f,row['v'],cache[f])
        c+=w*h
        for i,v in p.items():
            if i in g:
                g[i]-=w*v
    return c
