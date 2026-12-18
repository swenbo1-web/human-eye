"""Necessary number of exact vertices under one admissible family of adversaries.

The upper objective never replaces area by projected area. An unknown
vertex can take its chosen signed extreme. A measured vertex is exact.
The sign does not need to be optimal. All arithmetic after proposal of
a sign word and prices is integer, including the residual-RMS subdivision.
"""
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import surface_error as se
import certified_band as cb
from trajectory import chord_vectors,dot
from coherence import TAU,energy

DEN=10**16
GRID=10**6
BITS=list(product((0,1),repeat=3))
STATES=list(product((-1,0,1),repeat=3))


class Contents:
    """Directed enclosures for (area * before_ms, area * after_ms, area).

    Reported signs are in the common motion direction. A zero sign is
    admissible and makes no implicit claim about an unknown reference.
    """
    def __init__(self,jobs,key,side,edges):
        self.jobs=jobs
        self.side=side
        self.key=key
        self.edges=edges
        m=se.Tube(jobs,cb.EPS,"independent")
        scale,end=m.moved(key)
        u=math.lcm(scale,m.unit)
        b=u//m.unit
        a=u//scale
        area=F(DEN*10**6,2*m.unit**2)
        sq=area*F(10**6,12*u**2)
        d=math.lcm(area.denominator,sq.denominator)
        k,s=int(area*d),int(sq*d)
        self.tris=[]
        self.table=[]
        self.fixed={t[0]for t in edges if len(t)==1}
        self.cuts=[tuple(t)for t in edges if len(t)>1]
        self.free=sorted(set(m.base)-self.fixed)
        self.all=sorted(m.base)
        need(not self.fixed.intersection(i for t in self.cuts for i in t))
        for tri,n,_ in m.rows.values():
            self.tris.append(tuple(tri))
            ref=[m.nominal[side][i] for i in tri]
            old=[m.base[i][2]*b for i in tri]
            new=[end[i][2]*a for i in tri]
            data={}
            for code in STATES:
                z=[v+h*jobs[0].sign*m.pulse for v,h in zip(ref,code)]
                norm=chord_vectors({i:(*m.base[i][:2],q)for i,q in zip(tri,z)},tri)
                root=math.isqrt(dot(norm,norm))
                need(root>0)
                before=energy([q*b-y for q,y in zip(z,old)])
                after=energy([q*b-y for q,y in zip(z,new)])
                hi=lambda x:((root+1)*x+d-1)//d
                lo=lambda x:root*x//d
                data[code]=(hi(s*before),lo(s*after),lo(k),hi(s*after),hi(k))
            self.table.append(data)
        self.incident={i:[]for i in self.all}
        for f,tri in enumerate(self.tris):
            for i in tri:
                self.incident[i].append(f)

    def family(self,signs):
        """List one consistent adversarial configuration per binary pin assignment."""
        need(len(signs)==len(self.free)and all(type(t)is int and abs(t)<=1 for t in signs))
        raw=dict(zip(self.free,signs))
        result=[]
        for tri,cost in zip(self.tris,self.table):
            result.append([cost[tuple((1-b)*raw.get(i,0)for i,b in zip(tri,bits))]for bits in BITS])
        return result

    def sectors(self,cells):
        # Bound r = sqrt(after / area) outward over every vertex selection.
        extreme=lambda i,fun:sum(fun(v[i] for v in row) for row in cells)
        floor=math.isqrt(extreme(1,min)*GRID**2//extreme(4,max))
        ceil=1+math.isqrt(extreme(3,max)*GRID**2//extreme(2,min))
        need(0<floor<ceil)
        return floor,ceil

    def upper(self,cells,left,right):
        """If r belongs to [l,u], then r >= (r^2 + l*u)/(l+u).

        A strictly useful change would make the sum of these majorants
        positive on at least one interval. Units are DEN * mm^4.
        """
        need(0<left<=right and type(left)is type(right)is int)
        l,u=F(left,GRID),F(right,GRID)
        g,h=1+2*TAU/(l+u),TAU**2+2*TAU*l*u/(l+u)
        d=math.lcm(g.denominator,h.denominator)
        b,c=int(g*d),int(h*d)
        return [[a-(b*r+c*v)//d for a,r,v,_,_ in row]for row in cells]

    def certify(self,values,budget,price,force=(),exclude=()):
        """Eliminate each triangle locally. Remaining linear gains are sorted.

        A cut price multiplies (sum(q on cut)-1) >= 0. The other prices
        multiply equalities between local and global binary variables.
        """
        yes=self.fixed|set(force)
        no=set(exclude)
        need(yes<=set(self.all)and no<=set(self.free) and not yes&no)
        need(len(yes)<=budget)
        weight={i:0 for i in self.all}
        cuts=price["cuts"]
        need(len(cuts)==len(self.cuts))
        total=0
        for t,a in zip(self.cuts,cuts):
            need(type(a)is int and a>=0)
            total-=a
            for i in t:
                weight[i]+=a
        transfers=price['links']
        need(len(transfers)==len(self.tris)==len(values))
        for links,tri,row in zip(transfers,self.tris,values):
            need(len(links)==3 and all(type(v)is int for v in links)and len(row)==8)
            for i,a in zip(tri,links):
                weight[i]-=a
            states=[v+dot(t,links)for t,v in zip(BITS,row)if all(
                (i not in yes or b)and (i not in no or not b)for i,b in zip(tri,t))]
            total+=max(states)
        total+=sum(weight[i]for i in yes)
        gain=sorted((weight[i]for i in self.free if i not in yes|no and weight[i]>0),reverse=True)
        return total+sum(gain[:budget-len(yes)])


def strength(data,signs,pins):
    """Value for a single permitted sign field. Used only for exploration."""
    values=data.family(signs)
    used=set(pins)
    cards=[row[BITS.index(tuple(int(i in used)for i in t))]for row,t in zip(values,data.tris)]
    a,b,c,_,_=map(sum,zip(*cards))
    return math.sqrt(a/c)-math.sqrt(b/c),math.sqrt(b/c)
