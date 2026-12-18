"""Prior-only simulation. Test for reductions induced by tied displacements."""
from pathlib import Path
import sys,itertools,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lattice,lattice_audit,effective
from sensing import BITS,E,R
from paths import need


class Rigidity:
    def __init__(self,b,k):
        self.b=b
        self.N=b.n
        self.n=b.n
        self.verts=b.j.free
        self.ix=np.where(b.index<0,b.n,b.index)
        self.cap={}
        self.ints=[b.j.sign*lattice.integer(b.j.xyz[v,2])for v in self.verts]
        h=b.demand[:,None,:]+BITS[None,:,:]*b.shifts[k][b.t][:,None,:]
        r=np.where(BITS,R,E)[None,:,:]
        self.full=np.max(h-r,axis=2)<=np.min(h+r,axis=2)
        n=b.N
        U=b.B
        q=U-n[:,:,None]*((n[:,None,:]@U)/np.square(n).sum(1)[:,None,None])
        g=np.concatenate([-q.sum(-1,keepdims=True),q],axis=2)
        mat=g.transpose(0,2,1)@g
        mid=h@mat
        rad=r@abs(mat)
        self.min=mid-rad
        self.cross=abs(mid)<=rad
        self.frozen=self.min<=0

    def propagate(self,caps,words,trace=False):
        n=self.n
        q=np.arange(n+1)
        rows=self.ix
        ar=np.arange(len(rows))
        groups=self.full[ar,words]
        uncertain=self.cross[ar,words]
        lock=self.frozen[ar,words]
        count=0
        trace_rows=[]
        for step in range(n+1):
            a,b,c=q[rows].T
            tie=groups|((a==b)&np.where(a==n,lock[:,2],uncertain[:,2]))
            tie|=((a==c)&np.where(a==n,lock[:,1],uncertain[:,1]))
            tie|=((b==c)&np.where(c==n,lock[:,0],uncertain[:,0]))
            iy=np.flatnonzero(tie&((a!=b)|(c!=a)))
            if not len(iy):
                break
            for f in iy:
                x,y,z=q[rows[f]]
                if x==y==z:
                    continue
                count+=1
                i=n if n in (x,y,z)else min(x,y,z)
                q[(q==x)|(q==y)|(q==z)]=i
                if trace:
                    trace_rows.append(int(f))
        indices,counts=np.unique(q,return_counts=True)
        caps=caps.copy()
        caps[q[:-1]==n]=0.
        for i in indices[(indices!=n)&(counts>1)]:
            group=np.flatnonzero(q==i)
            lim=math.ceil(float(caps[group].min())*lattice.GRID/1000)
            key=tuple(group),lim
            if key not in self.cap:
                self.cap[key]=lattice_audit.scan([self.ints[v] for v in group],lim)[0]*1000/lattice.GRID
            caps[group]=self.cap[key]
        a,b,c=q[rows].T
        return caps,(a==b)&(a==c),q,trace_rows


class Test(effective.Demand):
    def __init__(self,bank,k=0,res=1):
        super().__init__(bank,k,res)
        self.activation=Rigidity(bank,k)
        self.label=None

    def bounds(self,q,labels):
        if self.label!=q.tobytes():
            top=np.where(q[self.sel],self.hi,self.lo)
            self.capacity,self.tied,self.groups,self.support=self.activation.propagate(top,labels,True)
            self.label=q.tobytes()
        cost=np.where(self.tied[self.i],0.,self.heights[self.s,labels[self.i]])
        return self.capacity,cost
