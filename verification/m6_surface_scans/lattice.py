"""Exact common translations when every changed vertex must end as binary32.

Metres are measured in steps of 2**(-149). The complete translation domain
is a union of lattice segments, not generally a single interval.
"""
from fractions import Fraction as F
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from stroke import evaluate

GRID=1<<149


def integer(z):
    a,b=float(z).as_integer_ratio()
    need(GRID%b==0)
    return a*(GRID//b)


def spacing(a):
    return 1<<max(0,abs(a).bit_length()-24)


def shift_ranges(offsets,limit):
    """All integer d in [0,limit] with representable offsets[i]+d.

    Powers of two split a signed binade. Shared ends are exact multiples
    of either adjoining grid spacing. Return inclusive intervals with step.
    """
    need(offsets and type(limit)is int and limit>=0 and max(abs(z)for z in offsets)+limit<10*GRID)
    boundaries={0,limit}
    for z in offsets:
        if 0<-z<limit:
            boundaries.add(-z)
        for k in range(24,(abs(z)+limit).bit_length()+1):
            q=1<<k
            if 0<q-z<limit:
                boundaries.add(q-z)
            if 0<-q-z<limit:
                boundaries.add(-q-z)
    split=sorted(boundaries)
    ranges=[]
    for left,right in zip(split,split[1:]):
        # Evaluate the open interval at its exact half-integer midpoint.
        steps=[1<<max(0,abs(z*2+left+right).bit_length()-25)for z in offsets]
        stride=max(steps)
        res=-offsets[steps.index(stride)]%stride
        if any((z+res)%s for z,s in zip(offsets,steps)):
            continue
        a=left+(res-left)%stride
        b=right-(right-res)%stride
        if a>b:
            continue
        if ranges and ranges[-1][1]==a and ranges[-1][2]==stride:
            ranges[-1]=(ranges[-1][0],b,stride)
        else:
            ranges.append((a,b,stride))
    if not limit and all(v%spacing(v)==0 for v in offsets):
        return [(0,0,1)]
    return ranges


def floor_at(ranges,x):
    for a,b,stride in reversed(ranges):
        if x>=a:
            k=min(x,b)
            return k-(k-a)%stride
    raise ValueError("no representable shift")


def matched(atlas,tri):
    """A shared historical offset makes the current orientation exact.

    For intervals of nonzero length, lambda_i(c) is affine in a common
    shift c. Intersect their domains with each pairwise diameter constraint.
    At a singleton interval, use any one of the other coefficients.
    """
    lo=max(min(atlas.lower[i],atlas.lower[i]+atlas.delta[i])*atlas.d-atlas.base[i][2] for i in tri)
    hi=min(max(atlas.lower[i],atlas.lower[i]+atlas.delta[i])*atlas.d-atlas.base[i][2] for i in tri)
    if lo>hi:
        return None
    lo,hi=F(lo),F(hi)
    mapping={}
    for i in tri:
        if atlas.delta[i]:
            g=F(1,atlas.d*atlas.delta[i])
            mapping[i]=g,g*(atlas.base[i][2]-atlas.d*atlas.lower[i])
    for a,b in mapping.values():
        for c,d in mapping.values():
            slope=a-c
            bound=atlas.r+d-b
            if slope>0:
                hi=min(hi,bound/slope)
            elif slope<0:
                lo=max(lo,bound/slope)
            elif bound<0:
                return None
    if lo>hi:
        return None
    weights={i:a*lo+b for i,(a,b) in mapping.items()}
    ref=min(weights.values(),default=F(0))
    coeff=[weights.get(i,ref)for i in tri]
    need(0<=min(coeff)<=max(coeff)<=1 and max(coeff)-min(coeff)<=atlas.r)
    need(all((atlas.lower[i]+u*atlas.delta[i])*atlas.d-atlas.base[i][2]==lo for i,u in zip(tri,coeff)))
    return coeff


def equalities(atlas):
    parent={i:i for i in atlas.base}

    def root(i):
        while parent[i]!=i:
            i=parent[i]
        return i

    faces={}
    for f,(tri,n,targets)in atlas.rows.items():
        group=sorted(set(root(i)for i in tri))
        if len(group)==1:
            continue
        if not set(tri).intersection(atlas.initial):
            continue
        t=matched(atlas,tri)
        if t is not None:
            faces[str(f)]=[str(v)for v in t]
            for i in group[1:]:
                parent[i]=group[0]
    families={}
    for i in atlas.base:
        families.setdefault(root(i),[]).append(i)
    return faces,sorted(sorted(v)for v in families.values()if len(v)>1)


class Layout:
    def __init__(self,m):
        self.m=m
        faces,groups=equalities(m)
        self.start=m.closure()
        self.family={}
        self.caps={}
        self.offsets={}
        self.enclosures={}
        a,b=m.jobs
        for group in groups:
            cap=min([3*GRID//5000]+[a.sign*(integer(j.target[i,2])-integer(a.xyz[i,2]))
                        for j in m.jobs for i in group])
            need(cap>=0)
            numbers=tuple(a.sign*integer(a.xyz[i,2]) for i in group)
            relaxed=shift_ranges(numbers,cap)
            ranges=shift_ranges(numbers+(0,),cap)
            need(relaxed and ranges and relaxed[0][0]==ranges[0][0]==0 and ranges[-1][1]<=relaxed[-1][1])
            for i in group:
                self.family[i]=group
            k=group[0]
            self.caps[k]=relaxed[-1][1]
            self.offsets[k]=ranges
            self.enclosures[str(k)]=dict(ids=group,domain_cap=cap,representable_cap=self.caps[k],
                representable_delta_cap=ranges[-1][1],intervals=len(ranges))
        self.eligible=self.allowed(set(self.start['remaining']),False)
        self.receipt=dict(closure=self.start,vertices=sorted(self.eligible),equality_faces=faces,
                          families=self.enclosures)

    def groups(self,ids):
        return [self.family.get(i,[i]) for i in sorted(ids) if i==self.family.get(i,[i])[0]]

    def allowed(self,ids,construct=True):
        result=set(map(int,ids))
        for row in self.enclosures.values():
            group=row['ids']
            if not set(group)<=result or not row["representable_delta_cap" if construct else "representable_cap"]:
                result.difference_update(group)
        return result

    def columns(self,ids,construct):
        groups=self.groups(ids)
        m=self.m
        mapping={i:j for j,t in enumerate(groups)for i in t}
        P=np.zeros((len(ids),len(groups)))
        for k,i in enumerate(ids.tolist()):
            P[k,mapping[i]]=1.
        limits=[]
        for g in groups:
            if len(g)==1:
                limits.append(min(.6,*(j.demand[g[0]]for j in m.jobs)))
            else:
                high=self.offsets[g[0]][-1][1] if construct else self.caps[g[0]]
                limits.append(1000*high/GRID)
        return P,np.asarray(limits)

    def encoded(self,ids,key):
        j=self.m.jobs[0]
        moves=j.motion(key)
        key=key.copy()
        for g in self.groups(ids):
            if len(g)<=1:
                continue
            d=max(0,round(float(np.median(moves[g]))*GRID/1000))
            move=floor_at(self.offsets[g[0]],d)
            for i in g:
                key[i]=(integer(j.xyz[i,2])+j.sign*move)/GRID
            final=evaluate(j.xyz[g,2],key[g])
            need(all(integer(t)-integer(j.xyz[i,2])==j.sign*move for i,t in zip(g,final)))
        return key
