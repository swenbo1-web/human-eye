"""Price a corner query that reduces, but does not remove, range uncertainty.

A dual plane is always retested at the actual pair of admissible heights.
Only a bound on necessary site count is inferred from prices. The search
uses no protected or hidden targets outside its declared pair.
"""
from fractions import Fraction as F
from itertools import permutations
from pathlib import Path
import math,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import price_bound as pb
import relative_bound as rb
import lattice as lt
import normal_bound as nb
from trajectory import dot
UNIT=10**10


class Costs:
    def __init__(self,jobs,r):
        a=jobs[0]
        need(type(r)is F and 0<=r<=pb.EPS)
        self.jobs=jobs
        self.free,_=pb.displacements(jobs)
        self.widths=(pb.EPS,r)
        self.tris={f:a.tri[f].tolist() for f in a.actual_faces.tolist()}
        self.ids=sorted({i for tri in self.tris.values()for i in tri})
        self.xyz={i:tuple(F(float(p))*1000 for p in a.xyz[i])for i in self.ids}
        self.goal=[{i:F(float(j.target[i,2]))*1000 for i in self.ids}for j in jobs]
        self.demand=[{i:(v[i]-self.xyz[i][2])*a.sign for i in self.ids}for v in self.goal]
        self.cap={i:tuple(min(F(3,5),min(src[i]for src in self.demand)-w)
                          for w in self.widths)for i in self.free}
        need(all(c[0]>0 for c in self.cap.values()))
        self.equal={(f,c):h for f,t in self.tris.items()for c,b in enumerate(pb.BITS)
                    if (h:=self.tie(t,b)) is not None}

    def tie(self,tri,bits):
        """One admissible interpolated normal = starting normal.
        Its constraint is necessary by linearity in the unnormalized target.
        """
        lo,hi=F(0),F(1)
        a,b=self.demand
        w={i:self.widths[v]for i,v in zip(tri,bits)}
        for i,j in permutations(tri,2):
            gap=a[i]-a[j]
            delta=b[i]-b[j]-gap
            slack=w[i]+w[j]-gap
            if delta>0:
                hi=min(hi,slack/delta)
            elif delta<0:
                lo=max(lo,slack/delta)
            elif slack<0:
                return None
        if lo>hi:
            return None
        common=max((1-lo)*a[i]+lo*b[i]-w[i] for i in tri)
        need(all(abs((1-lo)*a[i]+lo*b[i]-common)<=w[i]for i in tri))
        if not all(i in self.cap for i in tri):
            return F(0)
        bound=min(self.cap[i][v] for i,v in zip(tri,bits))
        m=self.jobs[0]
        u=tuple(m.sign*lt.integer(m.xyz[i,2])for i in tri)
        return F(1000*rb.necessary(u,math.floor(bound*lt.GRID/1000))[0],lt.GRID)

    def support(self,face,bits,side,signs,w):
        need(side in (0,1) and len(signs)==3 and all(s in (-1,1)for s in signs))
        j=self.jobs[0]
        t=self.tris[face]
        x=self.xyz
        y={i:(*x[i][:2],self.goal[side][i]+s*j.sign*self.widths[b])
                   for i,b,s in zip(t,bits,signs)}
        if w:
            need(len(w)==3)
            return nb.exact_row(j,x,y,face,w)
        p=nb.graph_normal(x,t)
        q=nb.graph_normal(y,t)
        pq=dot(p,q)
        need(pq>0)
        # Derivative of angle non-regression at the zero action.
        g=tuple(a-dot(p,p)*b/pq for a,b in zip(p,q))
        d={}
        for i in t:
            z={l:x[l]for l in t}
            z[i]=(*x[i][:2],x[i][2]+j.sign)
            d[i]=dot(g,nb.graph_normal(z,t))
        need(sum(d.values())==0)
        return d,F(0)

    def table(self,prices):
        c,amount=pb.motion_price(self.jobs,self.xyz,self.free,prices['energy'])
        cost={i:F(1)for i in self.ids}
        pending=set(self.tris)
        tables=[]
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
            for index,side,signs,vector,p in row['planes']:
                need(type(index)is int and 0<=index<8 and p>=0)
                v,offset=self.support(f,pb.BITS[index],side,signs,vector)
                charge[index]-=F(p)*offset
                for i in base:
                    slope[index][i]+=v[i]*F(p)
            for h,bits in enumerate(pb.BITS):
                if (f,h)in self.equal:
                    charge[h]+=min(0,sum(slope[h].values()))*self.equal[f,h]
                else:
                    charge[h]+=sum(min(0,slope[h][i])*self.cap[i][b]
                                   for i,b in zip(t,bits) if i in base)
            tables.append((t,charge))
        need(not pending)
        for i in self.ids:
            v=min(0,amount.get(i,0))
            tables.append(([i],[v*a+cost[i]*b for b,a in enumerate(self.cap.get(i,[0,0]))]))
        factors=[]
        for t,d in tables:
            z=min(d)
            c+=z
            vals=[math.floor((v-z)*UNIT)for v in d]
            if any(vals):
                factors.append((t,vals))
        return dict(variables=self.ids,constant=math.floor(UNIT*c),factors=factors)

    def verify(self,prices):
        t=self.table(prices)
        return dict(integer=t['constant'],minimum=max(0,-(-t['constant']//UNIT)),
                    faces=len(self.tris),patterns=len(self.equal),positions=len(self.ids))
