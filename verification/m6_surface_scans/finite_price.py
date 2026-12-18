"""Tighten local pricing using the actual precision of the stored motion.

An error pattern whose admissible target hull contains the current
normal forces exact co-translation. Its permitted slider endpoints have
a discrete common displacement spectrum. A price for a shared monomial
of two incident faces is legal because they use the same aperture and
motion, even if their relaxed local states would have disagreed.
"""
from pathlib import Path
from itertools import combinations,permutations
from fractions import Fraction as F
import math,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import price_bound as pb
import lattice as lt
import relative_bound as rel
import duality as du
from paths import need
from trajectory import dot


def tie(jobs,tri,bits,caps):
    # A single blend coefficient must work on all three corners.
    height=[[(F(float(j.target[i,2]))-F(float(j.xyz[i,2])))*1000*j.sign for i in tri]for j in jobs]
    d,a=height
    radius=[(1-b)*pb.EPS for b in bits]
    lo,hi=F(0),F(1)
    for u,v in permutations(range(3),2):
        # d_u + lambda*(a_u-d_u) - r_u <= d_v + lambda*(a_v-d_v) + r_v
        first=d[u]-d[v]
        last=a[u]-a[v]
        limit=radius[u]+radius[v]
        if min(first,last)>limit:
            return None
        if max(first,last)>limit:
            z=(limit-first)/(last-first)
            if first>last:
                lo=max(lo,z)
            else:
                hi=min(hi,z)
    if hi<lo:
        return None
    values=[(1-lo)*x+lo*y for x,y in zip(d,a)]
    point=max(t-r for t,r in zip(values,radius))
    need(all(abs(t-point)<=r for t,r in zip(values,radius)))
    if any(i not in caps for i in tri):
        return F(0)
    upper=min(caps[i][b] for i,b in zip(tri,bits))
    j=jobs[0]
    origin=tuple(j.sign*lt.integer(j.xyz[i,2])for i in tri)
    end=rel.necessary(origin,math.floor(upper*lt.GRID/1000))[0]
    need(0<=F(end*1000,lt.GRID)<=upper)
    return F(end*1000,lt.GRID)


def masks(jobs):
    j=jobs[0]
    free,cap=pb.displacements(jobs)
    slots={}
    for f in j.actual_faces.tolist():
        tri=j.tri[f].tolist()
        for k,c in enumerate(pb.BITS):
            h=tie(jobs,tri,c,cap)
            if h is not None:
                slots[f,k]=h
    return slots


def exponents(tri,cap,level):
    """Condition the incident displacement mass on shared observation states."""
    if level>=1:
        for i in tri:
            if i in cap:
                yield (i,),i
    if level>=2:
        for i,j in combinations(sorted(tri),2):
            yield (i,j),None
            for u,v in [(i,j),(j,i)]:
                if u in cap:
                    yield (v,),u
                    yield (i,j),u


def links(j,cap,level):
    history={}
    for f in j.actual_faces.tolist():
        for term in exponents(j.tri[f].tolist(),cap,level):
            if term in history:
                yield f,history[term],term
            else:
                history[term]=f


def verify(jobs,plan):
    free,cap=pb.displacements(jobs)
    j=jobs[0]
    points=sorted(set(j.tri[j.actual_faces].ravel().tolist()))
    base={i:tuple(F(float(v))*1000 for v in j.xyz[i])for i in points}
    value,x=pb.motion_price(jobs,base,free,plan["energy"])
    q={i:F(1)for i in points}
    extra={}
    for f,g,exps,i,gain in plan['balanced']:
        need(f!=g and f in j.actual_faces and g in j.actual_faces)
        need(i is None or i in cap)
        needed=set(exps)|({i}if i is not None else set())
        for h,k in [(f,F(gain)),(g,-F(gain))]:
            tri=j.tri[h].tolist()
            need(needed<=set(tri))
            extra.setdefault(h,[]).append(([tri.index(v)for v in exps],i,k))
    assigned=set()
    fixed=masks(jobs)
    for row in plan["faces"]:
        f=row['face']
        need(f not in assigned and f in j.actual_faces)
        assigned.add(f)
        tri=j.tri[f].tolist()
        u,v=list(map(F,row["x"])),list(map(F,row["q"]))
        need(len(u)==len(v)==3)
        for i,t,s in zip(tri,u,v):
            q[i]-=s
            if i in x:
                x[i]-=t
            else:
                need(t==0)
        a=[{i:t for i,t in zip(tri,u)if i in cap}for b in pb.BITS]
        c=[dot(v,b)for b in pb.BITS]
        for code,bits in enumerate(pb.BITS):
            for pos,i,charge in extra.get(f,[]):
                if all(bits[k]for k in pos):
                    if i is None:
                        c[code]+=charge
                    else:
                        a[code][i]+=charge
        for code,side,signs,w,y in row["planes"]:
            need(type(code)is int and 0<=code<8 and y>=0)
            G,t=pb.plane(jobs,base,f,pb.BITS[code],side,signs,w)
            c[code]-=F(y)*t
            for i in a[code]:
                a[code][i]+=F(y)*G[i]
        lows=[]
        for i,bits in enumerate(pb.BITS):
            if (f,i)in fixed:
                lows.append(c[i]+fixed[f,i]*min(0,sum(a[i].values())))
            else:
                lows.append(c[i]+sum(min(0,a[i][m])*cap[m][h]for m,h in zip(tri,bits)if m in cap))
        value+=min(lows)
    need(assigned==set(j.actual_faces.tolist()))
    value+=sum(min(0,q[i])for i in q)+sum(min(0,x[i])*cap[i][1]for i in x)
    return dict(real_lower=du.down(value),minimum=max(0,math.ceil(value)),linked=len(plan['balanced']),
              tied_atoms=len(fixed),zeroed=sum(h==0 for h in fixed.values()),
              faces=len(assigned),tangents=len(plan['energy']),
              supports=sum(len(r['planes'])for r in plan['faces']))
