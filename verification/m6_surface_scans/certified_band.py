"""What is still unachievable even with unusually strong local evidence?

A selected material vertex is exact for each of the two named numerical
references. All other reference coordinates may be wrong by EPS in Z.
This is a conditional geometry experiment, not a sensing or editing tool.
"""
from fractions import Fraction as F
from itertools import permutations
from pathlib import Path
import math
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import dot,chord_vectors
import surface_error as se
import paired_stress as ps
import relative_bound as rel
import lattice
import proof_io as io
from mixture import normal_ok

EPS=F(1,125)


def order(j,axis=1):
    """First contact of a band with the closed 1-ring of each scoring vertex."""
    values=j.mm[j.tri,axis]
    first=np.maximum(0.,np.maximum(values.min(axis=1),-values.max(axis=1)))
    touch=np.full(j.n,np.inf)
    np.minimum.at(touch,j.tri,first[:,None])
    rows={}
    for i in np.unique(j.patch).tolist():
        rows.setdefault(float(touch[i]),[]).append(i)
    need(min(rows)==0 and np.isfinite(max(rows)))
    levels=sorted(rows)
    return levels,[rows[t] for t in levels]


def cumulative(bands,h):
    need(type(h)is int and -1<=h<len(bands))
    return {i for b in bands[:h+1]for i in b}


def constant(m,tri):
    """The cone of allowed normals contains the current direction.

    D_i(theta)=nominal reference height minus current height. D_i and D_j
    intervals must meet at every pair. They are real intervals, hence a
    common intersection exists. Width zero is just an exact observation.
    """
    d={i:m.nominal[0][i]-m.base[i][2] for i in tri}
    h={i:m.nominal[1][i]-m.nominal[0][i] for i in tri}
    lo,hi=F(0),F(1)
    for i,j in permutations(tri,2):
        cap=m.pulses[i]+m.pulses[j]-d[i]+d[j]
        diff=h[i]-h[j]
        if diff>0:
            hi=min(hi,F(cap,diff))
        elif diff<0:
            lo=max(lo,F(cap,diff))
        elif cap<0:
            return None
        if hi<lo:
            return None
    v=[d[i]+h[i]*lo for i in tri]
    point=max(t-m.pulses[i]for i,t in zip(tri,v))
    corrections=[point-t for t in v]
    need(all(abs(t)<=m.pulses[i]for t,i in zip(corrections,tri)))
    return [str(lo),str(point)]


def join(m):
    """Propagate equality across an edge only with strict evidence."""
    history=[]
    while True:
        clusters=ps.combine([m.rows[f][0]for f in m.parallel])
        parent={i:c[0]for c in clusters for i in c}
        pending={}
        for f,(tri,n,choices)in m.rows.items():
            if f in m.parallel or not set(tri).intersection(m.initial):
                continue
            a=[parent.get(v,v)for v in tri]
            if len(set(a))!=2:
                continue
            s,=[i for i,g in zip(tri,a)if a.count(g)==1]
            scores=[(ps.gradient(m,f,c)[s],c)for c,(t,z)in enumerate(choices)if dot(n,t)>0]
            if scores and min(scores)[0]<=0<=max(scores)[0]:
                pending[f]=[s,min(scores)[1],max(scores)[1]]
        if not pending:
            return history
        history.append({str(f):r for f,r in pending.items()})
        m.parallel.update(pending)


class Band(se.Tube):
    def __init__(self,jobs,known,width=EPS):
        super().__init__(jobs,width,'independent')
        need(set(known)<=set(self.base))
        self.kind='independent'
        self.known=frozenset(known)
        self.pulses={i:0 if i in known else self.pulse for i in self.base}
        a=jobs[0]
        for i in known:
            cap=min([F(3,5)]+[F(1000*a.sign)*(F(float(j.target[i,2]))-F(float(a.xyz[i,2])))for j in jobs])
            need(cap>=0)
            self.vertex[i]=cap
        slot={}
        self.parallel={}
        for f,(tri,n,old) in list(self.rows.items()):
            table=[]
            seen=set()
            for c,(side,bits) in enumerate(self.choices):
                z=tuple(self.nominal[side][i]+a.sign*self.pulses[i]*(2*g-1)for i,g in zip(tri,bits))
                t=chord_vectors({i:(*self.base[i][:2],p)for i,p in zip(tri,z)},tri)
                need(t[2]==n[2])
                table.append((t,z))
                if t not in seen:
                    seen.add(t)
                    slot[f,c]=t
            self.rows[f]=tri,n,table
            if set(tri).intersection(self.initial):
                record=constant(self,tri)
                if record is not None:
                    self.parallel[f]=record
        self.slots=slot
        self.joins=join(self)


class Strict(se.TubeLayout):
    def __init__(self,m):
        super().__init__(m)
        a=m.jobs[0]
        self.count=0
        for row in self.enclosures.values():
            g=row['ids']
            x=tuple(a.sign*lattice.integer(a.xyz[i,2]) for i in g)
            bound,segments,survivors=rel.necessary(x,row['domain_cap'])
            need(row["representable_delta_cap"]<=bound<=row["representable_cap"])
            self.count+=bound<row["representable_cap"]
            self.caps[g[0]]=bound


def dual(m,raw):
    inner=m.bounds(raw,se.TubeLayout(m))
    if inner['upper_mm']<=.021:
        return dict(ordinary=inner,upper_mm=inner['upper_mm'])
    layout=Strict(m)
    if layout.count:
        q=rel.strict(m,layout,raw)
        return dict(ordinary=inner,relative=q,upper_mm=q['upper_mm'])
    return dict(ordinary=inner,upper_mm=inner['upper_mm'])


def fixed_requirement(jobs,key,levels,bands):
    """Sharp first band for the fixed movement's normal and overshoot tests.

    A violating face has just three vertices. It can change status only at
    the first-contact level of one of its own corners.
    """
    model=se.Tube(jobs,EPS,'independent')
    a=jobs[0]
    _,end=model.moved(key)
    rank={v:i for i,b in enumerate(bands)for v in b}
    block=[]
    cur=a.xyz[:,2]
    for h,value in [('key',key),('endpoint',io.endpoint(a,key))]:
        for i in np.flatnonzero(value!=cur).tolist():
            slack=min(F(a.sign*1000)*(F(float(t.target[i,2]))-F(float(value[i]))) for t in jobs)
            need(slack>=0)
            if slack<EPS:
                block.append([rank[i],h,i])
    for f,(tri,n,table) in model.rows.items():
        e=chord_vectors(end,tri)
        levels_here=sorted({rank[i]for i in tri})
        last=None
        for at in [-1]+levels_here:
            found=None
            for code,(side,bits) in enumerate(model.choices):
                if at<0:
                    z=table[code][0]
                else:
                    xyz={i:(*model.base[i][:2],model.nominal[side][i]+(rank[i]>at)*a.sign*
                               model.pulse*(2*t-1))for i,t in zip(tri,bits)}
                    z=chord_vectors(xyz,tri)
                if not normal_ok(n,e,z):
                    found=code
                    break
            if found is None:
                if last is not None:
                    block.append([at,'face',f,last])
                break
            last=found
        need(found is None)
    need(block)
    first=max(x[0]for x in block)
    return dict(index=first,half_mm=levels[first],count=sum(map(len,bands[:first+1])),
                supporting=[row[1:]for row in block if row[0]==first])
