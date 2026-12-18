"""A two-triangle conic face certificate. Search is separate from this verifier."""
from collections import defaultdict
from fractions import Fraction as F
from itertools import combinations
import math
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import dot,chord_vectors
from coherence import Atlas
from lattice import equalities,integer,Layout,shift_ranges,GRID
import lattice_audit
import normal_bound
import duality as du
import agreement_bound as ab


def determinant(a,b,c):
    x,y,z=a
    u,v,w=b
    p,q,r=c
    return x*(v*r-w*q)+y*(w*p-u*r)+z*(u*q-v*p)


def dependency(rows):
    """Each row sums to zero. Rank three and strict positivity are sufficient."""
    need(len(rows)==4 and all(len(q)==4 and sum(q)==0 for q in rows))
    w=[(-1)**i*determinant(*(r[:3]for r in rows[:i]+rows[i+1:])) for i in range(4)]
    if not(min(w)>0 or max(w)<0):
        return None
    unit=math.gcd(*w)
    v=tuple(abs(x)//unit for x in w)
    need(min(v)>0 and all(dot(v,col)==0 for col in zip(*rows)))
    return v


def gradient(m,f,index):
    tri,n,table=m.rows[f]
    t=table[index][0]
    q=dot(n,t)
    need(q>0)
    g=tuple(v*dot(n,n)-u*q for u,v in zip(n,t))
    a={}
    for i in tri:
        bumped={k:m.base[k] for k in tri}
        x,y,z=bumped[i]
        bumped[i]=x,y,z+m.jobs[0].sign
        a[i]=dot(g,chord_vectors(bumped,tri))
    d=math.gcd(*a.values())
    need(sum(a.values())==0)
    return {k:v//d for k,v in a.items()} if d else a


def certificate(m):
    """Scan all adjacent faces. Only the unblended endpoints are necessary here."""
    endpoints=[m.choices.index((i,)*3) for i in (0,m.d)]
    lookup=defaultdict(list)
    cache={}
    relevant=set(m.initial)
    for f,(tri,n,t)in m.rows.items():
        if not relevant.intersection(tri):
            continue
        if not all(dot(n,t[k][0])>0 for k in endpoints):
            continue
        for edge in combinations(sorted(tri),2):
            lookup[edge].append(f)
    supported=[]
    checked=0
    for shared,ids in sorted(lookup.items()):
        for i,j in combinations(ids,2):
            idx=sorted(set(m.rows[i][0]+m.rows[j][0]))
            need(len(idx)==4)
            four=[]
            for f in [i,j]:
                if f not in cache:
                    cache[f]=[gradient(m,f,k)for k in endpoints]
                four.extend([tuple(v.get(k,0)for k in idx)for v in cache[f]])
            alpha=dependency(four)
            checked+=1
            if alpha:
                supported.append(dict(edge=list(shared),faces=[i,j],vertices=idx,weights=list(alpha)))
    return dict(examined=checked,circuits=supported)


def combine(series):
    """Transitive closure of overlapping constancy constraints."""
    parent={}
    def root(i):
        while parent[i]!=i:
            i=parent[i]
        return i
    for ids in series:
        for i in ids:
            parent.setdefault(i,i)
        group=sorted(set(root(i)for i in ids))
        for i in group[1:]:
            parent[i]=group[0]
    result=defaultdict(list)
    for i in sorted(parent):
        result[root(i)].append(i)
    return sorted(result.values())


class Collective(Layout):
    """Substitute an exact common translation on certified groups. Not a tolerance."""
    def __init__(self,m):
        self.m=m
        self.start=m.closure()
        old,groups=equalities(m)
        self.relations=certificate(m)
        common=combine(groups+[row["vertices"] for row in self.relations["circuits"]])
        self.caps={}
        self.enclosures={}
        self.family={}
        self.offsets={}
        self.probed=0
        a=m.jobs[0]
        for group in common:
            cap=min([3*GRID//5000]+[a.sign*(integer(t.target[i,2])-integer(a.xyz[i,2]))
                                 for t in m.jobs for i in group])
            offsets=tuple(a.sign*integer(a.xyz[i,2])for i in group)
            envelope=shift_ranges(offsets,cap)
            offsets_exact=shift_ranges(offsets+(0,),cap)
            bound=envelope[-1][1]
            attained=offsets_exact[-1][1]
            self.probed+=lattice_audit.check(list(offsets),cap,bound,attained)
            for i in group:
                self.family[i]=group
            key=group[0]
            self.caps[key]=bound
            self.offsets[key]=offsets_exact
            self.enclosures[str(key)]=dict(ids=group,domain_cap=cap,
                     representable_cap=bound,representable_delta_cap=attained,
                     limit_mm=du.down(F(cap*1000,GRID)),stored_mm=du.up(F(bound*1000,GRID)))
        self.eligible=self.allowed(set(self.start['remaining']),False)
        self.receipt=dict(initial=list(sorted(m.initial)),eligible=sorted(self.eligible),baseline=old,
                     families=self.enclosures,relations=self.relations,audit_nodes=self.probed)


def recheck(m,charge,objectives=None,*,with_circuits=True):
    """Bound worst-case RMS improvement. Objectives must be members of the family.

    The caller constructs and checks any additional blended scoring fields.
    Constraint normals are always reconstructed from admissible local choices.
    """
    need(isinstance(m,Atlas) and not hasattr(m,'special'))
    layout=Collective(m) if with_circuits else Layout(m)
    ids=layout.eligible
    if not ids:
        return dict(upper_mm=0.,empty=True)
    a=m.jobs[0]
    cost=weight=F(0)
    g={i:F(0)for i in ids}
    if objectives is None:
        objectives=m.jobs
    for item in charge['objective']:
        side=item['side']
        p=F(item["weight"])
        need(p>0 and 0<=side<len(objectives))
        value,coef=ab.tangent(objectives[side],ids,{int(i):F(q)for i,q in item["probe"].items()})
        cost+=p*value
        weight+=p
        for i,u in coef.items():
            g[i]+=p*u
    need(weight>0)
    start={i:tuple(F(v*1000,m.unit)for v in x)for i,x in m.base.items()}
    for item in charge["face"]:
        f,c=item["face"],item["code"]
        p=F(item["weight"])
        need(p>=0 and f in m.rows and 0<=c<len(m.choices))
        indices,n,choices=m.rows[f]
        target={i:(*start[i][:2],F(z*1000,m.unit))for i,z in zip(indices,choices[c][1])}
        deriv,b=normal_bound.exact_row(a,start,target,f,item['w'])
        cost+=p*b
        for i,x in deriv.items():
            if i in g:
                g[i]-=p*x
    targets=[du.exact_targets(q)for q in m.jobs]
    support=F(0)
    for group in layout.groups(ids):
        top=min([F(3,5)]+[v[i]for v in targets for i in group])
        if len(group)>=2:
            top=min(top,F(layout.caps[group[0]]*1000,GRID))
        need(top>=0)
        support+=max(0,sum(g[i] for i in group))*top
    need(cost+support>=0)
    return dict(upper_mm=du.up((cost+support)/weight),planes=len(charge["face"]),
                tangents=len(charge["objective"]),box_mm=du.up(support/weight))
