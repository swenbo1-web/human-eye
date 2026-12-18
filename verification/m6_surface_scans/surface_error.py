"""Axial errors of two *separately named* target surfaces, with common movement.

A bias translates the entire candidate. A box lets every vertex height vary
independently. Positive offsets here use the correction direction. No noise
distribution is assumed and no interval is inferred from a registered file.
"""
from pathlib import Path
import math
import sys
from fractions import Fraction as F
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from coherence import Atlas,energy,TAU,DEN
from mixture import normal_ok,CORNERS
from trajectory import dot,chord_vectors
from lattice import Layout,GRID,shift_ranges,integer
from paired_stress import combine
import duality as du
import agreement_bound as ab
import normal_bound as nb
import lattice_audit
import stroke

RADII=(F(1,125),F(1,500),F(1,2000))
KINDS=('bias','independent')


class Tube(Atlas):
    def __init__(self,jobs,r,kind):
        super().__init__(jobs,F(0))
        need(kind in KINDS and isinstance(r,F) and 0<r<=F(1,100))
        self.kind=kind
        self.special='target_uncertainty'
        self.width=r
        a,b=jobs
        self.bits=CORNERS if kind=='independent' else [(0,0,0),(1,1,1)]
        self.choices=[(i,p)for i in [0,1]for p in self.bits]
        self.vertex={i:cap for i in self.base
            if (cap:=min([F(3,5)]+[F(a.sign*1000)*(F(float(t.target[i,2]))-F(float(a.xyz[i,2])))-r for t in jobs]))>=0}
        need(all(self.vertex.get(i,0)>0 for i in self.initial))
        step=r/1000
        unit=math.lcm(step.denominator,self.unit)
        s=unit//self.unit
        self.unit=unit
        self.base={i:tuple(x*s for x in p)for i,p in self.base.items()}
        self.nominal=[{i:(self.lower[i]+side*self.delta[i])*s for i in self.base}for side in range(2)]
        self.pulse=step.numerator*(unit//step.denominator)
        self.slots={}
        self.parallel={}
        self.rows={}
        for tri,f in zip(a.patch.tolist(),a.support.tolist()):
            n=chord_vectors(self.base,tri)
            table=[]
            seen=set()
            for c,(side,p)in enumerate(self.choices):
                z=tuple(self.nominal[side][i]+a.sign*self.pulse*(2*q-1)for i,q in zip(tri,p))
                t=chord_vectors({i:(*self.base[i][:2],v)for i,v in zip(tri,z)},tri)
                need(t[2]==n[2]>0)
                table.append((t,z))
                if t not in seen:
                    seen.add(t)
                    self.slots[f,c]=t
            if set(tri).intersection(self.initial):
                for side,values in enumerate(self.nominal):
                    h=[values[i]-self.base[i][-1] for i in tri]
                    # A target with the initial slope forces equal displacement on all corners.
                    if max(h)-min(h)<=2*self.pulse*(kind=='independent'):
                        z=min(h)+(max(h)-min(h))//2
                        change=[(z-v)*a.sign for v in h]
                        need(max(map(abs,change))<=self.pulse)
                        self.parallel[f]=[side,change]
                        break
            self.rows[f]=tri,n,table

    def check(self,key):
        j=self.jobs[0]
        current=j.xyz[:,2]
        end=stroke.evaluate(current,key)
        depth={}
        for label,values in [('key',key),('endpoint',end)]:
            for i in np.flatnonzero(values!=current).tolist():
                t=(F(float(values[i]))-F(float(current[i])))*1000*j.sign
                need(i in self.initial and t>0)
                if t>self.vertex[i]:
                    depth.setdefault(str(i),[]).append([label,du.up(t-self.vertex[i])])
        loss=self.violations(key)
        faces=sorted({f for f,k in loss})
        example=None
        if loss:
            f,k=loss[0]
            side,bits=self.choices[k]
            example=dict(face=f,side=side,vertices=self.rows[f][0],
                         offsets=[2*v-1 for v in bits])
        return dict(depth_exceeded=depth,corner_failures=len(loss),faces=faces,first=example,
                    feasible_normals=not loss,monotone=not depth)

    def bounds(self,price,layout=None):
        """Validate an upper bound from outer supports. The nominal goals are admissible."""
        expected=TubeLayout(self)
        need(layout is not None and layout.receipt==expected.receipt)
        ids=expected.eligible
        if not ids:
            return dict(upper_mm=0.,forced=True)
        C,weight=F(0),F(0)
        g={i:F(0)for i in ids}
        for row in price['objective']:
            w=F(row['weight'])
            need(w>0 and row['side'] in (0,1))
            c,grad=ab.tangent(self.jobs[row['side']],ids,{int(i):F(v)for i,v in row['probe'].items()})
            C+=w*c
            weight+=w
            for i,v in grad.items():
                g[i]+=w*v
        need(weight>0)
        base={i:tuple(F(t*1000,self.unit)for t in p)for i,p in self.base.items()}
        for row in price['face']:
            f,c=row['face'],row['code']
            w=F(row['weight'])
            need(f in self.rows and 0<=c<len(self.choices) and w>=0 and len(row['w'])==3)
            tri,_,table=self.rows[f]
            target={i:(*base[i][:2],F(h*1000,self.unit))for i,h in zip(tri,table[c][1])}
            coeff,offset=nb.exact_row(self.jobs[0],base,target,f,row['w'])
            C+=w*offset
            for i,v in coeff.items():
                if i in g:
                    g[i]-=w*v
        support=F(0)
        for group in expected.groups(ids):
            cap=min(self.vertex[i] for i in group)
            if len(group)>1:
                cap=min(cap,F(expected.caps[group[0]]*1000,GRID))
            support+=max(0,sum(g[i]for i in group))*cap
        need(C+support>=0)
        return dict(upper_mm=du.up((C+support)/weight),remainder=du.up(support/weight),
                    planes=len(price['face']),tangents=len(price['objective']))


class TubeLayout(Layout):
    def __init__(self,m):
        self.m=m
        self.start=m.closure()
        self.caps={}
        self.offsets={}
        self.family={}
        self.enclosures={}
        self.checked=0
        a,b=m.jobs
        series=[m.rows[f][0]for f in m.parallel]
        for g in combine(series):
            # Fixed exterior of the action is still fixed. Do not propagate
            # a positive cap through a point outside the original free set.
            cap=math.floor(min(m.vertex.get(i,0) for i in g)*GRID/1000) if set(g)<=set(m.initial) else 0
            offsets=tuple(a.sign*integer(a.xyz[i,2])for i in g)
            relaxed=shift_ranges(offsets,cap)
            exact=shift_ranges(offsets+(0,),cap)
            k=g[0]
            self.offsets[k]=exact
            self.caps[k]=relaxed[-1][1]
            self.checked+=lattice_audit.check(list(offsets),cap,self.caps[k],exact[-1][1])
            self.enclosures[str(k)]=dict(ids=g,domain_cap=cap,representable_cap=self.caps[k],
                        representable_delta_cap=exact[-1][1])
            for i in g:
                self.family[i]=g
        self.eligible=self.allowed(set(self.start['remaining']),False)
        self.receipt=dict(closure=self.start,eligible=sorted(self.eligible),families=self.enclosures)

    def columns(self,ids,construct):
        P,caps=super().columns(ids,construct)
        for r,g in enumerate(self.groups(ids)):
            if len(g)==1:
                caps[r]=float(self.m.vertex[g[0]])
        return P,caps

    def encoded(self,ids,key):
        j=self.m.jobs[0]
        dst=[]
        for i in ids.tolist():
            x=F(float(j.xyz[i,2]))+j.sign*self.m.vertex[i]/1000
            d=float(x)
            if (F(d)-x)*j.sign>0:
                d=math.nextafter(d,-j.sign*math.inf)
            dst.append(d)
        z=key.copy()
        z[ids]=stroke.restrict(j.xyz[ids,2],np.array(dst),key[ids],j.sign)
        return super().encoded(ids,z)


def squared(j,v):
    # Integral, with the triangle area factored out.
    return energy([F(j.sign)*q for q in v])/12


class Budget:
    """Energy certificate on one target, with width in scene millimetres."""
    def __init__(self,m,side):
        need(side in [0,1])
        self.m=m
        self.side=side
        self.d=1
        self.rows=m.rows
        self.choices=m.bits
        self.jobs=(m.jobs[side],)*2

    def terms(self,key,k,tau=TAU):
        need(isinstance(k,F)and k>0 and tau>0)
        m=self.m
        scale,end=m.moved(key)
        u=math.lcm(scale,m.unit)
        a=u//m.unit
        b=u//scale
        area=F(DEN*10**6,2*m.unit**2)
        square=area*F(10**6,12*u**2)
        factors=[square,square*tau/k,area*tau*(tau+k)]
        common=math.lcm(*(v.denominator for v in factors))
        g,h,q=[v.numerator*(common//v.denominator)for v in factors]
        result={}
        n=len(self.choices)
        for f,(tri,_,table)in self.rows.items():
            local=table[self.side*n:(self.side+1)*n]
            normals=[z[0]for z in local]
            # Distance from the origin to a bounding box is valid for every normal.
            nearest=[max(0,min(v),-max(v))for v in zip(*normals)]
            low=math.isqrt(dot(nearest,nearest))
            high=math.isqrt(max(dot(v,v)for v in normals))+1
            need(0<low<high)
            before=[a*m.base[i][2]for i in tri]
            after=[b*end[i][2]for i in tri]
            values=[]
            for t,z in local:
                old=energy([a*v-x for v,x in zip(z,before)])
                new=energy([a*v-x for v,x in zip(z,after)])
                balance=(old-new)*g-h*new-q
                values.append(balance*(low if balance>=0 else high)//common)
            result[f]=values
        return result

    def verify_energy(self,key,certificate):
        if self.m.kind!='bias':
            return Atlas.verify_energy(self,key,certificate)
        # A single height offset must be the same on every face.
        costs=self.terms(key,F(certificate['k']))
        pair=list(map(sum,zip(*costs.values())))
        need(len(pair)==2)
        bound=min(pair)
        return dict(verified=bound>0,margin_numerator=bound,scale=DEN,by_offset=pair,
                    margin_mm4=du.down(F(bound,DEN)))


def local_tolerance(jobs,key,limit=F(1,100)):
    """Largest symmetric box allowing this stored movement on all face normals.

    Key and endpoint non-reversal have a separate interval. Signed cosine
    comparisons are exact at every rational probe. No inverse trigonometry.
    """
    m=Atlas(jobs,F(0))
    a=jobs[0]
    s,end=m.moved(key)
    endz=stroke.evaluate(a.xyz[:,2],key)
    high=min([limit]+[F(1000*a.sign)*(F(float(j.target[i,2]))-F(float(z[i])))
                   for z in [endz,key]for j in jobs for i in np.flatnonzero(z!=a.xyz[:,2]).tolist()])
    need(high>=0)
    data=[]
    dirs=[u for u in CORNERS if min(u)!=max(u)]
    for f,(tri,n,t)in m.rows.items():
        e=chord_vectors(end,tri)
        if all(v*n[2]==w*e[2] for v,w in zip(e,n)):
            continue
        for side,(p,z)in enumerate(t):
            need(normal_ok(n,e,p))
            for bits in dirs:
                goal={i:(*m.base[i][:2],v+(2*w-1)*a.sign)for i,v,w in zip(tri,z,bits)}
                dw=tuple(v-u for v,u in zip(chord_vectors(goal,tri),p))
                data.append((f,side,bits,n,e,p,dw))
    def fail(r):
        x=(r*m.unit)/1000
        u,v=x.numerator,x.denominator
        for f,side,bits,n,e,p,dw in data:
            if not normal_ok(n,e,tuple(v*b+u*c for b,c in zip(p,dw))):
                return dict(face=f,side=side,offsets=[2*w-1 for w in bits],vertices=m.rows[f][0])
        return None
    witness=fail(limit)
    low,top=F(0),limit
    if witness is not None:
        for _ in range(34):
            mid=(low+top)/2
            cause=fail(mid)
            if cause is None:
                low=mid
            else:
                top=mid
                witness=cause
    else:
        low=limit
    return dict(depth_until=str(high),normals_through=str(low),
           first_known_violation=str(top)if witness else None,witness=witness,
           evaluated_faces=len(m.rows))
