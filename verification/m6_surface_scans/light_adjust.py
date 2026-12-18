"""Generate a different key from the same information. No actual target argument.

Only proposals. Local linearizations do not provide a feasibility proof.
A proposal must pass all original checks and a fresh lamp verification.
"""
import time
import numpy as np
from paths import need
import agreement as ag
import certified_band as cb
import transition_search as tr
import face_progress as fp
import lamp_search as ls
import proof_io as io
import lighting_sources as input_data


def displacement(j,key):
    return (io.endpoint(j,key)-j.xyz[:,2])*1000.*j.sign


def light_cost(j,ids,key,center,error,ratio=3):
    """Conjecture one troublesome direction and linearize its response."""
    on=j.xyz.copy()
    on[:,2]=io.endpoint(j,key)
    scene=ls.Trial(j.xyz,on,center,j.patch,error)
    witness=scene.seek(ratio,seed=15,extra=4)
    normal=center.copy()
    who=scene.nodes
    normal[who,2]+=1.e-3*error[who]*np.array(witness.pop('flags'))
    direction=np.array(witness['point'],float)
    direction/=np.linalg.norm(direction)
    u,J,_,faces=fp.slopes(j,ids,key)
    p=j.mm[faces]
    A=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])[:,2]*.5
    w=u/np.linalg.norm(u,axis=1)[:,None]
    r=np.maximum(0,tr.stroke.normals(j.xyz,faces)@direction)
    t=np.maximum(0,tr.stroke.normals(normal,faces)@direction)
    s=w@direction
    bias=np.maximum(0,s)-t
    value=A@((r-t)**2-bias**2)
    derivative=(direction-s[:,None]*w)/np.linalg.norm(u,axis=1)[:,None]
    g=(-2.*A*bias*(s>0))@np.einsum('fi,fiv->fv',derivative,J)
    need(np.isfinite(g).all()and abs(witness['value']-value)<1.e-9)
    return value,g,dict(witness,tilt=float(direction[2]))


class Rebalance:
    def __init__(self,job,answers,previous,limit='point',n=512):
        self.m=input_data.pc.ps.model(job,answers)
        self.j=j=self.m.jobs[0]
        self.layout=layout=cb.Strict(self.m)
        self.ids=ids=np.array(sorted(layout.eligible),int)
        self.margins={}
        self.prev=previous
        self.point,self.radius=input_data.interval(job,answers)
        self.n=n
        self.limit=limit
        self.old=displacement(j,previous)
        self.active=None
        self.work=[]
        self.probes=[]
        mat,vec=j.quadratic()
        i=j.index[ids]
        self.mat=mat[np.ix_(i,i)]
        self.vec=vec[i]
        self.additional=[]
        self.restrict()

    def restrict(self):
        ids,j=self.ids,self.j
        P,top=self.layout.columns(ids,True)
        self.P=P
        self.top=np.minimum(top,.6-2.5e-7)
        old=self.old
        need(set(np.flatnonzero(old))<=set(ids))
        if self.limit=='point':
            caps=old[ids]
        elif self.limit=='peak':
            caps=np.full(len(ids),old.max())
        else:
            need(self.limit=='original')
            caps=None
        if caps is not None:
            rows=list(np.eye(len(ids)))
            self.additional.extend(zip(rows,np.maximum(0.,caps-2.7e-7)))
            self.additional.append((np.ones(len(ids)),old.sum()-len(ids)*2.7e-7))
        self.bounds=[]
        self.bounds.append(self.score(np.zeros(len(ids))))
        self.refresh()

    def refresh(self):
        self.active=tr.Cuts(self.m,self.ids,self.n,self.margins)

    def score(self,x):
        g=self.mat@x
        r=np.sqrt(max(1.e-30,self.j.initial**2+float((self.vec+.5*g)@x)))
        return -.5*(g+self.vec)@self.P/r,self.j.initial-r

    def best(self,A,b):
        H=self.P
        M=A@H
        scales=np.max(np.abs(M),axis=1)
        kept=scales>1.e-12
        need(np.min(b[~kept],initial=0.)>=-1.e-9,'no reserve')
        cols=[np.r_[-g,1.]for g,_ in self.bounds]
        cap=np.r_[b[kept]/scales[kept],[t for _,t in self.bounds]]
        matrix=np.vstack([np.column_stack([M[kept]/scales[kept,None],np.zeros(kept.sum())]),cols])
        v=np.r_[np.zeros(len(self.top)),-1.]
        sol,_=tr.cones.optimize(matrix,cap,v,np.r_[self.top,1.],v)
        return sol[:-1],sol[-1]

    def proposal(self):
        for _ in range(50):
            A,b,T=self.active.problem()
            if self.additional:
                A=np.vstack([A]+[q[0]for q in self.additional])
                b=np.r_[b,[q[1]for q in self.additional]]
            q,val=self.best(A,b)
            x=self.P@q
            g,r=self.score(x)
            if not self.active.separate(x)and r>=val-1.e-8:
                break
            self.bounds.append((g,r-g@q))
        else:
            raise ArithmeticError('unsettled proposal')
        key=tr.inner_key(self.m.jobs,self.ids,x)
        return self.layout.encoded(self.ids,key),val

    def advance(self,receipt,margin=.00022,ratio=3):
        j,ids=self.j,self.ids
        k=receipt
        value,g,note=light_cost(j,ids,k,self.point,self.radius,ratio)
        if np.abs(g).max()>1.e-12:
            rhs=value-margin-g@displacement(j,k)[ids]
            scale=np.abs(g).max()
            self.additional.append((-g/scale,rhs/scale))
        else:
            raise ArithmeticError('stationary photometric error')
        return note

    def repair(self,key):
        # Numerical buffer cuts for vertices whose encoding used up a
        # first-order normal margin. They only restrict the proposal.
        broken=self.m.violations(key)
        if not broken:
            return 0
        for f,code in broken:
            target=self.m.rows[f][2][code][0]
            first=next(i for i in range(len(self.m.choices))if self.m.rows[f][2][i][0]==target)
            self.margins[f,first]=max(self.margins.get((f,first),0.)*2,2.0e-7)
        self.refresh()
        return len(broken)

    def iteration(self,margin=.00022,maxsteps=14,ratio=3):
        step=self.prev
        for i in range(maxsteps):
            note=self.advance(step,margin,ratio)
            self.work.append(note)
            for _ in range(6):
                step,estim=self.proposal()
                if estim<.02099:
                    return
                if not self.repair(step):
                    break
            else:
                return
            next_move=displacement(self.j,step)
            if self.limit=='point':
                need(np.all(next_move<=self.old))
            if self.limit in ('point','peak'):
                need(next_move.max()<=self.old.max()and next_move.sum()<=self.old.sum())
            note['estimated']=float(estim)
            note['peak_mm']=float(next_move.max())
            yield step
