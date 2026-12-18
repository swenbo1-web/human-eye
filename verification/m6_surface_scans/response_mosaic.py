"""Offline research relaxation coupling the same prospective heights across adjacent faces.

An optimum or solver status here has no evidentiary force. Every future
certificate is independently checked on the discrete original coordinates.
"""
from collections import defaultdict
from itertools import product,combinations
from fractions import Fraction as F
import math,time
import numpy as np
from paths import need
import lens
from lens import sf,pc
import cones


class Table:
    def __init__(self):
        self.columns=[]
        self.constraints=[]

    def variable(self,cap=1.):
        z=len(self.columns)
        self.columns.append(cap)
        return z

    def row(self,coeff,b=0.,tight=False,name=None):
        z=defaultdict(float)
        for i,c in coeff:
            if i is not None:
                z[i]+=c
        r=len(self.constraints)
        self.constraints.append(({k:x for k,x in z.items() if x},b,tight,name))
        return r

    def apply(self):
        import highspy
        self.s=cones.make_solver()
        self.s.setOptionValue('time_limit',90.)
        self.start=0
        n=len(self.columns)
        status=self.s.addCols(n,np.zeros(n),np.zeros(n),np.array(self.columns),0,[],[],[])
        need(status==highspy.HighsStatus.kOk)
        self.append()

    def append(self):
        items=self.constraints[self.start:]
        import highspy
        if items:
            left=np.array([v if g else -np.inf for _,v,g,_ in items])
            right=np.array([v for _,v,g,_ in items])
            idx=[j for line,_,_,_ in items for j in line]
            val=[v for line,_,_,_ in items for v in line.values()]
            ptr=np.cumsum([0]+[len(d)for d,_,_,_ in items],dtype=np.int32)
            status=self.s.addRows(len(items),left,right,len(idx),ptr,idx,val)
            need(status!=highspy.HighsStatus.kError)
        self.start=len(self.constraints)

    def solve(self,c):
        n=len(c)
        need(n==len(self.columns))
        import highspy
        self.s.changeColsCost(n,np.arange(n,dtype=np.int32),-c)
        r=self.s.run()
        if r!=highspy.HighsStatus.kOk or self.s.getModelStatus()!=highspy.HighsModelStatus.kOptimal:
            raise ArithmeticError(str(self.s.getModelStatus()))
        a=self.s.getSolution()
        return np.array(a.col_value),-np.array(a.row_dual)


def zones(j,grid,pieces):
    """Bins have names by depth. If a tick is specified, one member can be a singleton."""
    return {i:tuple(x for x in np.array_split(v,pieces.get(i,1)) if len(x))for i,v in grid.items()}


def merge(b,prior,group,ident):
    old=prior.get(ident)
    if old is None:
        prior[ident]=group
    elif old!=group:
        b.row([(v,1.)for v in group]+[(v,-1.)for v in old],tight=True,name=('match',ident))


class Cell:
    """Conditional label marginals on one triangle, and mean displacement in that label."""
    def __init__(self,j,parts=2,depth=1,res=2,cuts=True,cap_min=False):
        ticks=lens.grid(j,{})
        self.j,self.index=j,{i:h for h,i in enumerate(j.free.tolist())}
        self.ids=list(self.index)
        self.pending=list(ticks)
        self.banks=zones(j,ticks,parts if isinstance(parts,dict)else dict.fromkeys(ticks,parts))
        self.depth=depth
        self.splits=len(self.ids)
        self.upper={i:min(.6,j.demand[i]+(ticks[i][-1]-sf.R if i in ticks else -sf.E))for i in self.ids}
        self.lp=l=Table()
        for i in self.ids:
            l.variable(self.upper[i])
        self.budget=l.row([(i,1.)for i in range(self.splits)],16.,name=('budget',))
        self.const=l.variable()
        l.row([(self.const,1.)],1,True,name=('mass',))
        tie={}
        cells=[]
        classes={}
        for f in j.actual_faces.tolist():
            tri=j.tri[f].tolist()
            free=[i for i in tri if i in self.index]
            active=[i for i in tri if i in self.banks and len(self.banks[i])>1]
            lower=np.array([j.demand[i]for i in tri])
            loc=[]
            for group in product(*(range(len(self.banks[i]))for i in active)):
                label=dict(zip(active,group))
                if active:
                    member=l.variable()
                    means={}
                    for i in free:
                        a=label.get(i,0)
                        cap=self.upper[i]if i not in ticks else min(self.upper[i],j.demand[i]+self.banks[i][a][-1]-sf.R)
                        means[i]=l.variable(cap)
                        l.row([(means[i],1.),(member,-cap)],name=('cap',i,f,group))
                else:
                    member=self.const
                    means=self.index
                q=tuple(means[i]if i in means else None for i in tri)
                cells.append((f,member,q,label))
                loc.append((member,q,label))
            if active:
                l.row([(m,1.)for m,_,_ in loc],1.,True,name=('part',f))
                for v,i in enumerate(tri):
                    if i in self.index:
                        l.row([(p[v],1.)for _,p,_ in loc]+[(self.index[i],-1.)],0.,True,name=('avg',f,i))
                for k in range(1,min(depth,len(active))+1):
                    for sub in combinations(sorted(active),k):
                        match=defaultdict(list)
                        for m,p,lab in loc:
                            tag=tuple((i,lab[i])for i in sub)
                            match[(tag,-1)].append(m)
                            for v,i in enumerate(tri):
                                if i in self.index:
                                    match[(tag,i)].append(p[v])
                        for idx,seq in match.items():
                            merge(l,tie,seq,idx)
            classes[f]=loc
        self.classes=classes
        self.cells=cells
        self.geom()
        self.batches=[]
        axes=sf.directions(res)
        rhs=lens.bound(self.n,self.B,self.S,self.flags,axes)
        self.add(axes,rhs,'lens')
        if cuts:
            self.tangent(np.zeros(len(l.columns)))
        self.H,self.grad=j.quadratic()

    def geom(self):
        j=self.j
        self.T=T=j.tri[[f for f,*_ in self.cells]]
        self.all_x=np.array([[0 if i is None else i+1 for i in q] for f,m,q,b in self.cells])
        self.mass=np.array([m for f,m,q,b in self.cells])
        r=j.mm[T]
        e,f=(r[:,1:]-r[:,:1]).transpose(1,0,2)
        self.n=N=np.cross(e,f)
        self.B=B=np.zeros((len(T),3,2))
        B[:,0,0]=-f[:,1]*j.sign
        B[:,1,0]=f[:,0]*j.sign
        B[:,0,1]=e[:,1]*j.sign
        B[:,1,1]=-e[:,0]*j.sign
        a=np.full(T.shape,-sf.E)
        b=-a
        for h,(_,_,_,lab)in enumerate(self.cells):
            for x,i in enumerate(T[h]):
                if i in self.banks:
                    q=self.banks[i][lab.get(i,0)]
                    a[h,x]=q[-1]-sf.R
                    b[h,x]=q[0]+sf.R
        flags=(a>b)@np.array([4,2,1])
        self.flags=flags
        offsets=j.demand[T][:,None,:]+np.where(sf.CUBE>0,np.maximum(b,a)[:,None,:],np.minimum(b,a)[:,None,:])
        self.S=N[:,None,:]+(offsets[:,:,1:]-offsets[:,:,:1])@B.transpose(0,2,1)
        self.standard=sf.form(N,B,self.S)

    def add(self,axes,rhs,kind):
        for h,(f,m,q,_)in enumerate(self.cells):
            for u,((a,b),z)in enumerate(zip(axes if axes.ndim==2 else axes[h],rhs[h])):
                v=(-a-b,a,b)
                scale=max(abs(x)for i,x in zip(q,v) if i is not None)
                if not np.isfinite(z) or scale<1.e-20 or all(x<=0 for i,x in zip(q,v) if i is not None):
                    continue
                row=self.lp.row([(i,x/scale)for i,x in zip(q,v)]+[(m,-z/scale)],name=(kind,h,u))
                self.batches.append((row,h,kind,float(a/scale),float(b/scale),u))

    def tangent(self,y):
        a,b,c,u,v,d=self.standard
        q=np.r_[0.,y][self.all_x]
        w=np.maximum(y[self.mass],1.e-10)
        uv=(q[:,1:]-q[:,:1])/w[:,None]
        r,s=uv[:,0,None],uv[:,1,None]
        i,k=a*r+b*s,b*r+c*s
        axes=np.stack([i-u,k-v],axis=2)
        valid=(d>0.)&(a>0.)&(a*c>b**2)&(self.flags[:,None]==0)
        rhs=np.where(valid,np.maximum(0.,.5*(r*i+s*k)),np.inf)
        self.add(axes,rhs,'tangent')

    def approximate(self,n=4):
        g=np.zeros(len(self.lp.columns))
        self.lp.apply()
        self.steps=[]
        x=g.copy()
        for i in range(n):
            v=x[:self.splits]
            r=math.sqrt(max(1.e-17,self.j.initial**2+self.grad@v+.5*v@self.H@v))
            g[:self.splits]=h=-.5*(self.grad+self.H@v)/r
            d=self.j.initial-r-v@h
            x,p=self.lp.solve(g)
            self.steps.append(x@g+d)
            if i+1<n:
                self.tangent(x)
                self.lp.append()
        return x,p

    def distribution(self,x):
        out={}
        for f,loc in self.classes.items():
            for i in loc[0][2]:
                aux=np.zeros(len(self.banks[i]))
                for m,_,bits in loc:
                    aux[bits[i]]+=x[m]
                out[i]=aux
        return out
