"""Reconstruct necessary reading counts with position-dependent uncertainty.

Applies solely to prior trials whose true reference has already been revealed.
Every cost under a global binary mask is rounded down, after recovering the
angular, energy, shared-edge and displacement coefficients as exact rationals.
"""
from pathlib import Path
from fractions import Fraction as F
import math,sys
from collections import defaultdict
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import conditional_cost as cc
import value_price as vp
import next_read as nr
from trajectory import chord_vectors,dot

pb=cc.pb
TAU=vp.TAU


class Arc(vp.Arc):
    """Test one consistent perturbation orientation, using the actual tick at all queried points."""
    def __init__(self,cost,side,signs):
        need(type(side)is int and side in (0,1) and len(signs)==len(cost.ids))
        need(all(type(v)is int and abs(v)==1 for v in signs))
        self.id=side
        self.signs=signs
        self.tris={}
        U=self.U=cost.unit
        word=dict(zip(cost.ids,signs))
        lo=hi=small=large=0
        for f,tri in cost.all.items():
            row=[]
            point=cost.base
            for b in pb.BITS:
                d=[cost.height[i][side][r][word[i]>0]for i,r in zip(tri,b)]
                z={i:(*point[i][:2],point[i][2]+cost.jobs[0].sign*v)for i,v in zip(tri,d)}
                normal=chord_vectors(z,tri)
                size=math.isqrt(dot(normal,normal)*vp.ROOT**2)
                need(normal[2]>0 and size>0)
                row.append((d,size,vp.ms(d)))
            self.tris[f]=(tri,row)
            valid=[r for r,b in zip(row,pb.BITS)if all(not bit or i not in cost.out for i,bit in zip(tri,b))]
            lo+=min(a*e for d,a,e in valid)
            hi+=max((a+1)*e for d,a,e in valid)
            large+=max(a for d,a,e in valid)+1
            small+=min(a for d,a,e in valid)
        self.lo=l=F(math.isqrt(lo*vp.GRID**2//(large*12*U**2)),vp.GRID)
        self.hi=u=F(1+math.isqrt(hi*vp.GRID**2//(small*12*U**2)),vp.GRID)
        need(TAU<l<u)
        self.a=2*TAU/(l+u)
        self.b=TAU**2-self.a*l*u


class Costs(cc.Price):
    def __init__(self,jobs,truth):
        super().__init__(jobs,truth)
        j=jobs[0]
        self.all=dict(zip(j.support.tolist(),j.patch.tolist()))
        self.ids=sorted({i for t in self.all.values()for i in t})
        self.out=set(self.ids)-set(self.selectable)
        self.xyz={i:tuple(F(float(a))*1000 for a in j.xyz[i])for i in self.ids}
        need(all(self.all[f]==t for f,t in self.tris.items()))
        # U is exact for binary graphics units, the ordinates on disk, and all radii.
        scale=math.lcm(*(a.denominator for p in self.xyz.values()for a in p))
        denom=math.lcm(*(F(float(a.target[i,2])).denominator for i in self.ids for a in (*jobs,*truth)))
        U=self.unit=math.lcm(scale,denom,2**20,2000)
        self.base={i:tuple(int(a*U)for a in p)for i,p in self.xyz.items()}
        self.height={}
        for i in self.ids:
            h=[]
            for j,b in zip(jobs,truth):
                prior,actual=(F(float(a.target[i,2]))for a in (j,b))
                tick=F(round(actual*2**20),2**20)
                need(1000*abs(actual-prior)<=self.widths[0])
                need(1000*abs(actual-tick)<=self.widths[1])
                row=[]
                for v,r in zip((prior,tick),self.widths):
                    mid=j.sign*(v*1000-self.xyz[i][2])
                    z=[(mid+s*r)*U for s in (-1,1)]
                    need(all(a.denominator==1 for a in z))
                    row.append(tuple(map(int,z)))
                h.append(row)
            self.height[i]=h

    def proof(self,prices):
        fields=[Arc(self,r['side'],r['signs'])for r in prices['fields']]
        arcs=[]
        for cut in prices['arcs']:
            point={int(i):v for i,v in cut['probe'].items()}
            ix=cut['index']
            need(type(ix)is int and 0<=ix<len(fields)and set(point)<=set(self.free))
            need(cut['weight']>=0)
            den,tables=fields[ix].support(point)
            arcs.append((F(cut['weight'])/den,tables))
        c,amount=pb.motion_price(self.jobs,self.xyz,self.free,prices['energy'])
        cost={i:F(1)for i in self.ids}
        balances=defaultdict(list)
        for f,g,exps,i,gain in prices['balanced']:
            need(f!=g and f in self.tris and g in self.tris and (i is None or i in self.cap))
            required=set(exps)|({i} if i is not None else set())
            for face,z in ((f,F(gain)),(g,-F(gain))):
                need(required<=set(self.tris[face]))
                balances[face].append(([self.tris[face].index(a)for a in exps],i,z))
        tables=[]
        pending=set(self.all)
        for row in prices['faces']:
            f=row['face']
            need(f in pending)
            pending.remove(f)
            t=self.all[f]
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
            slope=[base.copy()for b in pb.BITS]
            for h,side,word,vector,p in row['planes']:
                need(f in self.tris and type(h)is int and 0<=h<8 and p>=0)
                v,offset=self.support(f,pb.BITS[h],side,word,vector)
                charge[h]-=F(p)*offset
                for i in base:
                    slope[h][i]+=v[i]*F(p)
            for h,bits in enumerate(pb.BITS):
                for pos,i,gain in balances[f]:
                    if all(bits[s]for s in pos):
                        if i is None:
                            charge[h]+=gain
                        else:
                            slope[h][i]+=gain
                for w,table in arcs:
                    b,*a=table[f][h]
                    charge[h]-=w*b
                    for i,term in zip(t,a):
                        if i in base:
                            slope[h][i]-=w*term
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
            vals=[math.floor((v-z)*cc.op.UNIT)for v in d]
            if any(vals):
                factors.append((t,vals))
        return dict(variables=self.ids,constant=math.floor(cc.op.UNIT*c),factors=factors)


class Solve(cc.Propose):
    def __init__(self,jobs,truth,level,seed):
        self.level=level
        self.penalty=10**6
        self.pricer=Costs(jobs,truth)
        forbidden=self.pricer.out
        self.pricer.out=forbidden.intersection({i for t in self.pricer.tris.values()for i in t})
        cc.pd.Mix.__init__(self,truth)
        self.pricer.out=forbidden
        self.charge=[]
        self.fields=[]
        self.cache=[]
        start=self.lp.getNumCol()
        missing=[i for i in self.pricer.ids if i not in self.q]
        outside=[f for f in self.pricer.all if f not in self.pricer.tris]
        self.all_local=dict(zip(self.faces,self.local))
        self.extra=[]
        size=len(missing)+8*len(outside)
        obj=np.r_[np.ones(len(missing)),np.zeros(8*len(outside))]
        top=np.r_[np.zeros(len(missing)),np.full(8*len(outside),np.inf)]
        need(self.lp.addCols(size,obj,np.zeros(size),top,0,[],[],[])==self.ok)
        for i in missing:
            self.q[i]=start
            self.nodes.append(i)
            start+=1
        for f in outside:
            loc=[(start+h,{}) for h in range(8)]
            self.all_local[f]=loc
            self.add([(w,1.)for w,v in loc],1.,True)
            t=self.pricer.all[f]
            need(not set(t)&set(self.free))
            eq=[self.add([(self.q[i],-1.)]+[(w,b[k])for b,(w,v)in zip(pb.BITS,loc)],0.,True)
                     for k,i in enumerate(t)]
            self.extra.append((f,eq))
            start+=8
        need(self.lp.getNumCol()==start)
        self.extend(seed,None)
        self.pressure(seed[self.ids])

    def solve(self):
        loss=super().solve()
        self.Q=self.values[[self.q[i]for i in self.nodes]]
        return loss

    def extend(self,x,q):
        full=np.zeros_like(x)
        if q is not None:
            full[self.nodes]=np.clip(np.array(q),0.,1.)
        for h,j in enumerate(self.pricer.prior):
            sig=nr.signs(j,x,nr.EPS-.0075*full)
            word=[int(sig[i])for i in self.pricer.ids]
            if all(a.id!=h or a.signs!=word for a in self.fields):
                self.fields.append(Arc(self.pricer,h,word))
                self.cache.append(None)

    def pressure(self,x,separate=False):
        import value_fit
        return value_fit.Coupled.pressure(self,x,separate)

    def prices(self):
        out=super().prices()
        dual=self.sol.row_dual
        for f,q in self.extra:
            out['faces'].append(dict(face=f,x=[0,0,0],q=[-float(dual[i])for i in q],planes=[]))
        kept=sorted({ix for ix,i,pt in self.charge if dual[i]<-1.e-12})
        out['fields']=[dict(side=self.fields[k].id,signs=self.fields[k].signs)for k in kept]
        out['arcs']=[dict(index=kept.index(ix),probe=p,weight=-float(dual[i]))
            for ix,i,p in self.charge if dual[i]<-1.e-12]
        return out

    def separate(self,tol):
        result=super().separate(tol)
        x=np.zeros(self.jobs[0].n)
        x[self.ids]=self.X
        if len(self.fields)<10:
            self.extend(x,self.Q)
        r=self.pressure(self.X,True)
        return dict(**result,arc_min=r,word_count=len(self.fields))
