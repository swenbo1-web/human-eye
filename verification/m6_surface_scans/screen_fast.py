"""Fast, untrusted price proposals from a single signed depth chart.

Only eight target normals required per face independent of how many vertices
might be measured. No use of actual future heights. Return candidate weights
only. The independent integer verifier is the sole authority for an exclusion.
"""
from itertools import product
from collections import defaultdict
import math
import time
import numpy as np
from paths import need
import cones

CUBE=np.array(list(product((-1.,1.),repeat=3)))
E=0.008
R=0.0005
GOAL=.021


def directions(n):
    return np.array([(i,j)for i,j in product(range(-n,n+1),repeat=2)if math.gcd(i,j)==1],int)


def geometry(j,future):
    ids=j.actual_faces
    T=j.tri[ids]
    points=j.mm[T]
    e,f=(points[:,1:]-points[:,:1]).transpose(1,0,2)
    N=np.cross(e,f)
    need(np.all(N[:,2]>0))
    # Normal derivatives for coordinates u=(x1-x0,x2-x0).
    B=np.zeros((len(T),3,2))
    B[:,0,0]=-f[:,1]*j.sign
    B[:,1,0]=f[:,0]*j.sign
    B[:,0,1]=e[:,1]*j.sign
    B[:,1,1]=-e[:,0]*j.sign
    pick=np.zeros(j.n,bool)
    pick[future]=True
    mask=pick[T]
    flags=mask @ np.array([4,2,1])
    center=j.demand[T]
    # For q=w/|w|-n/|n| fixed, best remaining center, then worst
    # completion, at a pending vertex has net coefficient E-2R.
    offsets=center[:,None,:]+np.where(mask,E-2*R,E)[:,None,:]*CUBE
    # Fixed slopes are required even when one measurement is pending.
    # A common z translation of one allowed center erases its unknown shift.
    keep=mask.sum(axis=1)<=1
    extra=center[:,None,:]+np.where(mask.any(axis=1),R,E)[:,None,None]*CUBE
    S=(N[:,None,:]+(offsets[:,:,1:]-offsets[:,:,:1])@B.transpose(0,2,1))
    Y=(N[:,None,:]+(extra[:,:,1:]-extra[:,:,:1])@B.transpose(0,2,1))
    return ids,T,N,B,flags,S,Y,keep


def form(N,B,S):
    a=(N*N).sum(axis=1)[:,None]
    c=(S*N[:,None,:]).sum(axis=2)
    U=S@B
    s=U[:,:,0]
    t=U[:,:,1]
    M=B.transpose(0,2,1)@B
    h=(B*N[:,:,None]).sum(axis=1)
    r=c*c
    xx=r*M[:,0,0,None]-a*s*s
    xy=r*M[:,0,1,None]-a*s*t
    yy=r*M[:,1,1,None]-a*t*t
    x=c*(a*s-c*h[:,0,None])
    y=c*(a*t-c*h[:,1,None])
    return xx,xy,yy,x,y,c


def cubical(terms,flags,axes):
    """Directional support of each outer disk separately, grouped by label."""
    xx,xy,yy,x,y,c=terms
    det=xx*yy-xy*xy
    ok=(xx>0.)&(det>0.)&(c>0.)
    den=np.where(ok,det,1.)
    u=(yy*x-xy*y)/den
    v=(xx*y-xy*x)/den
    h=(x*u+y*v)/den
    i,d=axes.T
    # h_ellipse for possible single angular inequalities
    g=u[:,:,None]*i+v[:,:,None]*d
    q=yy[:,:,None]*(i*i)+xx[:,:,None]*(d*d)-xy[:,:,None]*(2*i*d)
    bound=np.where(ok[:,:,None],np.maximum(0.,g+np.sqrt(np.maximum(0.,q*h[:,:,None]))),np.inf)
    scores=np.empty((len(flags),len(axes)))
    for flag in np.unique(flags):
        cells=np.flatnonzero(flags==flag)
        sel=np.arange(8)&flag
        scores[cells]=np.maximum.reduce([bound[cells][:,sel==k].min(axis=1)for k in set(sel.tolist())])
    return scores


def rows(index,a,b,n):
    p,q=a[:,:,0],a[:,:,1]
    slot=np.stack([-p-q,p,q],axis=2)
    targets=np.where(index>=0,index,n)
    col=np.zeros((*slot.shape[:2],n+1))
    ix=np.arange(len(a))[:,None,None]
    jx=np.arange(a.shape[1])[None,:,None]
    col[ix,jx,targets[:,None,:]]=slot
    values=col[:,:,:n].reshape(-1,n)
    scale=np.max(np.abs(values),axis=1)
    use=np.isfinite(b.ravel())&(scale>1.e-18)&(np.max(values,axis=1)>0)
    ix=np.flatnonzero(use)
    return values[ix]/scale[ix,None],b.ravel()[ix]/scale[ix],ix,scale[ix]


class Fit:
    def __init__(self,j,future,resolution=2):
        self.j=j
        self.ids=j.free
        self.width=len(self.ids)
        self.future=future
        self.demand=j.demand[self.ids]
        self.top=np.minimum(.6,self.demand+np.where(np.isin(self.ids,future),E-2*R,-E))
        need(len(self.ids)and np.all(self.top>=0))
        self.family=[]
        faces,T,N,B,flags,S,Y,keep=geometry(j,future)
        g=form(N,B,S)
        axes=directions(resolution)
        rhs=cubical(g,flags,axes)
        arrays=rows(j.index[T],np.broadcast_to(axes,(*rhs.shape,2)),rhs,self.width)
        self.family.append((*arrays,0,faces,axes))
        self.faces=faces[keep]
        self.index=j.index[T[keep]]
        self.tangent=form(N[keep],B[keep],Y[keep])
        self.probes=[]
        self.insert(np.zeros(len(j.free)))
        self.H,self.grad=j.quadratic()
        self.primary=None

    def insert(self,x):
        xx,xy,yy,g,h,c=self.tangent
        v=np.r_[x,0.][self.index]
        d=v[:,1:]-v[:,:1]
        i,k=d[:,0,None],d[:,1,None]
        u=xx*i+xy*k
        w=yy*k+xy*i
        # Convex quadratic support at an arbitrary test point.
        a=np.stack([u-g,w-h],axis=2)
        valid=(xx>0.)&(xx*yy>xy**2)&(c>0.)
        b=np.where(valid,np.maximum(0.,(u*i+w*k)*.5),np.inf)
        arrays=rows(self.index,a,b,self.width)
        self.family.append((*arrays,1,self.faces,d))

    def solve(self,x):
        j=self.j
        value=math.sqrt(max(1.e-16,j.initial**2+self.grad@x+.5*x@self.H@x))
        gradient=-(self.grad+self.H@x)*.5/value
        bias=j.initial-value-gradient@x
        A=np.vstack([a for a,*_ in self.family]+[np.ones((1,len(x)))])
        b=np.r_[np.concatenate([r[1]for r in self.family]),16.]
        ans,p=cones.optimize(A,b,np.zeros(len(x)),self.top,-gradient)
        return float(gradient@ans+bias),ans,p

    def weights(self,x,p):
        rec=[]
        start=0
        for A,b,ix,scale,which,faces,details in self.family:
            for n in np.flatnonzero(p[start:start+len(b)]>1.e-13):
                h,t=divmod(int(ix[n]),8 if which else len(details))
                price=float(p[start+n]/scale[n])
                if which:
                    rec.append([int(faces[h]),int(t),*details[h].tolist(),price])
                else:
                    rec.append([int(faces[h]),*details[t].tolist(),price])
            start+=len(b)
        need(start+1==len(p))
        return dict(probe=x.tolist(),cuts=rec,budget=float(p[-1]))

    def search(self,n=3):
        x=np.zeros(len(self.ids))
        marks=[]
        for i in range(n):
            value,trial,p=self.solve(x)
            marks.append(value)
            if i==n-1 or value<=.020:
                break
            self.insert(trial)
            x=trial
        return dict(weights=self.weights(x,p),forecast=marks)
