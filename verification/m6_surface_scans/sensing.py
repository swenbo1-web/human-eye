"""Forecast coupled address sets from the current chart and nominal target.

This is *not* a verifier. Quantized operator responses, angular proofs,
physical checks, authorization and aesthetics are outside this module.
"""
from collections import defaultdict
from pathlib import Path
import sys,time,math,hashlib
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cones,screen_fast as sf,lens
from paths import need
from next_read import available

BITS=(np.arange(8)[:,None]>>np.array([2,1,0])[None,:])&1
SLOPES=sf.CUBE[[1,2,3,4,5,6]]
E,R=.008,.0005


def scenarios(j,nodes,codes=(0,),fixed=None):
    # Fictitious answers for the proposal only. Never passed to the checker.
    for name in codes:
        changes=np.zeros(j.n)
        if name:
            for i in nodes:
                h=hashlib.sha256(f'proposal/{abs(name)}/{i}'.encode('ascii')).digest()[0]
                changes[i]=(.006 if h&1 else -.006)*np.sign(name)
        wanted=(j.target[:,2]+changes/1000.).astype('<f4').astype(float)
        shifts=1000*j.sign*(np.rint(wanted*2**20)/2**20-j.target[:,2])
        for i,t in (fixed or {}).items():
            shifts[i]=j.sign*1000*(t/2**20-j.target[i,2])
        yield shifts


class DiskBank:
    """2D angular domain per measured-corner mask. Prices are in scene mm."""
    def __init__(self,j,codes=(0,),fixed=None):
        self.j=j
        self.nodes=available((j,j),[])
        self.fixed=set(fixed or {})
        self.columns=np.full(j.n,-1,dtype=int)
        self.columns[self.nodes]=np.arange(len(self.nodes))
        self.names=list(codes)
        self.shifts=list(scenarios(j,self.nodes,codes,fixed))
        faces,self.t,self.N,self.B,*_=sf.geometry(j,[])
        self.face=faces
        self.labels=self.columns[self.t]
        self.exists=np.all((BITS[None,:,:]==0)|(self.labels[:,None,:]>=0),axis=2)
        self.index=j.index[self.t]
        self.f=len(faces)
        self.m=len(self.nodes)
        self.n=len(j.free)
        self.H,self.g=j.quadratic()
        self.bend,self.hi,_=cones.cone(j,np.zeros(self.n))
        self.demand=j.demand[self.t]

    def disks(self,delta):
        t=self.t
        d=self.demand[:,None,:]+BITS[None,:,:]*delta[t,None].reshape(len(t),1,3)
        widths=np.where(BITS,R,E)
        z=d[:,:,None,:]+widths[None,:,None,:]*SLOPES[None,None,:,:]
        return self.N[:,None,None,:]+(z[:,:,:,1:]-z[:,:,:,:1])@self.B[:,None,:,:].transpose(0,1,3,2)

    def tables(self,probes):
        values=[]
        rows=np.repeat(np.arange(self.f),8)
        for delta in self.shifts:
            T=self.disks(delta)
            h=lens.exact_smooth(self.N[rows],self.B[rows],T.reshape(len(rows),6,3),probes)
            z=h.reshape(self.f,8,-1)
            # Preserve monotonicity under roundoff. Missing supports are
            # upper bounded by independent depth travel for the forecast.
            lim=np.maximum(abs(probes).sum(axis=1)*.6,.6)
            z=np.clip(z,0.,lim)
            for i in (1,2,4):
                a=np.flatnonzero((np.arange(8)&i)>0)
                z[:,a]=np.maximum(z[:,a],z[:,a-i])
            values.append(z)
        return values

    def energy(self,x):
        j=self.j
        t=math.sqrt(max(j.initial*j.initial+x@self.g+.5*x@self.H@x,1.e-12))
        grad=-(self.g+self.H@x)*.5/t
        return grad,j.initial-t-grad@x


class Program:
    """Finite intent scenarios. Shared address marginals with recourse in each."""
    def __init__(self,bank,directions,goal=.024,quota=16,spatial=1.e-4,penalty=2000.):
        import highspy
        self.ok=highspy.HighsStatus.kOk
        self.bad=highspy.HighsStatus.kError
        self.optimal=highspy.HighsModelStatus.kOptimal
        self.b=bank
        self.goal=goal
        b=bank
        j=b.j
        self.c=solver=cones.make_solver()
        self.quota=quota
        K=self.K=len(b.names)
        self.mix=np.arange(8*b.f,dtype=np.int32).reshape(b.f,8)+b.m
        self.x=np.arange(K*b.n,dtype=np.int32).reshape(K,b.n)+b.m+8*b.f
        self.errors=np.arange(K,dtype=np.int32)+self.x[-1,-1]+1
        self.total=int(self.errors[-1]+1)
        weights=np.zeros(self.total)
        weights[:b.m]=1.+spatial*np.linalg.norm(j.mm[b.nodes,:2],axis=1)
        weights[self.errors]=penalty/K
        upper=np.ones(self.total)
        upper[self.mix]=b.exists
        upper[self.x]=.6
        lower=np.zeros(self.total)
        for i in b.fixed:
            lower[b.columns[i]]=1.
        need(solver.addCols(self.total,weights,lower,upper,0,[],[],[])==self.ok)
        self.columns=np.arange(b.m,dtype=np.int32)
        self.rows(self.columns[None,:],1.,float(quota))
        self.rows(self.mix,1.,1.,eq=True)
        r,u=np.nonzero(b.labels>=0)
        self.rows(np.column_stack([self.mix[r],b.labels[r,u]]),
                  np.column_stack([BITS.T[u],-np.ones(len(r))]),0.,eq=True)
        self.axes=np.asarray(directions)
        self.boxes=b.tables(self.axes)
        A=np.stack([-self.axes.sum(axis=1),self.axes[:,0],self.axes[:,1]],axis=-1)
        slots=np.broadcast_to(self.mix[:,None,:],(b.f,len(A),8)).reshape(-1,8)
        dots=np.broadcast_to(A[None,:,:],(b.f,len(A),3)).reshape(-1,3).astype(float)
        dots[np.repeat(b.index<0,len(A),axis=0)]=0.
        for h,(profile,edge)in enumerate(zip(self.boxes,b.shifts,strict=True)):
            slots2=np.repeat(self.x[h,b.index],len(A),axis=0)
            # Avoid repeated missing-corner indices. Values at missing
            # columns are zeroed above, filtered before submission.
            self.rows(np.column_stack([slots2,slots]),np.column_stack([dots,-profile.transpose(0,2,1).reshape(-1,8)]),0.)
            ix=b.columns[j.free]
            initial=np.minimum(.6,j.demand[j.free]-E)
            cap=np.minimum(.6,j.demand[j.free]+edge[j.free]-R)
            self.rows(np.column_stack([self.x[h],np.maximum(0,ix)]),
                  np.column_stack([np.ones(b.n),np.where(ix>=0,initial-cap,0.)]),initial)
            self.rows(np.broadcast_to(self.x[h],b.bend.shape),b.bend,b.hi)
            self.rows(self.x[h:h+1],1.,16.)
            self.energy(h,np.zeros(b.n))

    def rows(self,columns,a,rhs,eq=False):
        m=len(columns)
        data=np.broadcast_to(a,columns.shape)
        r,u=np.nonzero(abs(data)>1.e-9)
        ptr=np.r_[0,np.bincount(r,minlength=m).cumsum()].astype('i')
        top=np.broadcast_to(float(rhs)if np.ndim(rhs)==0 else rhs,(m,))
        low=top if eq else np.full(m,-np.inf)
        need(self.c.addRows(m,low,top,len(r),ptr,columns[r,u].astype('i'),data[r,u])!=self.bad)

    def energy(self,h,x):
        a,r=self.b.energy(x)
        self.rows(np.r_[self.x[h],self.errors[h]][None,:],np.r_[-a,-1.],r-self.goal)

    def solve(self,steps=5):
        trace=[]
        for n in range(steps):
            need(self.c.run()==self.ok and self.c.getModelStatus()==self.optimal)
            p=np.asarray(self.c.getSolution().col_value)
            weights=p[self.columns]
            samples=p[self.x]
            gains=[]
            for h,x in enumerate(samples):
                a,k=self.b.energy(x)
                g=float(a@x+k)
                gains.append(g)
                if g<self.goal-p[self.errors[h]]-1.e-6:
                    self.energy(h,x)
            trace.append(dict(weight=float(weights.sum()),gains=gains))
            if min(np.asarray(gains)+p[self.errors])>=self.goal-1.e-6:
                break
        return weights,samples,trace

    def disk_order(self,steps=5):
        p,x,trace=self.solve(steps=steps)
        nodes=self.b.nodes
        j=self.b.j
        top=sorted(zip(nodes,p),key=lambda v:(-round(v[1],9),round(np.linalg.norm(j.mm[v[0],:2]),9),v[0]))
        return dict(ids=[i for i,v in top[:self.quota]],weights=[[i,float(v)]for i,v in top if v>1.e-9],
                    forecasts=trace)


def design(j,quota=16,codes=(0,),resolution=2,steps=5):
    at=time.perf_counter()
    b=DiskBank(j,codes)
    m=Program(b,sf.directions(resolution),quota=quota)
    return dict(m.disk_order(steps),elapsed=time.perf_counter()-at)
