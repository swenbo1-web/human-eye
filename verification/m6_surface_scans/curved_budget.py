"""Area-aware, separately semiconcave lower bound for a nonuniform accuracy map.

Only independent errors with a subset of exact vertices. A certificate
consists of one positive k and zero-sum integer prices. The coefficients
of the curvature budget are reconstructed, never trusted from the solver.
"""
from fractions import Fraction as F
from pathlib import Path
from itertools import combinations
import math
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from coherence import TAU, DEN, Atlas
from trajectory import dot,ceil,floor,chord_vectors
from surface_error import Budget
from certified_band import Band
import duality as du
import energy_support as es
import proof_io as io


def ms(v):
    return sum((a+b)**2 for a,b in combinations(v,2))/12


def rectangle(a,b):
    four=[x*y for x in a for y in b]
    return min(four),max(four)


def error_budget(m,side,key,k,tau=TAU):
    """Compute a global bound on the pure second derivative per coordinate.

    On one face write h=A*g. Then h_ii <= bound(A_ii*g)
    + 2*bound(A_i*g_i) - A_min*tau/(3*k). Signed first derivative
    bounds can eliminate the correction altogether at monotone vertices.
    """
    need(type(m)is Band and side in (0,1)and k>0)
    job=m.jobs[side]
    current=job.xyz[:,2]
    after=io.endpoint(job,key)
    nodes=sorted(set(m.base)-m.known)
    total={i:[F(0),F(0),F(0)]for i in nodes}
    f=F(1000,m.unit)
    rate=tau/k
    dis={i:F(job.sign*1000)*(F(float(after[i]))-F(float(current[i])))for i in m.base}
    d0={i:F(job.sign*1000)*(F(float(job.target[i,2]))-F(float(current[i])))for i in m.base}
    width={i:0 if i in m.known else m.width for i in m.base}
    for tri,n0,rows in m.rows.values():
        if not any(width[i] for i in tri):
            continue
        ob=rows[8*side:8*(side+1)]
        t=[z[0]for z in ob]
        nearest=[max(0,min(v),-max(v))for v in zip(*t)]
        L=math.isqrt(dot(nearest,nearest))*f*f
        U=(math.isqrt(max(dot(v,v) for v in t))+1)*f*f
        need(L>0)
        d=[d0[i] for i in tri]
        x=[dis[i]for i in tri]
        r=[width[i]for i in tri]
        g0=ms(d)-(1+rate)*ms([u-v for u,v in zip(d,x)])-tau*(tau+k)
        g1=[((1+rate)*(sum(x)+a)-rate*(sum(d)+b))/6 for a,b in zip(x,d)]
        change=dot(list(map(abs,g1)),r)
        G=(g0-change-rate*ms(r),g0+change)
        for order,i in enumerate(tri):
            if not width[i]:
                continue
            base={h:m.base[h] for h in tri}
            p,q,y=base[i]
            base[i]=(p,q,y+job.sign)
            B=tuple(t-s for t,s in zip(chord_vectors(base,tri),n0))
            need(B[2]==0)
            b2=dot(B,B)*f*f
            raw=[dot(a,B)for a in t]
            dl,dh=min(raw)*f**3,max(raw)*f**3
            N1=(dl/(U if dl>0 else L),dh/(L if dh>0 else U))
            gdiff=rate*(sum(r)+width[i])/6
            grad=(g1[order]-gdiff,g1[order]+gdiff)
            # N1 = derivative of norm, not area. Use 1/2 in h_i.
            u=rectangle(N1,G)
            v=rectangle((L,U),grad)
            low=(u[0]+v[0])/2
            high=(u[1]+v[1])/2
            mixed=rectangle(N1,grad)[1]
            M=max(0,G[1])*b2/(2*L)+mixed-L*rate/6
            total[i][0]+=low
            total[i][1]+=high
            total[i][2]+=M
    penalty=F(0)
    flags=[]
    for i,(lo,hi,h)in total.items():
        if lo>=0 or hi<=0:
            flags.append([i,0])
        elif h<=0:
            flags.append([i,1])
        else:
            penalty+=h*width[i]**2/2
            flags.append([i,2])
    return dict(cost=ceil(DEN*penalty),variables=len(nodes),
                monotone=sum(v==0 for i,v in flags),concave=sum(v==1 for i,v in flags),
                curvature=sum(v==2 for i,v in flags))


class Curved(Budget):
    """One discrete problem with a rigorously outward area at each corner."""
    def terms(self,key,k,tau=TAU):
        need(type(self.m)is Band and k>0 and tau>0)
        m=self.m
        scale,end=m.moved(key)
        u=math.lcm(scale,m.unit)
        aa,bb=u//m.unit,u//scale
        common=F(DEN*10**6,2*m.unit**2)
        scale2=F(10**6,12*u*u)
        one,two,three=(common*scale2,common*scale2*tau/k,common*tau*(tau+k))
        exact=math.lcm(one.denominator,two.denominator,three.denominator)
        p,q,r=[int(z*exact)for z in (one,two,three)]
        result={}
        def num(v):
            return sum((a+b)**2 for a,b in combinations(v,2))
        for f,(tri,_,rows)in m.rows.items():
            terms=[]
            for vector,z in rows[8*self.side:8*(self.side+1)]:
                prior=num([v*aa-m.base[i][-1]*aa for i,v in zip(tri,z)])
                after=num([v*aa-end[i][-1]*bb for i,v in zip(tri,z)])
                s=(prior-after)*p-after*q-r
                L=math.isqrt(dot(vector,vector))
                terms.append((L+int(s<0))*s//exact)
            result[f]=terms
        return result

    def verify_energy(self,key,certificate):
        bound=Atlas.verify_energy(self,key,certificate)
        penalty=error_budget(self.m,self.side,key,F(certificate['k']))
        integer=bound['margin_numerator']-penalty['cost']
        need(bound['scale']==DEN)
        return dict(verified=integer>0,margin_numerator=integer,margin_mm4=du.down(F(integer,DEN)),
             scale=DEN,discrete=bound['margin_numerator'],deduct=penalty)


def certify(m,key,side,residual):
    curve=Curved(m,side)
    k=F(round(residual*10**9),10**9)
    costs=curve.terms(key,k)
    price=dict(k=str(k),compensation=es.prices(curve,costs))
    proof=curve.verify_energy(key,price)
    return dict(support=price,proof=proof)
