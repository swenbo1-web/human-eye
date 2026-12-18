"""Prior-only single-reading proposals on a signed height chart.

The score is a forecast. It is never fed to a geometry gate and never
licenses movement. The actual receipt must be used to build a fresh box.
"""
from itertools import product
from pathlib import Path
import sys,math,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import cones
import lattice,lattice_audit

SIGNS=np.array([p for p in product((-1.,1.),repeat=3)if min(p)<max(p)])
GATE=.021
R=.0005
EPS=.008
TICK=1<<20


class Local:
    """Sparse triangle Jacobians and predicted changes to the feasible set."""
    def __init__(self,j,nodes):
        self.j=j
        self.options=sorted(nodes)
        self.free=j.free.tolist()
        self.ids=j.free
        self.active=t=j.tri[j.actual_faces]
        self.tris=t.tolist()
        self.n=len(j.free)
        self.size=len(t)
        need(self.size and self.n)
        self.by_face=idx=j.index[t]
        self.fixed=idx<0
        self.labels=np.where(self.fixed,self.n,idx)
        self.ints=[j.sign*lattice.integer(j.xyz[i,2])for i in self.free]
        a=j.mm[t]
        plane=np.linalg.inv(a[:,1:,:2]-a[:,0:1,:2])@np.array([[1.,-1.,0.],[1.,0.,-1.]])
        self.D=np.zeros((self.size,3,3))
        self.D[:,:2]=plane*j.sign
        N=self.current=np.ones((self.size,3))
        N[:,:2]=np.einsum('tij,tj->ti',plane,a[:,:,2])
        d=N/np.linalg.norm(N,axis=1,keepdims=True)
        A=self.D-d[:,:,None]*np.einsum('ti,tij->tj',d,self.D)[:,None,:]
        self.metric=np.swapaxes(A,1,2)@A
        self.slots=np.arange(self.size)[:,None,None]*len(SIGNS)+np.arange(len(SIGNS))[None,:,None]
        self.pos=np.arange(self.size)[:,None]
        self.area,self.g=j.quadratic()
        self.g=-self.g/(2*j.initial)
        self.bend,self.hi,_=cones.cone(j,np.zeros(self.n),margin=.003)
        self.history={}
        self.prior=j.demand.copy()
        self.radii=np.full(j.n,EPS)
        self.delta=j.sign*1000
        self.dist={i:float(j.mm[i,:2]@j.mm[i,:2])for i in self.options}

    def set_answer(self,i,tick):
        need(i in self.options and self.radii[i]>R and type(tick)is int)
        z=tick/TICK
        need(abs(self.j.target[i,2]-z)*1000+R<=EPS)
        self.prior[i]=self.delta*(z-self.j.xyz[i,2])
        self.radii[i]=R

    def changes(self,i,values):
        z=round(float(np.float32(self.j.target[i,2]+values/1000.))*TICK)
        need(abs(z/TICK-self.j.target[i,2])*1000+R<=EPS)
        return int(z)

    def group(self,target,width,grad,top):
        """Collapse equality constraints before scoring.

        This inexpensive proposer need not find all equalities. All accepted
        keys are checked by the original verifier, separately from this fit.
        """
        n=self.n
        labels=self.labels
        parent=np.arange(n+1)
        forced=(target-width).max(axis=1)<=(target+width).min(axis=1)
        certain=(grad.min(axis=1)<=0.)&(grad.max(axis=1)>=0.)
        for _ in range(n+1):
            a,b,c=parent[labels].T
            hit=forced | ((a==b)&certain[:,2])|((b==c)&certain[:,0])|((a==c)&certain[:,1])
            hit&=(a!=b)|(a!=c)
            cases=np.flatnonzero(hit)
            if not len(cases):
                break
            for f in cases:
                groups=parent[labels[f]]
                if groups[0]==groups[1]==groups[2]:
                    continue
                chosen=n if n in groups else min(groups)
                parent[(parent==groups[0])|(parent==groups[1])|(parent==groups[2])]=chosen
        rows=[]
        for i in sorted(set(parent[:n])):
            members=np.flatnonzero(parent[:n]==i)
            first=members[0]
            if i==n:
                top[members]=0.
            elif len(members)>1:
                cap=float(min(top[members]))
                ident=(tuple(members),cap)
                if ident not in self.history:
                    limit=math.ceil(cap*lattice.GRID/1000)
                    self.history[ident]=lattice_audit.scan([self.ints[h]for h in members],limit)[0]*1000/lattice.GRID
                top[members]=self.history[ident]
                for k in members[1:]:
                    v=np.zeros(n)
                    v[first],v[k]=1.,-1.
                    rows.extend([v,-v])
        return np.array(rows).reshape(-1,n),parent

    def local_rows(self,a,limit):
        """Input shape is face,extreme,vertex."""
        block=np.zeros((self.size*len(SIGNS),self.n+1))
        block[self.slots,self.labels[:,None,:]]=a
        row=block[:,:self.n]
        scale=np.max(abs(row),axis=1)
        ok=scale>1.e-13
        return row[ok]/scale[ok,None],limit.ravel()[ok]/scale[ok]

    def problem(self,i,tick,x=None,steps=1):
        j=self.j
        h,w=self.prior.copy(),self.radii.copy()
        if i is not None:
            need(tick is not None and self.radii[i]==EPS)
            h[i]=self.delta*(tick/TICK-j.xyz[i,2])
            w[i]=R
        target=h[self.active]
        width=w[self.active]
        offsets=target[:,None,:]+width[:,None,:]*SIGNS[None,:,:]
        grad=offsets@self.metric
        cap=np.minimum(.6,(h-w)[self.ids])
        need(np.all(cap>0.))
        tie,lab=self.group(target,width,grad,cap)
        # Positive pivots are the only nonzero derivatives in the score.
        valid_grad=np.max(np.where(self.fixed[:,None,:],0.,abs(grad)),axis=-1)
        A,b=self.local_rows(-grad,np.zeros(grad.shape[:2]))
        saved=len(A)
        self.costate=np.zeros(grad.shape[:2])
        A=np.vstack([A,tie,self.bend,np.ones((1,self.n))])
        b=np.r_[b,np.zeros(len(tie)),self.hi,16.]
        if x is None:
            x=np.zeros(self.n)
        # The objective has known first and second derivatives for the frozen
        # prior area. All local masks and curvature cuts are only ranking aids.
        C=np.empty((0,self.n))
        D=np.empty(0)
        score=0.
        for k in range(steps):
            y=math.sqrt(max(1.e-16,j.initial**2-2*j.initial*self.g@x+.5*(x@self.area@x)))
            gain=(j.initial*self.g-.5*self.area@x)/y
            r=j.initial-y-gain@x
            C=np.vstack([C,-gain])
            D=np.r_[D,r]
            mat=np.zeros((len(A)+len(C),self.n+1))
            mat[:len(A),:-1]=A
            mat[len(A):,:-1]=C
            mat[len(A):,-1]=1.
            try:
                result,prices=cones.optimize(mat,np.r_[b,D],np.r_[np.zeros(self.n),-1.],np.r_[cap,1.],
                                        np.r_[np.zeros(self.n),-1.])
            except (ValueError,ArithmeticError):
                return 0.,x
            positive=valid_grad>1.e-13
            self.costate[positive]=prices[:saved]/valid_grad[positive]
            score=result[-1]
            x=result[:-1]
            if k+1>=steps or score<1.e-9:
                break
            current=self.current
            moved=current+np.einsum('tij,tj->ti',self.D,np.r_[x,0.][self.labels])
            aim=current[:,None,:]+offsets@np.swapaxes(self.D,1,2)
            dot=np.einsum('tki,ti->tk',aim,current)/np.linalg.norm(current,axis=1)[:,None]
            plane=dot[:,:,None]*(moved/np.linalg.norm(moved,axis=1)[:,None])[:,None,:]-aim
            cut,rhs=self.local_rows(plane@self.D,
                                    np.maximum(-np.einsum('tki,ti->tk',plane,current),0.))
            failed=cut@x>rhs+1.e-9
            A=np.vstack([A,cut[failed]])
            b=np.r_[b,rhs[failed]]
        return float(score),x

    def forecast(self,steps=1,offsets=(-.006,.006),ids=None):
        start=time.perf_counter()
        answers={}
        for v in self.options if ids is None else ids:
            if self.radii[v]<EPS:
                continue
            answers[v]=[float(self.problem(v,self.changes(v,d),steps=steps)[0])for d in offsets]
        def order(i):
            a=answers[i]
            return (-sum(w>GATE for w in a),-round(min(a),9),-round(sum(a),9),self.dist[i],i)
        return sorted(answers,key=order),answers,time.perf_counter()-start
