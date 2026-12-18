"""Scenario-dependent address search using the shadow prices of attainable trial gain.

This module produces questions only. All simulated readings and floating
support envelopes are discarded before actual observations are consumed.
"""
from pathlib import Path
import itertools,math,sys,time
from collections import defaultdict
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import arc_tables as arcs
from sensing import DiskBank,BITS,SLOPES,E,R
import cones,screen_fast as sf


class Demand:
    """Warm-started stroke LP with the address choice confined to the RHS.

    At a fixed scenario, uncertainty pinches a different subset of the
    original normal disks. Every LP dual supplies a separable approximation
    to the change attainable by rearranging *integer* addresses.
    """
    def __init__(self,bank,k=0,res=1):
        import highspy as hp
        self.ok=hp.HighsStatus.kOk
        self.bad=hp.HighsStatus.kError
        self.optimal=hp.HighsModelStatus.kOptimal
        self.b=b=bank
        self.j=j=b.j
        self.chart=chart=arcs.Chart(b,b.shifts[k])
        self.lp=s=cones.make_solver()
        self.pos=b.n
        self.rows=0
        self.costs=[]
        self.cone=[]
        self.bank=[]
        self.cached={}
        self.num=0
        self.active=np.full(b.n,-1,dtype=int)
        self.J=b.t
        self.delta=b.shifts[k]
        self.lookup=np.where(b.labels<0,b.m,b.labels)
        self.U=np.maximum(b.index,0)
        self.u=np.arange(b.f)
        self.f=b.f
        self.sel=b.columns[j.free]
        self.cols=np.arange(b.n,dtype=np.int32)
        need(s.setOptionValue('presolve','off')==self.ok)
        need(s.setOptionValue('solver','simplex')==self.ok)
        need(s.setOptionValue('primal_feasibility_tolerance',1.e-8)==self.ok)
        need(s.setOptionValue('dual_feasibility_tolerance',1.e-8)==self.ok)
        self.lo=np.minimum(.6,j.demand[j.free]-E)
        self.hi=np.where(self.sel>=0,np.minimum(.6,j.demand[j.free]+self.delta[j.free]-R),self.lo)
        need(np.all(self.hi>=self.lo))
        need(s.addCols(b.n+1,np.r_[np.zeros(b.n),-1.],np.zeros(b.n+1),np.r_[self.hi,1.],0,[],[],[])==self.ok)
        self.add(np.broadcast_to(self.cols,b.bend.shape),b.bend,b.hi)
        self.add(self.cols[None,:],np.ones((1,b.n)),[16.])
        self.energy(np.zeros(b.n))
        self.first=self.rows
        self.add(self.cols[:,None],np.ones((b.n,1)),self.hi)
        z=np.zeros((b.f,2))
        directions=sf.directions(res)
        axes=np.concatenate([chart.planes(z),np.broadcast_to(directions,(b.f,len(directions),2))],axis=1)
        self.family(axes)
        self.remember()

    def add(self,idx,A,q):
        r,c=np.nonzero(abs(A)>1.e-9)
        ptr=np.r_[0,np.bincount(r,minlength=len(q)).cumsum()].astype('i')
        need(self.lp.addRows(len(q),np.full(len(q),-np.inf),q,len(r),ptr,
                  idx[r,c].astype('i'),A[r,c])!=self.bad)
        self.rows+=len(q)

    def energy(self,x):
        gradient,constant=self.b.energy(x)
        c=np.r_[-gradient,1.]
        self.add(np.arange(self.b.n+1)[None,:],c[None,:],[max(0.,constant)])

    def family(self,axes,test=None,labels=None):
        h=self.chart.supports(axes)
        c=np.concatenate([-axes.sum(axis=2,keepdims=True),axes],axis=2)
        c*=np.expand_dims(self.b.index>=0,axis=1)
        usable=np.max(c,axis=2)>1.e-10
        if test is not None:
            value=(test[:,None,:]*axes).sum(axis=2)
            dist=value-h[self.u,:,labels]
            usable&=dist>5.e-7
        i,k=np.nonzero(usable)
        if len(i):
            a=self.rows
            self.add(self.U[i],c[i,k],h[i,k].max(axis=1))
            self.bank.append((np.arange(a,self.rows,dtype=int),i,h[i,k]))
        return len(i)

    def remember(self):
        self.rows_id=np.concatenate([np.arange(self.first,self.first+self.b.n),*[r for r,u,h in self.bank]]).astype('i')
        self.i=np.concatenate([u for r,u,h in self.bank])
        self.s=np.arange(len(self.i))
        self.heights=np.concatenate([h for r,u,h in self.bank])
        self.bottom=np.full(len(self.rows_id),-np.inf)

    def mask(self,indices):
        q=np.zeros(self.b.m+1,dtype=int)
        q[indices]=1
        levels=q[self.lookup]@np.array([4,2,1])
        return q,levels

    def bounds(self,q,labels):
        caps=np.where(q[self.sel],self.hi,self.lo)
        return caps,self.heights[self.s,labels[self.i]]

    def run(self,ix,refine=0,recover=False):
        need(len(set(ix))==len(ix) and all(0<=i<self.b.m for i in ix))
        q,labels=self.mask(ix)
        k=frozenset(ix)
        if not refine and k in self.cached:
            return self.cached[k]
        lp=self.lp
        for n in range(refine+1):
            upper=np.concatenate(self.bounds(q,labels))
            need(lp.changeRowsBounds(len(self.rows_id),self.rows_id,self.bottom,upper)==self.ok)
            self.num+=1
            state=lp.run()
            if state!=self.ok or lp.getModelStatus()!=self.optimal:
                lp.clearSolver()
                state=lp.run()
            if state!=self.ok or lp.getModelStatus()!=self.optimal:
                raise ArithmeticError(str(lp.getModelStatus()))
            sol=lp.getSolution()
            z=np.asarray(sol.col_value)
            x,v=z[:-1],float(z[-1])
            if v<1.e-7 or n>=refine:
                break
            g,r=self.b.energy(x)
            added=0
            if v>float(g@x+r)+1.e-6:
                self.energy(x)
                added=1
            y=np.r_[x,0.][self.b.index]
            u=y[:,1:]-y[:,:1]
            # Unlike a fixed set of axes this introduces the most restrictive
            # per-mask smooth constraints at the current displacement.
            H=self.chart
            ic=self.u*8+labels
            A,Hb=H.A[ic],H.b[ic]
            vec=(A@u[:,None,:,None])[:,:,:,0]-Hb
            active=vec/np.maximum(1.e-110,np.abs(vec).max(axis=2,keepdims=True))
            added+=self.family(active,u,labels)
            if not added:
                break
            self.remember()
        prices=-np.asarray(sol.row_dual)[self.rows_id]
        t=np.maximum(0,prices[self.b.n:])
        valid=t>1.e-12
        G=np.zeros((self.b.f,8))
        np.add.at(G,self.i[valid],t[valid,None]*self.heights[valid])
        G-=G[self.u,labels][:,None]
        g=np.zeros(self.b.m+1)
        g[self.sel]=np.maximum(0,prices[:self.b.n])*(self.hi-self.lo)
        value=v-float(g@q)
        record=(v,x.copy(),value,g[:-1],G)
        self.cached[k]=record
        return record


def bench(j,proposals,res=1,refine=0,codes=(0,)):
    b=DiskBank(j,codes)
    a=time.perf_counter()
    data=[]
    for k in range(len(codes)):
        m=Demand(b,k,res)
        v=time.perf_counter()
        values=[m.run(b.columns[ids],refine)for ids in proposals]
        t=time.perf_counter()
        data.append(dict(rows=m.rows,solves=m.num,build_s=v-a,solve_s=t-v,vals=[x[0]for x in values]))
        a=t
    return data
