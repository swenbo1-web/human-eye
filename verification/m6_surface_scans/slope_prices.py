"""Transfer quadratic edge prices between incident material triangles.

All vertices with zero movement are the same displacement anchor. The
squared difference of two movements, as well as their difference, must
agree on both sides of an edge. Local mixtures can otherwise conceal a
nonconcave loss on one face at the expense of an inconsistent neighbor.
The algorithm produces a candidate dual, never a verdict.
"""
from collections import defaultdict
import numpy as np
import lamp_precision as lp
from paths import need

ex=lp.ex
PAIRS=((0,1),(0,2),(1,2))


def shared(v):
    edges=defaultdict(list)
    for f,(t,cap)in enumerate(zip(v.tri,v.caps)):
        array=[int(i)if p else -1 for i,p in zip(t,cap)]
        for d,(a,b)in enumerate(PAIRS):
            label=tuple(sorted([array[a],array[b]]))
            if label[0]!=label[1]:
                edges[label].append((f,d))
    basis=[]
    for entries in edges.values():
        for i in range(1,len(entries)):
            a,b=entries[i-1],entries[i]
            # Equal terms on the same triangle do not help separation.
            if a[0]!=b[0]:
                basis.append((a,b))
    transfer=np.zeros((v.n,3,len(basis)))
    for i,(a,b)in enumerate(basis):
        transfer[a][i]+=1.
        transfer[b][i]-=1.
    return transfer,basis


def squared(t):
    return np.stack([t[...,0]**2,t[...,1]**2,(t[...,1]-t[...,0])**2],axis=-1)


class Pricing:
    def __init__(self,v,clip=3.,edge=True):
        import highspy as hp
        self.v=v
        n,k,r=v.n,v.K,v.I
        self.h=ex.rp.cones.make_solver()
        self.h.setOptionValue('primal_feasibility_tolerance',2.e-10)
        self.h.setOptionValue('dual_feasibility_tolerance',2.e-10)
        self.T,self.basis=shared(v)
        self.d=3*n+r
        self.p=3*n+r+k
        size=self.p+len(self.basis)
        self.size=size
        self.cost=np.r_[np.zeros(2*n),np.ones(n),v.upper,np.zeros(size-self.d)]
        pc=clip if edge else 0.
        self.lo=np.r_[np.full(2*n,-2.),np.zeros(n+r+k),np.full(size-self.p,-pc)]
        hi=np.r_[np.full(2*n,2.),np.ones(n+r),np.full(k,25.),np.full(size-self.p,pc)]
        self.ok=hp.HighsStatus.kOk
        self.goal=hp.HighsModelStatus.kOptimal
        need(self.h.addCols(size,self.cost,self.lo,hi,0,[],[],[])==self.ok)
        A=np.zeros((r,size))
        A[:,3*n:self.d]=-np.eye(r)
        for f,(i,a,b) in enumerate(v.mapping):
            if i!=-1:
                A[i,2*f:2*f+2]=-1
            if a!=-1:
                A[a,2*f]=1
            if b!=-1:
                A[b,2*f+1]=1
        self.add(A,-v.g)
        self.ref=None
        self.X=[]
        self.Y=[]
        self.R=[]
        self.S=[]

    def add(self,A,b):
        if not len(A):
            return
        x,y=np.nonzero(A)
        ptr=np.r_[0,np.bincount(x,minlength=len(A)).cumsum()].astype(np.int32)
        out=self.h.addRows(len(A),np.full(len(A),-np.inf),b,len(y),ptr,y,A[x,y])
        need(out==self.ok or 'Warning'in str(out),'cut rejected')

    def solve(self):
        h,v=self.h,self.v
        status=h.run()
        if status!=self.ok or h.getModelStatus()!=self.goal:
            raise ArithmeticError(str(h.getModelStatus()))
        sol=h.getSolution()
        Z=np.array(sol.col_value)
        n=v.n
        self.r=Z[:2*n].reshape(n,2)
        self.c=Z[2*n:3*n]
        self.l=np.maximum(0.,Z[self.d:self.p])
        self.duals=Z[self.p:]
        self.q=self.T@self.duals
        self.y=np.maximum(0.,-np.array(sol.row_dual[:v.I]))
        self.value=v.bias+self.cost@Z
        self.witness=dict(probe=v.probe.tolist(),goal=v.adv,face=self.r.tolist(),
            images=[dict(weight=float(mu),**s)for s,mu in zip(v.S,self.l)if mu>1.e-12],
            curves=[[list(a),list(b),float(q)]for (a,b),q in zip(self.basis,self.duals)if abs(q)>1.e-12])
        if not self.witness['images']:
            self.witness['images']=[dict(weight=0.,point=[0,0,1],samples=[])]

    def store(self,cells):
        t,u=zip(*cells)
        self.X=[np.asarray(a)for a in t]
        self.Y=[np.asarray(a)for a in u]
        self.R=[squared(a)for a in t]
        self.S=[np.zeros(len(a),bool)for a in t]

    def propose(self,active=False):
        v=self.v
        if active:
            def cost(x):
                return (squared(x)*self.q[:,None,:]).sum(axis=2)
            u,val=lp.radial(v,v.S,self.witness,size=288,depth=11,refine=22,extra=cost)
        cuts=[]
        gap=0.
        for f in range(v.n):
            if active:
                score=val[f]
                t=u[f]
            else:
                t=self.X[f]
                score=self.Y[f]@self.l-t@self.r[f]-self.R[f]@self.q[f]
            extra=score-self.c[f]
            high=float(max(extra,default=0.))
            if high<=1.e-10:
                continue
            gap+=high
            if not active:
                k=int(np.argmax(extra))
                if self.S[f][k]:
                    continue
                self.S[f][k]=True
                branch=t[k:k+1]
            else:
                branch=np.unique(t[extra>1.e-10],axis=0)
            exposure=v.effects(f,branch)
            for d,g in zip(branch,exposure):
                row=np.zeros(self.size)
                row[2*f:2*f+2]=-d
                row[2*v.n+f]=-1.
                row[self.d:self.p]=g
                row[self.p:]=-squared(d)@self.T[f]
                cuts.append(row)
        self.add(np.asarray(cuts),np.zeros(len(cuts)))
        return gap,len(cuts)

    def propose_all(self,steps):
        self.store(self.v.sample(204,8))
        first=False
        total=0
        last=None
        for t in range(80):
            self.solve()
            gap,amount=self.propose()
            total+=amount
            if amount==0 or gap<2.e-7:
                break
        record=[]
        for t in range(steps):
            self.solve()
            gap,amount=self.propose(True)
            total+=amount
            record.append(dict(trial=float(self.value),gap=gap,new=amount))
            if amount==0 or gap<1.e-7:
                break
        return self.witness,self.y,dict(total=total,passes=record,guess=self.value+gap)


def iterate(j,s,item,cycles=4,steps=9,edge=True):
    v=ex.rp.Envelope(j,s,ex.ag.zero(j))
    ex.fixed(v)
    states,y=lp.instrument(v,item)
    for k in range(cycles):
        v.lights(states)
        search=Pricing(v,edge=edge)
        w,y,note=search.propose_all(steps)
        value,add=lp.candidates(v,states,y,density=23+k,extra=7)
        note.update(missing=float(value),extra=len(add))
        yield w,y,note
        states.extend(add)
        v.probes(ex.stroke.encode(v.j,y),y)
        if not add and k>1:
            break
