"""Numerical proposals for rectangular errors at two different budgets.

Supports, branch costs, and successes are verified separately. The LP has
a costly numerical slack so infeasibility is never inferred from its status.
"""
from fractions import Fraction as F
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import price_design as pd
import price_bound as pb
import observed_price as op
import agreement as ag


class Pick(pd.Mix):
    def __init__(self,jobs,r):
        self.pricer=op.Costs(jobs,r)
        self.penalty=10**6
        super().__init__(jobs)

    def balance(self):
        w=self.pricer
        self.cap={i:tuple(map(float,t))for i,t in w.cap.items()}
        for i,k in self.x.items():
            need(self.lp.changeColBounds(k,0.,self.cap[i][1])==self.ok)
        super().balance()
        self.slack=self.lp.getNumCol()
        need(self.lp.addCol(self.penalty,0.,np.inf,0,[],[])==self.ok)
        pos={f:i for i,f in enumerate(self.faces)}
        for (f,c),h in w.equal.items():
            z,v=self.local[pos[f]][c]
            ids=list(v.values())
            self.add([(ids[0],1.),(z,-float(h))],0.)
            for i in ids[1:]:
                self.add([(i,1.),(ids[0],-1.)],0.,True)

    def table(self):
        j=self.jobs[0]
        p=j.mm[self.t,:2]
        D=np.linalg.inv(p[:,1:,:]-p[:,0:1,:])@np.array([[1.,-1.,0.],[1.,0.,-1.]])
        self.D=np.zeros((len(p),3,3))
        self.D[:,:2,:]=j.sign*D
        def directions(z):
            v=np.ones_like(z)
            v[...,:2]=np.einsum('mij,m...j->m...i',D,z)
            return v/np.linalg.norm(v,axis=-1,keepdims=True)
        un=directions(j.mm[self.t,2])
        self.u=u=un/un[:,2,None]
        # The projected corner box is a zonotope. All generators have the
        # vertical common offset in their nullspace, so skip equal signs.
        signs=[tuple(2*b-1 for b in bits)for bits in pb.BITS if min(bits)!=max(bits)]
        self.keys=[(k,h,s)for k in range(8)for h in (0,1)for s in signs]
        heights=np.stack([self.jobs[h].goal[self.t,2]+j.sign*
                 np.array([float(self.pricer.widths[b])*v for b,v in zip(pb.BITS[k],s)])
                 for k,h,s in self.keys],axis=1)
        self.T=t=directions(heights)
        q=np.sum(t*u[:,None,:],axis=2,keepdims=True)
        need(q.min()>0)
        self.radius=np.linalg.norm(u[:,None,:]-q*t,axis=2)/q[:,:,0]
        slopes=(u[:,None,:]-t*np.sum(u*u,axis=1)[:,None,None]/q)@self.D
        for f in range(len(p)):
            for k,d in enumerate(slopes[f]):
                self.support(f,k,[],d,0.)

    def tangents(self,x):
        for side,j in enumerate(self.jobs):
            coef,r=ag.scoring(j,self.ids,x)
            index=self.add([(k,-v)for k,v in enumerate(coef)]+[(self.slack,-1.)],r-.021)
            self.energy.append((index,side,x.copy()))

    def evaluate(self,steps=24):
        best=-1
        trace=[]
        start=time.perf_counter()
        for i in range(steps):
            try:
                loss=self.solve()
            except ValueError as exc:
                if best<0:
                    raise
                trace.append(dict(error=str(exc)))
                break
            if loss>best:
                best=loss
                prices=self.prices()
                priority={str(i):float(x) for i,x in zip(self.nodes,self.Q)if x>1.e-10}
            result=self.separate(tol=1.e-6)
            trace.append(dict(heuristic=loss,step=i,slack=self.values[self.slack],
                              time_s=time.perf_counter()-start,**result))
            if not self.hi:
                break
        proof=self.pricer.verify(prices)
        return dict(trace=trace,prices=prices,proof=proof,priority=priority)
