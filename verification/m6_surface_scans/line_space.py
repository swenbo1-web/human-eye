"""Continuous traces constrain values, but a transverse slope can remain unknown.

This is an exact model on the projected piecewise affine chart. A line at
Y=0 is measured on every triangle, even if a camera would not see it.
There is no command to measure or edit anything in this file.
"""
from itertools import combinations
from fractions import Fraction as F
from pathlib import Path
import sys
import math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import dot,chord_vectors
from paired_stress import combine
import certified_band as cb
import surface_error as se


def components(j):
    """Constraints on a piecewise affine residual that vanishes on Y=0."""
    y=j.mm[:,1]
    q=y[j.tri]
    on=[int(i)for i,a in enumerate(y)if not a]
    relevant=(q.min(axis=1)<0)&(q.max(axis=1)>0)
    clusters=combine([[v for v in t if y[v]] for t in j.tri[relevant].tolist()])
    groups={}
    for row in clusters:
        denominator=max(abs(F(float(y[i])))for i in row)
        need(denominator>0)
        for i in row:
            groups[i]=(row[0],F(float(y[i]))/denominator)
    for i in on:
        groups[i]=(i,F(0))
    return groups


def det(a,b):
    return a[0]*b[1]-a[1]*b[0]


def parallel(n,table):
    """Exact convex combination of extreme reference normals giving n."""
    dirs=[(t[0]-n[0],t[1]-n[1])for t,z in table]
    u=sorted({p:i for i,p in enumerate(dirs)}.values())
    if (0,0)in dirs:
        return [[dirs.index((0,0)),1]]
    for i in u:
        row=dirs[i]
        coplanar=[k for k in u if det(row,dirs[k])==0 and dot(row,dirs[k])<0]
        if coplanar:
            k=coplanar[0]
            axis=0 if row[0]else 1
            return [[i,abs(dirs[k][axis])],[k,abs(row[axis])]]
        if all(det(row,dirs[k])>=0 for k in u):
            return None
    for a,b,c in combinations(u,3):
        A,B,C=dirs[a],dirs[b],dirs[c]
        weights=[det(B,C),det(C,A),det(A,B)]
        if min(weights)>0 or max(weights)<0:
            result=[[i,abs(v)]for i,v in zip((a,b,c),weights)]
            need(all(sum(v*dirs[i][h]for i,v in result)==0 for h in range(2)))
            return result
    raise ValueError("incomplete hull classification")


class Trace(se.Tube):
    def __init__(self,jobs,width=cb.EPS):
        super().__init__(jobs,width,'independent')
        a=jobs[0]
        lookup=components(a)
        weights={i:lookup.get(i,(i,F(1)))for i in self.base}
        # Only components intersecting this patch are needed in the denominator.
        factor=math.lcm(*(s.denominator for g,s in weights.values()))
        self.unit*=factor
        self.base={i:tuple(v*factor for v in point) for i,point in self.base.items()}
        self.nominal=[{i:x*factor for i,x in item.items()}for item in self.nominal]
        self.pulse*=factor
        self.pulses={i:self.pulse//s.denominator*s.numerator for i,(g,s)in weights.items()}
        self.groups=weights
        self.vertex={}
        for i,(g,s) in weights.items():
            cap=min([F(3,5)]+[F(1000*a.sign)*(F(float(j.target[i,2]))-F(float(a.xyz[i,2])))
                              -abs(s)*width for j in jobs])
            if cap>=0:
                self.vertex[i]=cap
        self.parallel={}
        self.slots={}
        for f,(tri,_,_)in list(self.rows.items()):
            n=chord_vectors(self.base,tri)
            representative=[weights[i][0] for i in tri]
            positions=[representative.index(x) for x in representative]
            table=[]
            distinct=set()
            for code,(side,bits)in enumerate(self.choices):
                z=tuple(self.nominal[side][i]+(2*bits[k]-1)*a.sign*self.pulses[i]
                        for i,k in zip(tri,positions))
                t=chord_vectors({i:(*self.base[i][:2],p)for i,p in zip(tri,z)},tri)
                need(t[2]==n[2]>0)
                if t not in distinct:
                    distinct.add(t)
                    self.slots[f,code]=t
                table.append((t,z))
            self.rows[f]=tri,n,table
            if set(tri)&set(self.initial):
                ids=parallel(n,table)
                if ids:
                    self.parallel[f]=ids
        self.joins=cb.join(self)
