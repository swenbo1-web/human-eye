"""Lower bounds conditioned on one complete, already revealed sequence of responses.

The responses are not supplied to the original planner. Every true reference is
in every addressed box. It is therefore a valid RMS upper-bound witness whatever
the unknown binary question vector. Angular witnesses may depend on each bit.
"""
from pathlib import Path
from fractions import Fraction as F
from types import SimpleNamespace
from collections import defaultdict
import math,sys,itertools
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import price_bound as pb
import observed_price as op
import observed_fit as of
import price_design as pd
import finite_price as fp
import next_read as nr
from trajectory import dot


class Price:
    def __init__(self,jobs,revealed,permitted=None,radius=F(1,2000)):
        j=jobs[0]
        self.prior=jobs
        self.jobs=revealed
        self.widths=(pb.EPS,radius)
        self.free,_=pb.displacements(revealed)
        need(self.free==pb.displacements(jobs)[0]and 0<radius<=pb.EPS)
        self.tris={f:j.tri[f].tolist()for f in j.actual_faces.tolist()}
        self.ids=sorted({i for tri in self.tris.values()for i in tri})
        available=set(nr.available(jobs,[]))
        self.selectable=sorted(available if permitted is None else available.intersection(permitted))
        self.out=set(self.ids)-set(self.selectable)
        self.xyz={i:tuple(F(float(p))*1000 for p in j.xyz[i])for i in self.ids}
        self.full={}
        self.diffs={}
        self.cap={}
        for i in self.ids:
            p=tuple(F(float(a.target[i,2]))for a in jobs)
            z=tuple(F(float(t.target[i,2]))for t in revealed)
            w=tuple(F(round(q*2**20),2**20)for q in z)
            for a,b,c in zip(p,z,w,strict=True):
                need(abs(a-b)*1000<=pb.EPS and abs(b-c)*1000<=radius)
                need(abs(a-c)*1000+radius<=pb.EPS)
            self.full[i]=[tuple(a*1000 for a in s)for s in (p,w)]
            self.diffs[i]=[tuple(j.sign*(x-self.xyz[i][2])for x in r)for r in self.full[i]]
            if i in self.free:
                self.cap[i]=tuple(min(F(3,5),min(self.diffs[i][b])-r)
                          for b,r in enumerate(self.widths))
                need(0<self.cap[i][0]<=self.cap[i][1])
        self.equal={}
        for f,t in self.tris.items():
            for k,bits in enumerate(pb.BITS):
                a=SimpleNamespace(jobs=jobs,widths=self.widths,cap=self.cap,demand=[
                  {i:self.diffs[i][b][h]for i,b in zip(t,bits)}for h in (0,1)])
                x=op.Costs.tie(a,t,bits)
                if x is not None:
                    self.equal[f,k]=x

    def support(self,face,bits,side,word,w):
        t=self.tris[face]
        info=SimpleNamespace(jobs=self.jobs,xyz=self.xyz,tris=self.tris,widths=self.widths,
          goal={side:{i:self.full[i][b][side]for i,b in zip(t,bits)}})
        return op.Costs.support(info,face,bits,side,word,w)

    def terms(self,prices):
        """Local minima for exact, global binary labels. Any cancellation prices work."""
        c,amount=pb.motion_price(self.jobs,self.xyz,self.free,prices['energy'])
        cost={i:F(1)for i in self.ids}
        extra=defaultdict(list)
        for f,g,exps,i,gain in prices['balanced']:
            need(f!=g and f in self.tris and g in self.tris)
            need(i is None or i in self.cap)
            required=set(exps)|({i}if i is not None else set())
            for h,v in [(f,F(gain)),(g,-F(gain))]:
                tri=self.tris[h]
                need(required<=set(tri))
                extra[h].append(([tri.index(x)for x in exps],i,v))
        tables=[]
        pending=set(self.tris)
        for row in prices['faces']:
            f=row['face']
            need(f in pending)
            pending.remove(f)
            t=self.tris[f]
            u,q=list(map(F,row['x'])),list(map(F,row['q']))
            need(len(u)==len(q)==3)
            base={}
            for i,x,y in zip(t,u,q):
                if i in self.cap:
                    amount[i]-=x
                    base[i]=x
                else:
                    need(x==0)
                cost[i]-=y
            charge=[dot(q,b)for b in pb.BITS]
            slope=[base.copy() for b in pb.BITS]
            for index,side,word,vector,p in row['planes']:
                need(type(index)is int and 0<=index<8 and p>=0)
                v,offset=self.support(f,pb.BITS[index],side,word,vector)
                charge[index]-=F(p)*offset
                for i in base:
                    slope[index][i]+=v[i]*F(p)
            for h,bits in enumerate(pb.BITS):
                for pos,i,gain in extra[f]:
                    if all(bits[s]for s in pos):
                        if i is None:
                            charge[h]+=gain
                        else:
                            slope[h][i]+=gain
                if (f,h)in self.equal:
                    charge[h]+=min(0,sum(slope[h].values()))*self.equal[f,h]
                else:
                    charge[h]+=sum(min(0,slope[h][i])*self.cap[i][b]for i,b in zip(t,bits)if i in base)
            tables.append((t,charge))
        need(not pending)
        for i in self.ids:
            v=min(0,amount.get(i,0))
            tables.append(([i],[v*a+cost[i]*b for b,a in enumerate(self.cap.get(i,[0,0]))]))
        factors=[]
        for t,d in tables:
            z=min(d)
            c+=z
            vals=[math.floor((v-z)*op.UNIT)for v in d]
            if any(vals):
                factors.append((t,vals))
        return dict(variables=self.ids,constant=math.floor(op.UNIT*c),factors=factors)


class Propose(of.Pick):
    """Continuous local marginals are an aid to finding prices and question lists."""
    def __init__(self,jobs,revealed,level=1,permitted=None):
        self.pricer=Price(jobs,revealed,permitted)
        self.level=level
        self.penalty=10**6
        pd.Mix.__init__(self,revealed)

    def balance(self):
        super().balance()
        for i in sorted(self.pricer.out):
            need(self.lp.changeColBounds(self.q[i],0.,0.)==self.ok)
        pos={f:i for i,f in enumerate(self.faces)}
        self.sharing=[]
        for f,g,(q,x)in fp.links(self.jobs[0],self.cap,self.level):
            items=[]
            for face,sign in [(f,1.),(g,-1.)]:
                tri=self.t[pos[face]].tolist()
                ids=[tri.index(i)for i in q]
                for b,(w,v)in zip(pb.BITS,self.local[pos[face]]):
                    if all(b[k]for k in ids):
                        items.append((w if x is None else v[x],sign))
            index=self.add(items,0.,True)
            self.sharing.append((index,f,g,q,x))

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
        signs=[tuple(2*b-1 for b in bits)for bits in pb.BITS if min(bits)!=max(bits)]
        self.keys=[(k,h,s)for k in range(8)for h in (0,1)for s in signs]
        old=np.stack([v.goal[self.t,2]for v in self.pricer.prior])
        rolled=np.stack([np.rint(v.target[self.t,2]*2**20)*1000/2**20 for v in self.jobs])
        targets=np.stack([np.where(bits,rolled[h],old[h])+j.sign*np.array([
                     float(self.pricer.widths[b])*g for b,g in zip(bits,s)])
                     for k,h,s in self.keys for bits in [pb.BITS[k]]],axis=1)
        self.T=t=directions(targets)
        q=np.sum(t*u[:,None,:],axis=2,keepdims=True)
        need(q.min()>0)
        self.radius=np.linalg.norm(u[:,None,:]-q*t,axis=2)/q[:,:,0]
        slopes=(u[:,None,:]-t*np.sum(u*u,axis=1)[:,None,None]/q)@self.D
        for f in range(len(p)):
            for k,d in enumerate(slopes[f]):
                self.support(f,k,[],d,0.)

    def prices(self):
        out=super().prices()
        d=self.sol.row_dual
        out["balanced"]=[[f,g,list(q),x,-float(d[r])]for r,f,g,q,x in self.sharing if abs(d[r])>1.e-11]
        return out

    def compute(self,steps=16,tol=1.e-6):
        track=[]
        best=-1
        for i in range(steps):
            try:
                loss=self.solve()
            except ValueError as e:
                if best<0:raise
                track.append(dict(error=str(e)))
                break
            if loss>best:
                best=loss
                price=self.prices()
                rank=sorted(self.pricer.selectable,key=lambda i:(-round(float(self.values[self.q[i]]),9),i))
                mass=[[i,float(self.values[self.q[i]])]for i in rank if self.values[self.q[i]]>1.e-9]
            record=self.separate(tol)
            track.append(dict(obj=loss,slack=float(self.values[self.slack]),**record))
            if not self.hi:
                break
        return dict(trace=track,weights=mass,ranked=rank,prices=price)
