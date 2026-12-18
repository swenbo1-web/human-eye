"""Exploratory continuous response boxes. Float estimates only. No decision can use these numbers."""
import itertools
import numpy as np
import screen_fast as sf
import prospect_protocol as pc
from paths import need

def slope(N,B,t):
    n=N[:,None,:]
    c=(n*t).sum(-1)
    hh=(n*n).sum(-1)
    h=(t@B)
    nu=(n@B)
    A=c[:,:,None,None]**2*(B.transpose(0,2,1)@B)[:,None,:,:]-(
        hh[:,:,None,None]*h[:,:,:,None]*h[:,:,None,:])
    b=c[:,:,None]*(hh[:,:,None]*h-c[:,:,None]*nu)
    return A,b,c


def exact_smooth(N,B,t,axes):
    """For each face intersect the angular disks. Try single-plane maxima
    and common boundary vertices obtained by reflecting the original normal."""
    A,b,c=slope(N,B,t)
    ok=(A[:,:,0,0]>0)&(np.linalg.det(A)>0)&(c>0)
    S=len(N)
    inv=np.linalg.inv(np.where(ok[:,:,None,None],A,np.eye(2)))
    center=(inv@b[:,:,:,None])[:,:,:,0]
    v=inv@axes.T
    s=(v*axes.T).sum(axis=2)
    r=np.maximum((b*center).sum(-1),0.)
    pts=center[:,:,:,None]+v*np.sqrt(r[:,:,None,None]/np.maximum(s[:,:,None,:],1.e-100))
    def feasible(x):
        prod=(A@x)
        test=((prod-2*b[:,:,:,None])*x).sum(-2)
        threshold=(np.square(x).sum(-2)**.5)*(np.square(b).sum(-1)**.5)[:,:,None]*5.e-9+1.e-16
        return np.all((test<=threshold)|(~ok[:,:,None]),axis=1)
    support=(pts*axes.T).sum(-2)
    answer=np.zeros((S,len(axes)))
    for i in range(t.shape[1]):
        active=ok[:,i,None]&feasible(pts[:,i:i+1])
        answer=np.maximum(answer,np.where(active,support[:,i],0.))
    if t.shape[1]>1:
        ii,jj=np.triu_indices(t.shape[1],k=1)
        p=np.cross(t[:,ii],t[:,jj])
        size=np.square(p).sum(-1)
        w=N[:,None,:]-2*p*((N[:,None,:]*p).sum(-1)/np.maximum(size,1.e-120))[:,:,None]
        meet=(size>1.e-25)&(w[:,:,2]>0.)&ok[:,ii]&ok[:,jj]
        y=w[:,:,:2]*N[:,None,2:3]/np.maximum(w[:,:,2:3],1.e-120)-N[:,None,:2]
        u=np.linalg.solve(B[:,:2,:],y.transpose(0,2,1))
        valid=meet&feasible(u[:,None,:,:])
        answer=np.maximum(answer,np.where(valid[:,:,None],u.transpose(0,2,1)@axes.T,0.).max(axis=1))
    return np.where(ok.any(axis=1)[:,None],answer,np.inf)


def bound(N,B,S,flags,axes):
    costs=np.empty((len(N),len(axes)))
    for flag in np.unique(flags):
        cells=np.where(flags==flag)[0]
        group=np.arange(8)&flag
        branches=[exact_smooth(N[cells],B[cells],S[cells][:,group==k],axes)
               for k in sorted(set(group.tolist()))]
        costs[cells]=np.max(branches,axis=0)
    return costs


def grid(j,choice,means=False):
    nodes=pc.window(j)
    picks={}
    for i in nodes:
        q=pc.ps.alphabet(j,i)
        z=np.sort(j.sign*(np.array(q)*1000/pc.ps.period-j.target[i,2]*1000))
        if i in choice:
            lo,hi=choice[i]
            z=z[lo:hi]
        picks[i]=z
    return picks


class Region(sf.Fit):
    """Convex hull of all per-face feasible continuations, constrained by sampled support rays."""
    def __init__(self,j,slice_map=None,resolution=4,adaptive=True):
        self.j=j
        self.ids=j.free
        self.width=len(j.free)
        self.demand=j.demand[self.ids]
        choices=self.choices=grid(j,{}if slice_map is None else slice_map)
        self.top=np.minimum(.6,self.demand+np.array([(choices[i][-1]-sf.R if i in choices else -sf.E)for i in self.ids]))
        a=np.full(j.n,-sf.E)
        b=-a
        for k,p in choices.items():
            a[k]=p[-1]-sf.R
            b[k]=p[0]+sf.R
        left,right=a.copy(),b.copy()
        for k,p in choices.items():
            if p[-1]-p[0]>=2*sf.R:
                left[k]=b[k]
                right[k]=a[k]
        self.family=[]
        faces,T,N,B,_,_,_,_=sf.geometry(j,list(choices))
        alt=(b[T]<a[T])
        flags=alt@np.array([4,2,1])
        offsets=j.demand[T][:,None,:]+np.where(sf.CUBE>0,right[T][:,None,:],left[T][:,None,:])
        S=N[:,None,:]+(offsets[:,:,1:]-offsets[:,:,:1])@B.transpose(0,2,1)
        self.raw=faces,T,N,B,S,flags
        axes=sf.directions(resolution)
        rhs=bound(N,B,S,flags,axes) if adaptive else sf.cubical(sf.form(N,B,S),flags,axes)
        arrays=sf.rows(j.index[T],np.broadcast_to(axes,(*rhs.shape,2)),rhs,self.width)
        self.family.append((*arrays,0,faces,axes))
        keep=(flags==0)
        self.faces=faces[keep]
        self.index=j.index[T[keep]]
        self.tangent=sf.form(N[keep],B[keep],S[keep])
        self.probes=[]
        self.insert(np.zeros(len(self.ids)))
        self.H,self.grad=j.quadratic()

    def refine(self,n):
        x=np.zeros(len(self.ids))
        steps=[]
        for _ in range(n):
            v,y,p=self.solve(x)
            steps.append(v)
            self.insert(y)
            x=y
        return x,steps
