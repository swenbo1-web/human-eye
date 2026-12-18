"""When a precise observation is not exact, its sign remains a free choice.

Use the same sign for the adverse realization before and after tightening
a corner, with magnitudes 4 and 1 in units of .002 mm. This is one actual
admissible field for each possible selection. Independent discrete area
bounds for a constructive action do not assume that sign relation.
"""
from pathlib import Path
from fractions import Fraction as F
from itertools import product
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import energy_questions as eq
from coherence import energy,Atlas,DEN
from trajectory import dot,chord_vectors
import certified_band as cb
import curved_budget as cv
import area_information as ai
import energy_support as es
import proof_io as io
import duality as du


class Residual(eq.Contents):
    def __init__(self,jobs,key,side,edges):
        self.jobs=jobs
        self.side=side
        self.edges=edges
        self.key=key
        self.fixed={e[0]for e in edges if len(e)==1}
        self.cuts=[tuple(e)for e in edges if len(e)>1]
        j=jobs[side]
        m=cb.Band(jobs,[],ai.obs.R)
        self.tris=list(map(tuple,j.patch.tolist()))
        self.all=sorted(m.base)
        self.free=sorted(set(self.all)-self.fixed)
        self.incident={v:[]for v in self.all}
        self.table=[]
        scale,end=m.moved(key)
        u=math.lcm(scale,m.unit)
        b=u//m.unit
        a=u//scale
        area=F(eq.DEN*10**6,2*m.unit**2)
        sq=area*F(10**6,12*u**2)
        d=math.lcm(area.denominator,sq.denominator)
        k,s=int(area*d),int(sq*d)
        for i,t in enumerate(self.tris):
            for h in t:
                self.incident[h].append(i)
            cells={}
            for c in product((-4,-1,1,4),repeat=3):
                X={i:(*m.base[i][:2],m.nominal[side][i]+j.sign*g*m.pulse)for i,g in zip(t,c)}
                n=chord_vectors(X,t)
                L=math.isqrt(dot(n,n))
                old=energy([(X[i][2]-m.base[i][2])*b for i in t])
                new=energy([X[i][2]*b-end[i][2]*a for i in t])
                high=lambda x:((L+1)*x+d-1)//d
                low=lambda x:L*x//d
                cells[c]=(high(s*old),low(s*new),low(k),high(s*new),high(k))
            self.table.append(cells)

    def family(self,signs):
        need(len(signs)==len(self.all) and all(type(i)is int and abs(i)==1 for i in signs))
        q=dict(zip(self.all,signs))
        return [[values[tuple(q[i]*(4-3*b)for b,i in zip(bits,t))] for bits in eq.BITS]
             for t,values in zip(self.tris,self.table)]

    def minimize(self,points,seeds=None,passes=6):
        base=set(points)
        w=dict(zip(self.all,seeds or [1]*len(self.all)))
        z={i:w[i]*(1 if i in base else 4) for i in self.all}
        def row(p):
            return self.table[p][tuple(z[i]for i in self.tris[p])]
        state=[row(p)for p in range(len(self.tris))]
        a,b,c,_,_=map(sum,zip(*state))
        for _ in range(passes):
            changes=0
            for i in self.all:
                z[i]=-z[i]
                block={p:row(p)for p in self.incident[i]}
                x,y,v=[sum(r[t]-state[p][t]for p,r in block.items())for t in range(3)]
                if math.sqrt((a+x)/(c+v))-math.sqrt((b+y)/(c+v))<math.sqrt(a/c)-math.sqrt(b/c):
                    a,b,c=a+x,b+y,c+v
                    changes+=1
                    for p,r in block.items():
                        state[p]=r
                else:
                    z[i]=-z[i]
            if not changes:
                break
        return [1 if z[i]>0 else -1 for i in self.all]


def corners(jobs,ids):
    """A table carrier for a fixed set of narrowed corners. No uniform-radius
    curvature formula is used on this nonuniform table.
    """
    vertices=set(ids)
    t=cb.Band(jobs,[],ai.obs.R)
    for f,(tri,normal,_)in list(t.rows.items()):
        bits=[int(i in vertices)for i in tri]
        values=[]
        for side in (0,1):
            z=ai.corner_limits(t,tri,side,bits)
            for c in eq.BITS:
                h=tuple(z[i][v]for i,v in zip(tri,c))
                y={i:(*t.base[i][:2],r)for i,r in zip(tri,h)}
                values.append((chord_vectors(y,tri),h))
        t.rows[f]=tri,normal,values
    return t


def verify(discrete,full_domain,key,receipt):
    entry=Atlas.verify_energy(discrete,key,receipt)
    # Use all independent errors over the entire *larger* box to bound
    # coordinate curvatures. This may over-deduct but covers any subset.
    margin=cv.error_budget(full_domain,discrete.side,key,F(receipt['k']))
    units=entry['margin_numerator']-margin['cost']
    return dict(verified=units>0,margin_mm4=du.down(F(units,DEN)),scale=DEN,integer=units,
                discrete=entry['margin_numerator'],penalty=margin)


def lower(t,ids,rms):
    s=cv.Curved(corners(t.jobs,ids),t.side)
    k=F(round(rms*10**9),10**9)
    costs=s.terms(t.key,k)
    support=dict(k=str(k),compensation=es.prices(s,costs))
    proof=verify(s,cb.Band(t.jobs,[]),t.key,support)
    return dict(support=support,proof=proof)
