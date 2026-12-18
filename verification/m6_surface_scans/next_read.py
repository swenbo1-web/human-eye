"""Rank unanswered locations by joint angular and full-area pressure.

Research heuristic. Fractional values have no geometric or permission meaning.
The score is a surrogate at hypothetical replies, never a success certificate.
Recheck every result after the owner supplies the actual quantized ordinates.
"""
from pathlib import Path
from fractions import Fraction as F
import sys,time,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from price_bound import BITS
from observed_fit import Pick
import response_trial as rt

TAU=.021
EPS=.008


def ms(v):
    return (np.square(v.sum(axis=-1))+np.square(v).sum(axis=-1))/12.


def lift(j,d):
    xy=j.mm[j.patch,:2]
    z=j.mm[j.patch,2][:,None,:]+j.sign*d
    v=np.empty(z.shape+(3,))
    v[...,:2]=xy[:,None,:,:]
    v[...,2]=z
    return .5*np.linalg.norm(np.cross(v[:,:,1]-v[:,:,0],v[:,:,2]-v[:,:,0]),axis=-1)


def objects(j,x,d):
    """Affine tangent of an area score for signed axial movement on one chart."""
    k=j.initial
    need(k>TAU)
    t=j.patch
    u=x[t][:,None,:]
    r=d-u
    a=lift(j,d)
    scale=2*(k-TAU)*sum(j.areas)
    h=a/scale
    intercept=h*(ms(u)-TAU/k*ms(d)+TAU*TAU-TAU*k)
    slope=h[...,None]*(r+r.sum(axis=-1,keepdims=True))/6
    return intercept,slope


def derivative(j,x,error):
    """Use the change under one flipped coordinate of the same full realization."""
    t=j.patch
    d=j.demand[t]
    k=j.initial
    v0=(np.ones((4,3))-2*np.vstack([np.zeros((1,3)),np.eye(3)]))
    altered=d[:,None,:]+error[t][:,None,:]*v0
    margin=lift(j,altered)*((1-TAU/k)*ms(altered)-ms(altered-x[t][:,None,:])+TAU*(TAU-k))
    delta=margin[:,1:]-margin[:,0:1]
    return np.bincount(t.ravel(),weights=delta.ravel(),minlength=j.n)


def signs(j,x,radii):
    # Choose one consistent adverse direction at each native corner. Independent
    # positive/negative choices made separately per face need not be realizable.
    mid=derivative(j,x,radii/128.)
    word=np.where(mid<0.,-1.,1.)
    last=set()
    for _ in range(7):
        change=derivative(j,x,word*radii)
        i=int(change.argmin())
        if change[i]>=-1.e-13 or i in last:
            break
        word[i]*=-1
        last.add(i)
    return word


def available(jobs,first):
    a,b=jobs
    t=sorted(set(a.tri[a.actual_faces].ravel().tolist())-set(first))
    return [i for i in t if a.moving[i]and b.moving[i]and min(a.demand[i],b.demand[i])>.03]


def ranks(jobs,first):
    indices=available(jobs,first)
    a,b=jobs
    radius=lambda i:float(np.linalg.norm(a.mm[i,:2]))
    demand=lambda i:float(min(a.demand[i],b.demand[i]))
    return dict(nearest=sorted(indices,key=lambda i:(radius(i),i)),
                largest=sorted(indices,key=lambda i:(-demand(i),i)))


class Next(Pick):
    """Maximize the lesser conditional area score, subject to a query allowance.

    Eight patterns on each affected triangle, with agreement on the motion and
    sampling indicator at a shared vertex. Missing permits are never variables.
    """
    def __init__(self,jobs,fixed,budget,r=rt.R,spatial_only=False):
        super().__init__(jobs,r)
        self.fixed=set(fixed)
        self.budget=budget
        self.spatial=spatial_only
        self.width=float(r)
        self.index={f:i for i,f in enumerate(self.faces)}
        need(self.lp.changeColBounds(self.slack,-2.,2.)==self.ok)
        need(self.lp.changeColCost(self.slack,1.)==self.ok)
        keep=set(available(jobs,fixed))
        for i,c in self.q.items():
            need(self.lp.changeColCost(c,0.)==self.ok)
            if i in self.fixed or i not in keep:
                v=float(i in self.fixed)
                need(self.lp.changeColBounds(c,v,v)==self.ok)
        need(self.fixed<=set(self.nodes)and len(keep)>=budget>0)
        self.add([(self.q[i],1.) for i in sorted(keep)],float(budget))
        size=jobs[0].n
        self.bit=np.asarray(BITS)
        self.height=EPS+(self.width-EPS)*self.bit
        self.seen=set()
        self.target(np.zeros(size),None)

    def add(self,terms,limit,eq=False):
        # HiGHS drops coefficients <=1e-9 by default. This is heuristic
        # ranking only. No proof uses the rounded LP or its status.
        return super().add([(i,v)for i,v in terms if abs(v)>1.e-9],limit,eq)

    def tangents(self,x):
        # Base class tangents use a different normalization and objective.
        return

    def target(self,x,uncertainty):
        for side,j in enumerate(self.jobs):
            word=np.zeros(j.n)if uncertainty is None else signs(j,x,uncertainty)
            tag=(side,x.tobytes(),word.tobytes())
            if tag in self.seen:
                continue
            self.seen.add(tag)
            t=j.patch
            width=np.where(np.isin(t,list(self.fixed))[:,None,:],self.width,self.height)
            d=j.demand[t][:,None,:]+word[t][:,None,:]*width
            linear,terms=objects(j,x,d)
            constant=[]
            expr=[(self.slack,-1.)]
            for f,h in enumerate(j.support.tolist()):
                if h not in self.index:
                    # No free corner. Preserve known widths, and assume no new
                    # reading here even if a node is shared with an active face.
                    constant.append(float(linear[f,0]))
                else:
                    loc=self.local[self.index[h]]
                    for b,(w,cols) in enumerate(loc):
                        expr.append((w,-linear[f,b]))
                        for i,g in zip(t[f],terms[f,b]):
                            if i in cols:
                                expr.append((cols[i],-g))
            self.add(expr,math.fsum(constant))

    def recommend(self,steps=16):
        order=available(self.jobs,self.fixed)
        need(bool(order))
        first=self.jobs[0]
        start=time.perf_counter()
        trace=[]
        for step in range(steps):
            try:
                loss=self.solve()
            except ValueError as exc:
                if not trace:
                    raise
                trace.append(dict(abort=str(exc)))
                break
            mass={v:max(0.,float(self.values[self.q[v]]))for v in order}
            q=[(i,round(v,10))for i,v in mass.items() if v>1.e-9]
            result=self.separate(1.e-6)
            x=np.zeros(first.n)
            x[self.ids]=self.X
            width=np.full(first.n,EPS)
            width[self.nodes]+=(self.width-EPS)*self.Q
            self.target(x,None)
            if not self.spatial:
                self.target(x,width)
            trace.append(dict(proxy=-loss,additional=q,cuts=result['cuts'],gap=result['max_gap']))
            if step>=4 and result['cuts']==0 and abs(previous-loss)<1.e-9:
                break
            previous=loss
        top=sorted(order,key=lambda i:(-round(mass[i],9),i))[:self.budget]
        return dict(top=top,trace=trace,seconds=time.perf_counter()-start)


def pick(jobs,fixed,budget,spatial=False):
    start=time.perf_counter()
    p=Next(jobs,fixed,budget,spatial_only=spatial)
    r=p.recommend()
    return dict(**r,cpu_wall_s=time.perf_counter()-start)
