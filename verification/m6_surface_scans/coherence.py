"""Proof arithmetic for adjacent reference blend weights.

A target varies over an edge-constrained vertex box. The starting point and
the candidate are fixed. This module never calls a solver.
"""
from fractions import Fraction as F
from math import isqrt
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import integer_vertices,chord_vectors,dot
from mixture import normal_ok,CORNERS
from stroke import evaluate
import agreement_bound as ab
import duality as du
import normal_bound as nb

DEN=10**15
TAU=F(21,1000)


def triples(r):
    """Integer numerators of the distinct 0/1 extremes expanded by r."""
    a,b=r.as_integer_ratio()
    need(0<=a<=b)
    rows={tuple(a*v+(b-a)*seed for v in bits)
          for seed in (0,1) for bits in CORNERS}
    # Remove the two (possibly coincident) points inside the diagonal.
    return sorted(p for p in rows if min(p)<max(p) or p[0] in (0,b))


def energy(v):
    return sum(v)**2+dot(v,v)


class Atlas:
    def __init__(self,jobs,r):
        self.jobs=jobs
        self.initial=ab.models(jobs)
        a,b=jobs
        need(np.array_equal(a.support,b.support) and np.array_equal(a.moving,b.moving))
        need(isinstance(r,F))
        self.r=r
        self.choices=triples(r)
        self.d=r.denominator
        indices=np.unique(a.patch).tolist()
        p,src,one=integer_vertices(a.xyz,a.target[:,2],indices)
        q,_,two=integer_vertices(a.xyz,b.target[:,2],indices)
        u=max(p,q)
        self.unit=u*self.d
        x={i:tuple(v*(self.unit//p)for v in src[i])for i in indices}
        self.base=x
        self.lower={i:one[i][2]*(u//p) for i in indices}
        self.delta={i:two[i][2]*(u//q)-self.lower[i] for i in indices}
        self.rows={}
        self.slots={}
        for f,tri in zip(a.support.tolist(),a.patch.tolist()):
            n=chord_vectors(x,tri)
            seen=set()
            table=[]
            for code,c in enumerate(self.choices):
                z=tuple(self.lower[i]*self.d+self.delta[i]*w for i,w in zip(tri,c))
                raw={i:(*x[i][:2],v)for i,v in zip(tri,z)}
                t=chord_vectors(raw,tri)
                need(n[2]==t[2]>0)
                table.append((t,z))
                if t not in seen:
                    seen.add(t)
                    self.slots[f,code]=t
            self.rows[f]=(tri,n,table)

    def closure(self):
        """Use only necessary derivative signs. Each layer refers to earlier fixed points."""
        records=[]
        for f,(tri,n,targets) in self.rows.items():
            directions=[]
            for i in tri:
                probe={k:self.base[k] for k in tri}
                x,y,z=probe[i]
                probe[i]=(x,y,z+self.jobs[0].sign)
                directions.append(tuple(q-p for p,q in zip(n,chord_vectors(probe,tri))))
            seen=set()
            for k,(t,_) in enumerate(targets):
                cosine=dot(n,t)
                if cosine<=0:
                    continue
                gradient=tuple(v*dot(n,n)-cosine*u for u,v in zip(n,t))
                alpha=[dot(gradient,d) for d in directions]
                need(sum(alpha)==0)
                positive=tuple(i for i,s in zip(tri,alpha) if s>0)
                if positive not in seen:
                    records.append((f,k,tri,positive))
                    seen.add(positive)
        keep=set(self.initial)
        history=[]
        while True:
            new={}
            for f,k,tri,positive in records:
                if all(i in keep for i in tri) or any(i in keep for i in positive):
                    continue
                for i in tri:
                    if i in keep:
                        new.setdefault(str(i),[f,k])
            if not new:
                break
            keep.difference_update(map(int,new))
            history.append(new)
        return dict(remaining=sorted(keep),layers=history,eligible=len(self.initial),
                    forced=len(self.initial)-len(keep))

    def bounds(self,price,layout=None):
        original=self.jobs[0]
        ids=set(self.closure()['remaining'])
        if layout is not None:
            from lattice import Layout,GRID
            expected=Layout(self)
            need(layout.receipt==expected.receipt)
            layout=expected
            ids=layout.eligible
        if not ids:
            return dict(upper_mm=0.,forced=True)
        energy,total=F(0),F(0)
        g={i:F(0)for i in ids}
        for row in price['objective']:
            j=row['side']
            need(j in (0,1) and row['weight']>0)
            weight=F(row['weight'])
            probe={int(i):F(v)for i,v in row['probe'].items()}
            c,p=ab.tangent(self.jobs[j],ids,probe)
            total+=weight
            energy+=weight*c
            for i in ids:
                g[i]+=p[i]*weight
        need(total>0)
        base={i:tuple(F(v*1000,self.unit)for v in x)for i,x in self.base.items()}
        for row in price['face']:
            f,k=row['face'],row['code']
            need(f in self.rows and 0<=k<len(self.choices))
            tri,_,choices=self.rows[f]
            goal={i:(*base[i][:2],F(v*1000,self.unit))for i,v in zip(tri,choices[k][1])}
            w=row['w']
            need(len(w)==3)
            u,c=nb.exact_row(original,base,goal,f,w)
            amt=F(row['weight'])
            need(amt>=0)
            energy+=amt*c
            for i,a in u.items():
                if i in ids:
                    g[i]-=a*amt
        d1,d2=map(du.exact_targets,self.jobs)
        if layout is None:
            rest=sum(max(0,w)*min(d1[i],d2[i])for i,w in g.items())
        else:
            rest=F(0)
            for group in layout.groups(ids):
                limit=min(F(3,5),min(min(d1[i],d2[i])for i in group))
                if len(group)>1:
                    limit=min(limit,F(1000*layout.caps[group[0]],GRID))
                rest+=max(0,sum(g[i] for i in group))*limit
        need(energy+rest>=0)
        return dict(upper_mm=du.up((energy+rest)/total),remainder=du.up(rest/total),
                    planes=len(price['face']),tangents=len(price['objective']))

    def moved(self,key):
        a,b=self.jobs
        now=evaluate(a.xyz[:,2],key)
        scale,_,end=integer_vertices(a.xyz,now,self.base)
        # Additional exponent bits may arise when passing close to z=0.
        return scale,end

    def violations(self,key):
        scale,end=self.moved(key)
        failed=[]
        for f,(tri,n,targets)in self.rows.items():
            e=chord_vectors(end,tri)
            need(e[2]>0)
            for k,(t,_) in enumerate(targets):
                if not normal_ok(n,e,t):
                    failed.append([f,k])
        return failed

    def terms(self,key,k,tau=TAU):
        """Lower corners of a concave minorant. All area and loss products rounded down."""
        need(k>0 and tau>=0 and isinstance(k,F) and isinstance(tau,F))
        scale,end=self.moved(key)
        unit=max(self.unit,scale)
        need(unit%self.unit==0 and unit%scale==0)
        factor=unit//self.unit
        # Twice area in units of (1/self.unit)^2 m^2. Twelve times mean
        # square in units of (1/unit)^2 m^2. Bring to mm^4 below.
        area=F(10**6*DEN,2*self.unit**2)
        s=F(10**6,12*unit**2)*area
        coeff=[s,s*tau/k,area*tau*(tau+k)]
        denom=np.prod([q.denominator for q in coeff],dtype=object)
        gain,loss,limit=[q.numerator*(denom//q.denominator) for q in coeff]
        table={}
        for f,(tri,_,targets)in self.rows.items():
            vectors=[t for t,z in targets]
            bounds=[]
            for comps in zip(*vectors):
                bounds.append(max(0,min(comps),-max(comps)))
            amin=isqrt(dot(bounds,bounds))
            amax=isqrt(max(dot(t,t) for t in vectors))+1
            need(0<amin<amax)
            prev=[self.base[i][2]*factor for i in tri]
            now=[end[i][2]*(unit//scale)for i in tri]
            costs=[]
            for t,z in targets:
                old=energy([v*factor-e for v,e in zip(z,prev)])
                new=energy([v*factor-e for v,e in zip(z,now)])
                need(0<=new<=old)
                margin=(old-new)*gain-new*loss-limit
                costs.append(margin*(amin if margin>=0 else amax)//denom)
            table[f]=costs
        return table

    def verify_energy(self,key,certificate):
        """Compensation at a shared vertex cancels exactly when summed over its star."""
        costs=self.terms(key,F(certificate['k']))
        shifts={int(f):row for f,row in certificate.get('compensation',{}).items()}
        need(set(shifts)<=set(self.rows))
        total={}
        bound=0
        for f,choices in costs.items():
            slope=shifts.get(f,[0,0,0])
            need(len(slope)==3 and all(type(i)is int for i in slope))
            for i,s in zip(self.rows[f][0],slope):
                total[i]=total.get(i,0)+s
            bound+=min(q*self.d+dot(row,slope)for q,row in zip(choices,self.choices))
        need(all(v==0 for v in total.values()))
        return dict(verified=bool(bound>0),margin_numerator=bound,scale=self.d*DEN,
                    margin_mm4=du.down(F(bound,self.d*DEN)))
