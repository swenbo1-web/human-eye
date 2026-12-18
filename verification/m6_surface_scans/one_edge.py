"""One explicitly stated preference, no change to geometric or precision gates."""
from pathlib import Path
from itertools import combinations,product
import sys
from fractions import Fraction as F
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from lattice import GRID
from coherence import Atlas
from trajectory import chord_vectors

R=F(1,16)


def pick(m,layout):
    j=m.jobs[0]
    priority={}
    for k,row in layout.enclosures.items():
        loss=row["domain_cap"]-row["representable_cap"]
        for i in row["ids"]:
            priority[i]=loss
    candidates=[]
    for f,t in layout.receipt["equality_faces"].items():
        tri=m.rows[int(f)][0]
        loss=priority[tri[0]]
        values={i:F(v)for i,v in zip(tri,t)}
        gap,edge=min((-abs(values[i]-values[k]),(i,k))for i,k in combinations(sorted(tri),2))
        candidates.append((-loss,int(f),edge))
    need(candidates)
    loss,focus,chosen=min(candidates)
    def loc(e):
        a,b=j.mm[list(e)]
        return (a+b)*.5,float(np.linalg.norm(b-a))
    x,length=loc(chosen)
    free=set(m.initial)
    avoid=set(m.rows[focus][0])
    available={pair for tri in j.patch.tolist() for pair in combinations(sorted(tri),2)
               if set(pair)<=free and not set(pair)&avoid}
    candidates=[]
    for pair in available:
        c,s=loc(pair)
        norm=float(np.linalg.norm(c-x))
        if norm<=5.:
            candidates.append((abs(s-length),norm,pair))
    need(candidates)
    cost,distance,control=min(candidates)
    return dict(focus_face=focus,cap_reduction_mm=float(-loss*1000/GRID),
                selected=list(chosen),control=list(control),length_mm=length,
                control_length_mm=loc(control)[1],midpoint_distance_mm=distance)


def extreme(r,spread):
    """For vertices 0,1 use the requested diameter, others keep r."""
    need(0<=spread<=r<1)
    unit=max(r.denominator,spread.denominator)
    need(unit%r.denominator==unit%spread.denominator==0)
    a,b=int(r*unit),int(spread*unit)
    edges={(0,1):b,(1,2):a,(0,2):a}
    out=[]
    # A tight-connected component without an active endpoint bound
    # can be translated in both directions, hence cannot be a vertex.
    for x in product(range(unit+1),repeat=3):
        if max(x)-min(x)>a or abs(x[0]-x[1])>b:
            continue
        bound={i for i,v in enumerate(x)if v in (0,unit)}
        if not bound:
            continue
        for q in range(2):
            for (i,k),d in edges.items():
                if (i in bound or k in bound)and abs(x[i]-x[k])==d:
                    bound.update((i,k))
        if len(bound)==3:
            out.append(tuple(F(v,unit)for v in x))
    return out


class Single(Atlas):
    """Original normals except on the selected triangle pair.

    The energy proof is intentionally made on a *separate, wider*
    Atlas using the entire old 1/16 edge set.
    """
    def __init__(self,jobs,edge,spread):
        super().__init__(jobs,R)
        self.edge=tuple(edge)
        self.spread=spread
        self.special={}
        options=extreme(R,spread)
        for f,(tri,n,old) in self.rows.items():
            if not set(edge)<=set(tri):
                continue
            last,=set(tri)-set(edge)
            order=[*edge,last]
            rays=[]
            table=[]
            for trip in options:
                t=tuple(trip[order.index(i)] for i in tri)
                z=tuple((self.lower[i]+self.delta[i]*c)*self.d for i,c in zip(tri,t))
                raw={i:(*self.base[i][:2],v)for i,v in zip(tri,z)}
                a=chord_vectors(raw,tri)
                need(a[2]==n[2])
                table.append((a,z))
                rays.append(t)
            self.rows[f]=tri,n,table
            self.special[f]=rays
        self.slots={}
        for f,(tri,n,table)in self.rows.items():
            seen=set()
            for i,(t,_) in enumerate(table):
                if t not in seen:
                    self.slots[f,i]=t
                    seen.add(t)
        need(len(self.special)==2)
        if len(options)>len(self.choices):
            self.choices=list(self.choices)+[None]*(len(options)-len(self.choices))

    def terms(self,*a,**k):
        raise ValueError("prove energy using the original wider class")


def preserves_certificate(m,prior,edge,delta):
    """Every normal or equality used in the old endpoint upper bound must survive."""
    p=prior["native_layout"]
    tests=[]
    for step in p["closure"]["layers"]:
        tests.extend((f,k) for f,k in step.values())
    tests.extend((q["face"],q["code"])for q in prior["dual"]["price"]["face"])
    lost=[]
    def inspect(f,c):
        tri=m.rows[f][0]
        if set(edge)<=set(tri):
            dist=abs(c[tri.index(edge[0])]-c[tri.index(edge[1])])
            if dist>delta:
                lost.append(f)
    for f,k in tests:
        inspect(f,[F(x,m.d)for x in m.choices[k]])
    for f,t in p['equality_faces'].items():
        inspect(int(f),[F(v)for v in t])
    return dict(valid=not lost,lost_faces=sorted(set(lost)),checked=len(tests)+len(p["equality_faces"]))
