"""Local convexification of the eight evidence patterns on an actual face.

The LP mixes knowledge only inside the computation of a necessary bound.
Its fractional output is never a real witness of an afforded repair.
"""
from pathlib import Path
from itertools import product
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cones
from paths import need
import agreement as ag
import price_bound as pb
from face_progress import slopes


class Mix:
    def __init__(self,jobs):
        import highspy as hp
        self.api=hp
        self.ok=hp.HighsStatus.kOk
        self.lp=cones.make_solver()
        self.lp.setOptionValue("time_limit",30.)
        self.lp.setOptionValue("solver","simplex")
        self.jobs=jobs
        j=jobs[0]
        free,cap=pb.displacements(jobs)
        self.cap={i:tuple(map(float,v))for i,v in cap.items()}
        self.free=free
        self.ids=np.array(free,dtype=int)
        self.faces=j.actual_faces.tolist()
        self.t=j.tri[self.faces]
        self.nodes=sorted(set(self.t.ravel().tolist()))
        self.x={i:k for k,i in enumerate(self.free)}
        self.q={i:k+len(self.x)for k,i in enumerate(self.nodes)}
        self.local=[]
        # One weight and a copy of each movable corner per pattern.
        pos=len(self.x)+len(self.q)
        for tri in self.t.tolist():
            active=[i for i in tri if i in self.x]
            row=[]
            for h,bits in enumerate(pb.BITS):
                row.append((pos,{i:pos+1+k for k,i in enumerate(active)}))
                pos+=1+len(active)
            self.local.append(row)
        cost=np.zeros(pos)
        top=np.full(pos,np.inf)
        for u in self.q.values():
            cost[u]=top[u]=1.
        for i,k in self.x.items():
            top[k]=self.cap[i][1]
        need(self.lp.addCols(pos,cost,np.zeros(pos),top,0,[],[],[])==self.ok)
        self.sol=None
        self.count=0
        self.clear()
        self.links=[]
        self.energy=[]
        self.constraints=[]
        self.balance()
        self.table()
        self.tangents(np.zeros(len(free)))
        self.flush()

    def clear(self):
        self.edges=[0]
        self.columns=[]
        self.entries=[]
        self.hi=[]
        self.lo=[]

    def add(self,terms,limit,eq=False):
        for i,t in terms:
            if t!=0.:
                self.columns.append(i)
                self.entries.append(t)
        self.edges.append(len(self.columns))
        self.hi.append(limit)
        self.lo.append(limit if eq else -np.inf)
        self.count+=1
        return self.count-1

    def flush(self):
        if not self.hi:
            return
        need(self.lp.addRows(len(self.hi),self.lo,self.hi,len(self.entries),self.edges,
                             self.columns,self.entries)==self.ok)
        need(self.lp.getNumRow()==self.count)
        self.clear()

    def balance(self):
        for tri,local in zip(self.t.tolist(),self.local):
            self.add([(w,1.)for w,v in local],1.,True)
            x,q=[],[]
            for idx,i in enumerate(tri):
                q.append(self.add([(self.q[i],-1.)]+[(w,b[idx])for (w,v),b in zip(local,pb.BITS)],0.,True))
                if i in self.x:
                    x.append(self.add([(self.x[i],-1.)]+[(v[i],1.)for w,v in local],0.,True))
                    for (w,v),b in zip(local,pb.BITS):
                        self.add([(w,-self.cap[i][b[idx]]),(v[i],1.)],0.)
                else:
                    x.append(None)
            self.links.append((x,q))

    def table(self):
        j=self.jobs[0]
        u,J,_,tri=slopes(j,self.ids,ag.zero(j))
        need(np.array_equal(tri,self.t))
        # For each (face,pattern,reference,sign), one row of T.
        local=[]
        for code,b in enumerate(pb.BITS):
            for side in (0,1):
                for e in product(*[(0,)if v else (-1,1)for v in b]):
                    local.append((code,side,e))
        self.keys=local
        p=j.mm[tri]
        matrix=np.linalg.inv(p[:,1:,:2]-p[:,0:1,:2])@np.array([[1.,-1.,0.],[1.,0.,-1.]])
        self.D=np.zeros((len(p),3,3))
        self.D[:,:2,:]=j.sign*matrix
        self.u=u
        targets=np.stack([self.jobs[side].goal[tri,2]+j.sign*float(pb.EPS)*np.array(v)
                          for code,side,v in local],axis=1)
        t=np.ones_like(targets)
        t[:,:,:2]=np.einsum('mij,mkj->mki',matrix,targets)
        t/=np.linalg.norm(t,axis=-1)[:,:,None]
        x=np.einsum('mki,mi->mk',t,u)
        need((x>0.).all())
        self.T=t
        w=u[:,None,:]-x[:,:,None]*t
        self.radius=np.linalg.norm(w,axis=2)/x
        normal=u[:,None,:]-((u*u).sum(axis=1)[:,None]/x)[:,:,None]*t
        rows=normal@self.D
        for h in range(len(u)):
            for slot in range(len(local)):
                self.support(h,slot,[],rows[h,slot],0.)

    def support(self,h,slot,direction,terms,threshold):
        code,side,point=self.keys[slot]
        w,v=self.local[h][code]
        active=[(v[int(i)],a)for i,a in zip(self.t[h],terms) if i in v]
        scale=max(abs(x)for k,x in active)
        if scale<1.e-11:
            return
        index=self.add([(i,x/scale)for i,x in active]+[(w,-threshold/scale)],0.)
        self.constraints.append((index,h,slot,direction,scale))

    def tangents(self,x):
        for side,j in enumerate(self.jobs):
            coef,r=ag.scoring(j,self.ids,x)
            index=self.add([(h,-v)for h,v in enumerate(coef)],r-.021)
            self.energy.append((index,side,x.copy()))

    def solve(self):
        self.flush()
        rc=self.lp.run()
        need(rc==self.ok and self.lp.getModelStatus()==self.api.HighsModelStatus.kOptimal,
             str((rc,self.lp.getModelStatus())))
        self.sol=self.lp.getSolution()
        values=np.array(self.sol.col_value)
        self.values=values
        self.X=values[:len(self.x)]
        self.Q=values[len(self.x):len(self.x)+len(self.q)]
        return float(self.lp.getObjectiveValue())

    def prices(self):
        dual=np.asarray(self.sol.row_dual)
        resource=[]
        for i,h,x in self.energy:
            if dual[i]<-1.e-9:
                resource.append(dict(side=h,probe=ag.compress(x,self.ids),weight=-float(dual[i])))
        faces=[]
        for f,(x,q) in zip(self.faces,self.links):
            faces.append(dict(face=f,x=[-float(dual[i])if i is not None else 0. for i in x],
                              q=[-float(dual[i])for i in q],planes=[]))
        for i,h,slot,direction,scale in self.constraints:
            if dual[i]<-1.e-11:
                code,side,point=self.keys[slot]
                faces[h]["planes"].append([code,side,list(point),direction,-float(dual[i])/float(scale)])
        return dict(energy=resource,faces=faces)

    def separate(self,tol=1.e-7):
        """Generate exact-cone support directions at displaced local points."""
        size=len(self.local)
        pattern=np.zeros((size,8,4))
        for h,(row,tri)in enumerate(zip(self.local,self.t.tolist())):
            for k,(i,entries)in enumerate(row):
                pattern[h,k,:3]=[self.values[entries[j]]if j in entries else 0. for j in tri]
                pattern[h,k,3]=self.values[i]
        local=pattern[:,[k for k,s,d in self.keys],:]
        Y=local[:,:,3,None]*self.u[:,None,:]+np.einsum('mij,mkj->mki',self.D,local[:,:,:3])
        ay=(Y*self.T).sum(axis=-1)
        pend=Y-ay[:,:,None]*self.T
        size=np.linalg.norm(pend,axis=2)
        gap=size-self.radius*ay
        loc,k=np.where(gap>tol)
        if len(loc):
            w=pend[loc,k]/np.maximum(size[loc,k],1.e-20)[:,None]
            plane=w-self.radius[loc,k,None]*self.T[loc,k]
            coef=np.einsum('mi,mij->mj',plane,self.D[loc])
            offset=-np.einsum('mi,mi->m',plane,self.u[loc])
            need(min(offset)>-1.e-10)
            for i in range(len(loc)):
                self.support(int(loc[i]),int(k[i]),w[i].tolist(),coef[i],max(0.,offset[i]))
        score=min(g@self.X+r for j in self.jobs for g,r in [ag.scoring(j,self.ids,self.X)])
        if score<.021-tol*.05:
            self.tangents(self.X)
        return dict(max_gap=float(gap.max()),cuts=len(loc),score=float(score))

    def run(self,max_steps=15,tol=1.e-6):
        notes=[]
        best=-1
        prices=None
        start=time.perf_counter()
        for it in range(max_steps):
            try:
                cost=self.solve()
            except ValueError as exc:
                if prices is None:
                    raise
                notes.append(dict(failure=str(exc)))
                break
            if cost>best:
                prices=self.prices()
                best=cost
                likely={str(i):float(x)for i,x in zip(self.nodes,self.Q) if x>1.e-10}
                predicted={str(i):float(x)for i,x in zip(self.free,self.X)if x>1.e-10}
            record=self.separate(tol)
            notes.append(dict(time_s=time.perf_counter()-start,objective=cost,**record))
            if not self.hi:
                break
        proof=pb.verify(self.jobs,prices)
        return dict(trace=notes,proof=proof,prices=prices,priority=likely,numerical_only=predicted)
