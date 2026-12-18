"""Nullspace of complete, ideal line-height observations on a PL chart.

Parameters range independently in [-1,1]. They are shared across all
triangles touched by their components. Exact arithmetic for rank and for
the endpoint tests. Nothing here observes or writes a live mesh.
"""
from pathlib import Path
from fractions import Fraction as F
import sys
import math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import chord_vectors
from line_space import parallel
import certified_band as cb
import surface_error as se

STEP=F(55,26)
PRIMARY=((1,F(0)),)
PLUS=((1,STEP),)
MINUS=((1,-STEP),)
H=PLUS+MINUS
V=((0,STEP),(0,-STEP))
POLICIES=dict(cross=((0,F(0)),),above=PLUS,below=MINUS,
              horizontal=H,vertical=V,extended=H+((1,2*STEP),(1,-2*STEP)),grid=H+V)


def subspace(j,lines):
    """A residual is affine on each triangle. Its zero set containing
    a nontrivial intersection forces proportionality to signed distance.
    A vertex on the line is constrained even for a single-point touch.
    """
    links={}
    hits=set()
    zero=set()
    touches=[]
    for axis,off in lines:
        need(axis in (0,1) and type(off)is F)
        z=j.mm[:,axis]
        # Test a conservative enclosure first. The exact test below handles ties.
        h=float(off)
        w=z[j.tri]
        possible=(w.min(axis=1)<=math.nextafter(h,math.inf))&(w.max(axis=1)>=math.nextafter(h,-math.inf))
        local=set()
        for f in np.flatnonzero(possible).tolist():
            tri=j.tri[f].tolist()
            d={i:F(float(z[i]))-off for i in tri}
            if min(d.values())>0 or max(d.values())<0:
                continue
            local.add(f)
            zero.update(i for i,v in d.items() if not v)
            if min(d.values())<0<max(d.values()):
                other=[i for i,v in d.items() if v]
                for k in other[1:]:
                    i=other[0]
                    links.setdefault(i,[]).append((k,d[k]/d[i]))
                    links.setdefault(k,[]).append((i,d[i]/d[k]))
        touches.append(len(local))
        hits.update(local)
    weights={}
    free=0
    for start in sorted(set(links)|zero):
        if start in weights:
            continue
        scales={start:F(1)}
        pending=[start]
        invalid=False
        while pending:
            i=pending.pop()
            invalid|=i in zero
            for k,factor in links.get(i,[]):
                implied=scales[i]*factor
                if k not in scales:
                    scales[k]=implied
                    pending.append(k)
                elif implied!=scales[k]:
                    invalid=True
        den=max(abs(v)for v in scales.values())
        free+=int(not invalid)
        for i,v in scales.items():
            weights[i]=(start,F(0)if invalid else v/den)
    scope=set(j.patch.ravel().tolist())
    n=len(weights)
    active={i:weights[i]for i in sorted(scope.intersection(weights))}
    num=len({g for g,v in active.values()if v})
    data=dict(touched=touches,union=len(hits),vertices=n,rank=n-free,
              relevant=len(active),restricted_rank=len(active)-num,
              exact=sum(not v for g,v in active.values()),latent=num)
    return weights,data


class Measured(se.Tube):
    """Replace independent errors by signed multiples of a shared coordinate.
    When two corners share a component, the first local bit is canonical.
    The other unused bits can still be assigned the same global value when
    checking marginal prices in the area bound.
    """
    def __init__(self,jobs,lookup,width=cb.EPS):
        super().__init__(jobs,width,'independent')
        a=jobs[0]
        self.groups={i:lookup.get(i,(i,F(1)))for i in self.base}
        ratio=math.lcm(*(s.denominator for g,s in self.groups.values()))
        self.unit*=ratio
        self.base={i:tuple(v*ratio for v in point) for i,point in self.base.items()}
        self.nominal=[{i:x*ratio for i,x in row.items()}for row in self.nominal]
        self.pulse*=ratio
        self.pulses={}
        self.vertex={}
        for i,(g,s)in self.groups.items():
            need(abs(s)<=1)
            self.pulses[i]=self.pulse//s.denominator*s.numerator
            cap=min([F(3,5)]+[F(1000*a.sign)*(F(float(j.target[i,2]))-F(float(a.xyz[i,2])))
                              -abs(s)*width for j in jobs])
            if cap>=0:
                self.vertex[i]=cap
        self.parallel={}
        self.slots={}
        for f,(tri,_,_)in list(self.rows.items()):
            n=chord_vectors(self.base,tri)
            ids=[self.groups[i][0] for i in tri]
            pos=[ids.index(g) for g in ids]
            table=[]
            seen=set()
            for c,(h,bits)in enumerate(self.choices):
                z=tuple(self.nominal[h][i]+(2*bits[k]-1)*a.sign*self.pulses[i]
                        for i,k in zip(tri,pos))
                t=chord_vectors({i:(*self.base[i][:2],p)for i,p in zip(tri,z)},tri)
                need(t[2]==n[2]>0)
                if t not in seen:
                    seen.add(t)
                    self.slots[f,c]=t
                table.append((t,z))
            self.rows[f]=tri,n,table
            if set(tri).intersection(self.initial):
                ids=parallel(n,table)
                if ids:
                    self.parallel[f]=ids
        self.joins=cb.join(self)
