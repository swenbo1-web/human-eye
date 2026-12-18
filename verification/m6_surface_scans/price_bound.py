"""A verified lower bound before choosing either the corrective motion or the checks.

Pattern prices are local to a triangle. The bound survives turning off
contact, budgets, quantization, visibility and all but selected necessary
tests. No feasibility inference is allowed from low cost.
"""
from pathlib import Path
from fractions import Fraction as F
from itertools import product
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import dot
from coherence import TAU
import normal_bound as normal
import agreement_bound as energy
import duality as du
from certified_band import EPS

BITS=tuple(product((0,1),repeat=3))


def displacements(jobs):
    a=jobs[0]
    free=energy.models(jobs)
    cap={}
    for i in free:
        d=min(F(a.sign*1000)*(F(float(b.target[i,2]))-F(float(a.xyz[i,2])))for b in jobs)
        need(d>EPS)
        cap[i]=(min(F(3,5),d-EPS),min(F(3,5),d))
    return free,cap


def plane(jobs,base,f,bits,side,signs,w):
    j=jobs[0]
    tri=j.tri[f].tolist()
    need(side in (0,1)and len(signs)==3 and all(abs(s)<=1 and type(s)is int and not s*b
        for s,b in zip(signs,bits)))
    goal={i:(*base[i][:2],F(1000)*F(float(jobs[side].target[i,2]))+j.sign*EPS*s)
          for i,s in zip(tri,signs)}
    if w:
        need(len(w)==3)
        return normal.exact_row(j,base,goal,f,w)
    n=normal.graph_normal(base,tri)
    t=normal.graph_normal(goal,tri)
    u,v=dot(n,n),dot(n,t)
    need(v>0)
    # Exact tangent at the current normal. RHS is identically zero.
    a=tuple(x-u*y/v for x,y in zip(n,t))
    coef={}
    for i in tri:
        p={l:base[l]for l in tri}
        p[i]=(*base[i][:2],base[i][2]+j.sign)
        coef[i]=dot(a,normal.graph_normal(p,tri))
    need(not sum(coef.values()))
    return coef,F(0)


def motion_price(jobs,base,free,rows):
    constant=F(0)
    charge={i:F(0) for i in free}
    for row in rows:
        side=row['side']
        weight=F(row['weight'])
        need(side in (0,1)and weight>=0)
        probe={int(i):F(t)for i,t in row['probe'].items()}
        val,gradient=energy.tangent(jobs[side],free,probe)
        constant+=(TAU-val)*weight
        for i in free:
            charge[i]-=weight*gradient[i]
    return constant,charge


def triangles(jobs,base,cap,account,prices):
    """For each of the eight local binary assignments, minimize the
    priced expression on the independent box for the movement there.
    """
    j=jobs[0]
    assigned=set()
    total=F(0)
    for row in prices:
        f=row['face']
        need(f in j.actual_faces and f not in assigned)
        assigned.add(f)
        tri=j.tri[f].tolist()
        x,q=map(lambda r:list(map(F,r)),(row['x'],row['q']))
        need(len(x)==len(q)==3)
        for i,u,v in zip(tri,x,q):
            if i in cap:
                account[0][i]-=u
            else:
                need(u==0)
            account[1][i]-=v
        atoms=[dict(linear={i:z for i,z in zip(tri,x)if i in cap},offset=dot(c,q))for c in BITS]
        for code,side,signs,vector,weight in row['planes']:
            need(type(code)is int and 0<=code<8 and weight>=0)
            w=F(weight)
            coeff,rhs=plane(jobs,base,f,BITS[code],side,signs,vector)
            atom=atoms[code]
            atom["offset"]-=rhs*w
            for i in atom["linear"]:
                atom["linear"][i]+=coeff[i]*w
        total+=min(p['offset']+sum(min(0,p['linear'][i])*cap[i][b]
                     for i,b in zip(tri,bits) if i in cap) for bits,p in zip(BITS,atoms))
    return total


def verify(jobs,plan):
    free,cap=displacements(jobs)
    j=jobs[0]
    points=sorted(set(j.tri[j.actual_faces].ravel().tolist()))
    base={i:tuple(F(float(v))*1000 for v in j.xyz[i])for i in points}
    constant,cost=motion_price(jobs,base,free,plan['energy'])
    bits={i:F(1)for i in points}
    extra=triangles(jobs,base,cap,(cost,bits),plan['faces'])
    value=constant+extra+sum(min(0,cost[i])*cap[i][1]for i in free)+sum(min(0,c)for c in bits.values())
    return dict(real_lower=du.down(value),minimum=max(0,math.ceil(value)),
                constrained_faces=len(plan['faces']),tangents=len(plan['energy']),
                supports=sum(len(c['planes'])for c in plan['faces']))
