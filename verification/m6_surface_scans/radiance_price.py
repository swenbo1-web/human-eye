"""Untrusted proposal for a joint normal, radiance and height bound.

Each material triangle owns one 2D slope, but cannot choose inconsistent
heights around a common vertex. Transfer the price of these coordinates
between the local upper bounds. No numerical LP status is a proof.
"""
import numpy as np
from itertools import product
import math,time
import light_adjust as ba
import stroke
import cones
import screen_fast as sf
import lamp_search
import lighting_sources as src
import agreement
import reading_close
import proof_io
from paths import need


def scenario(j,query,key,limit=3):
    target,width=src.interval(j,query)
    z=j.xyz.copy()
    z[:,2]=proof_io.endpoint(j,key)
    field=lamp_search.Trial(j.xyz,z,target,j.patch,width)
    proof=field.seek(limit,seed=15,extra=4)
    signs=np.zeros(len(z),int)
    signs[field.nodes]=proof['flags']
    return dict(point=proof['point'],samples=[[int(i),int(signs[i])]for i in np.flatnonzero(signs)])


def hunt(j,ans,key,n,margin,cap):
    op=ba.Rebalance(j,ans,key,limit=cap)
    states=[scenario(j,ans,key)]
    stored=[key]
    for h in op.iteration(margin,n):
        states.append(scenario(j,ans,h))
        stored.append(h)
    return op,states,stored


def stress(m,ans,probe):
    field=reading_close.adverse(m.jobs,list(ans),src.pc.ps.rt.R,0,probe)
    ctx,_=reading_close.context(m.jobs,list(ans),src.pc.ps.rt.R,0,field)
    return ctx.jobs[0],field


def directions(count):
    t=np.arange(count)*(2*np.pi/count)
    raw=np.array([np.cos(t),np.sin(t)]).T
    # Include the three rays parallel to a zero edge difference, both directions.
    for p in [(1.,0.),(0.,1.),(1.,1.)]:
        q=np.array(p)/np.linalg.norm(p)
        raw[np.abs(raw@q)>1.-1.e-12]=np.sign(raw[np.abs(raw@q)>1.-1.e-12]@q)[:,None]*q
    return raw


class Envelope:
    def __init__(self,j,ans,prev,cap='original'):
        self.input=j
        self.answers=ans
        self.m=src.pc.ps.model(j,ans)
        self.j=j=self.m.jobs[0]
        self.ids=ids=j.free
        self.F,T,self.N,self.B=sf.geometry(j,[])[:4]
        self.tri=T
        self.area=self.N[:,2]*.5
        self.n=len(self.F)
        self.I=len(ids)
        self.mapping=j.index[T]
        center,radius=src.interval(self.input,ans)
        self.center=center
        self.radius=radius
        self.demand=j.demand[ids]
        top=np.zeros(j.n)
        top[ids]=np.minimum(.6,self.demand-radius[ids])
        self.kind=cap
        if cap=='point':
            top=np.minimum(top,ba.displacement(j,prev))
        elif cap=='peak':
            top=np.minimum(top,ba.displacement(j,prev).max())
        else:
            need(cap=='original')
        self.caps=top[T]
        self.upper=top[ids]
        delta=j.demand[T]
        d=delta[:,None,:]+radius[T][:,None,:]*sf.CUBE
        goal=self.N[:,None,:]+(d[:,:,1:]-d[:,:,:1])@self.B.transpose(0,2,1)
        self.curves=sf.form(self.N,self.B,goal)
        self.S=None

    def normal(self,f,d):
        s=self.N[f]+np.asarray(d)@self.B[f].T
        return s/np.linalg.norm(s,axis=-1)[:,None]

    def lights(self,states):
        self.S=states
        self.K=len(states)
        lamps=np.array([s['point']for s in states],float)
        self.lights_unit=lamps/np.linalg.norm(lamps,axis=1)[:,None]
        z=[]
        for item,ray in zip(states,self.lights_unit):
            adj=np.zeros(self.j.n)
            for i,s in item['samples']:
                adj[i]=s*self.radius[i]
            source=self.center.copy()
            source[:,2]+=adj*.001
            z.append(np.maximum(0.,stroke.normals(source,self.tri)@ray))
        self.radiance=np.array(z).T
        base=stroke.normals(self.j.xyz,self.tri)
        self.pre=(np.maximum(0.,base@self.lights_unit.T)-self.radiance)**2

    def effects(self,f,d):
        s=self.normal(f,d)
        new=np.maximum(0.,s@self.lights_unit.T)
        return self.area[f]*(self.pre[f]-(new-self.radiance[f])**2)

    def radial(self,points):
        # floating samples only; NOT used by an upper certificate.
        xx,xy,yy,x,y,c=self.curves
        p,q=points[:,:,0,None],points[:,:,1,None]
        m=p*p*xx[:,None,:]+2*p*q*xy[:,None,:]+q*q*yy[:,None,:]
        g=(x[:,None,:]*p+y[:,None,:]*q)*2.
        need((xx>0.).all()and (c>0.).all()and (xx*yy>xy*xy).all())
        scale=np.maximum(0.,np.min(g/np.maximum(m,1.e-24),axis=-1))
        cap=self.caps
        for i,k,v in ((1,0,p[:,:,0]),(2,0,q[:,:,0]),(2,1,q[:,:,0]-p[:,:,0])):
            scale=np.minimum(scale,np.where(v==0.,np.inf,np.where(v>0,cap[:,i,None],cap[:,k,None])/
                               np.maximum(abs(v),1.e-300)))
        return scale

    def sample(self,n=128,depth=4,extra=()):
        r=np.broadcast_to(directions(n),(self.n,n,2))
        if len(extra):
            r=np.concatenate([r]+[z[:,None,:] for z in extra],axis=1)
        limit=self.radial(r)
        end=limit[:,:,None]*r
        axial=np.array([1.-k/depth for k in range(depth)])
        cells=[]
        for i in range(self.n):
            v=end[i][np.linalg.norm(end[i],axis=1)>1.e-11]
            a=(axial[:,None,None]*v).reshape(-1,2)
            cells.append((a,self.effects(i,a)))
        return cells

    def probes(self,key,extra):
        field,q=stress(self.m,self.answers,key)
        trial=ba.displacement(self.j,key)[self.ids]
        if extra is not None:
            trial=extra
        dg,b=agreement.scoring(field,self.ids,trial)
        self.stressed=field
        self.adv=q
        self.g,self.bias=dg,b
        self.probe=trial

    def optimize(self,cells,tol=.0000005,cap=40,maximum=.08):
        # r_f g_f + w_f >= sum weight[k]*photo_gain(f,k) on sampled gradients
        # p_i >= g_i + (B.T r)_i      upper = bias + sum w_f + caps.p
        I,N,K=self.I,self.n,self.K
        count=3*N+I+K
        vertex=np.zeros((I,count))
        vertex[:,3*N:3*N+I]=-np.eye(I)
        objective=np.r_[np.zeros(2*N),np.ones(N),self.upper,np.zeros(K)]
        lower=np.r_[np.full(2*N,-maximum),np.zeros(N+I+K)]
        upper=np.full(count,1.)
        upper[:2*N]=maximum
        upper[-K:]=25.
        for f,(i,a,b) in enumerate(self.mapping):
            if i!=-1:
                vertex[i,2*f:2*f+2]=-1
            if a!=-1:
                vertex[a,2*f]=1
            if b!=-1:
                vertex[b,2*f+1]=1
        queries=set()
        pool=[vertex]
        report=[]
        for t in range(cap):
            A=np.vstack(pool)
            z,shadow=cones.optimize(A,np.r_[-self.g,np.zeros(len(A)-I)],lower,upper,objective)
            r=z[:2*N].reshape(N,2)
            intercept=z[2*N:3*N]
            lamb=z[-K:]
            shortage=0.
            todo=[]
            for f,(coords,data)in enumerate(cells):
                if len(data)==0:
                    continue
                residual=data@lamb-coords@r[f]-intercept[f]
                k=int(residual.argmax())
                if residual[k]>1.e-10:
                    shortage+=residual[k]
                    if (f,k) not in queries:
                        queries.add((f,k))
                        todo.append((f,k))
            est=float(self.bias+objective@z)
            report.append([len(A),est,shortage])
            if shortage<tol or not todo:
                break
            batch=np.zeros((len(todo),count))
            for i,(f,k) in enumerate(todo):
                v,w=cells[f]
                batch[i,2*f:2*f+2]=-v[k]
                batch[i,2*N+f]=-1.
                batch[i,-K:]=w[k]
            pool.append(batch)
        ledger=dict(probe=self.probe.tolist(),goal=self.adv,face=r.tolist(),
                    images=[dict(weight=float(w),**s)for s,w in zip(self.S,lamb)if w>1.e-11])
        return ledger,shadow[:I],report
