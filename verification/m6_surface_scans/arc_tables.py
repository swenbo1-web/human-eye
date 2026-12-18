"""Local support-function oracle for forecasting the next read.

The eight measured-corner modes share per-face axes. At a fixed mode, the
intersection has arc interiors and vertices found by reflecting the current
normal about a pair of target axes. For forecasts only, no IEEE-proof claim.
"""
import numpy as np
from paths import need
from sensing import DiskBank,Program
import lens,screen_fast as sf


class Chart:
    def __init__(self,bank,delta):
        self.bank=bank
        self.f=bank.f
        ix=np.repeat(np.arange(bank.f),8)
        N=bank.N[ix]
        B=bank.B[ix]
        T=bank.disks(delta).reshape(len(ix),6,3)
        A,b,c=lens.slope(N,B,T)
        self.A,self.b=A,b
        self.interior=(A[:,:,0,0]>0)&(np.linalg.det(A)>0)&(c>0)
        W=self.inv=np.linalg.inv(np.where(self.interior[:,:,None,None],A,np.eye(2)))
        center=self.center=(W@b[:,:,:,None])[:,:,:,0]
        self.radius=np.sqrt(np.maximum(0.,(b*center).sum(-1)))
        self.scale=np.linalg.norm(b,axis=2)
        ii,jj=np.triu_indices(T.shape[1],k=1)
        v=np.cross(T[:,ii],T[:,jj])
        norm=np.square(v).sum(-1)
        w=N[:,None,:]-2*v*((N[:,None,:]*v).sum(-1)/np.maximum(norm,1.e-120))[:,:,None]
        check=(norm>1.e-25)&(w[:,:,2]>0.)&self.interior[:,ii]&self.interior[:,jj]
        d=w[:,:,:2]*(N[:,None,2:3]/np.maximum(w[:,:,2:3],1.e-120))-N[:,None,:2]
        u=np.linalg.solve(B[:,:2,:],d.transpose(0,2,1))
        valid=check&self.test(u[:,None,:,:])
        self.vertices=np.where(valid[:,None,:],u,0.)
        self.ix=ix

    def test(self,x):
        prod=self.A@x
        level=((prod-2*self.b[:,:,:,None])*x).sum(-2)
        tol=np.linalg.norm(x,axis=-2)*self.scale[:,:,None]*5.e-9+1.e-16
        return np.all((level<=tol)|(~self.interior[:,:,None]),axis=1)

    def supports(self,a):
        axis=a[self.ix].transpose(0,2,1)
        v=self.inv@axis[:,None,:,:]
        norm=np.maximum(1.e-100,(v*axis[:,None,:,:]).sum(axis=2))
        x=self.center[:,:,:,None]+v*(self.radius[:,:,None]/np.sqrt(norm))[:,:,None,:]
        answer=(self.vertices.transpose(0,2,1)@axis).max(axis=1)
        score=(x*axis[:,None,:,:]).sum(-2)
        for k in range(x.shape[1]):
            mask=self.interior[:,k,None]&self.test(x[:,k:k+1])
            answer=np.maximum(answer,np.where(mask,score[:,k,:],0.))
        z=np.where(self.interior.any(axis=1)[:,None],answer,np.inf).reshape(self.f,8,-1)
        lim=np.maximum(abs(a).sum(axis=2)*.6,.6)
        z=np.clip(z,0.,lim[:,None,:])
        for i in (1,2,4):
            p=np.flatnonzero((np.arange(8)&i)>0)
            z[:,p]=np.maximum(z[:,p],z[:,p-i])
        return z.transpose(0,2,1)

    def planes(self,source):
        origin=source[:,None,:]
        slopes=(self.A[::8]@origin[:,:,:,None])[:,:,:,0]-self.b[::8]
        return slopes/np.maximum(1.e-100,np.max(abs(slopes),axis=2,keepdims=True))


class Refine(Program):
    def __init__(self,bank,res=1,**kw):
        super().__init__(bank,sf.directions(res),**kw)
        self.maps=[Chart(bank,d)for d in bank.shifts]
        self.routes=[]
        self.changes=0
        self.refine(None)

    def refine(self,z):
        b=self.b
        count=0
        for k,m in enumerate(self.maps):
            delta=np.zeros((b.f,2))
            if z is not None:
                shifted=np.r_[z[self.x[k]],0.][b.index]
                delta=shifted[:,1:]-shifted[:,:1]
            a=m.planes(delta)
            rhs=m.supports(a)
            if z is None:
                mask=(np.abs(a).max(-1)>0.)
            else:
                limit=(rhs*z[self.mix][:,None,:]).sum(-1)
                mask=(a*delta[:,None,:]).sum(-1)>limit+1.e-7
            f,u=np.nonzero(mask)
            if not len(f):
                continue
            d=a[f,u]
            cut=np.column_stack([-d.sum(axis=1),d])
            cut[b.index[f]<0]=0.
            self.rows(np.column_stack([self.x[k,b.index[f]],self.mix[f]]),
                      np.column_stack([cut,-rhs[f,u]]),0.)
            count+=len(f)
        self.changes+=count
        return count

    def solve(self,steps=5):
        trace=[]
        for n in range(steps):
            need(self.c.run()==self.ok and self.c.getModelStatus()==self.optimal)
            p=np.asarray(self.c.getSolution().col_value)
            weights=p[self.columns]
            samples=p[self.x]
            gains=[]
            for h,x in enumerate(samples):
                a,r=self.b.energy(x)
                g=float(a@x+r)
                gains.append(g)
                if g<self.goal-p[self.errors[h]]-1.e-6:
                    self.energy(h,x)
            cuts=self.refine(p) if n+1<steps else 0
            trace.append(dict(weight=float(weights.sum()),gains=gains,cuts=cuts))
            if not cuts and min(np.asarray(gains)+p[self.errors])>=self.goal-1.e-6:
                break
        return weights,samples,trace
