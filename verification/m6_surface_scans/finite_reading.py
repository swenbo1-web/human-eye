"""A tighter vertical error band at selected corners. Still a box, no probability law."""
from pathlib import Path
from fractions import Fraction as F
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import chord_vectors
import certified_band as cb
import ribs
import proof_io as io
import uncertainty_run as study
import verify_design as vd

RADII=(F(1,2000),F(1,500))
N=1<<30


def reading(jobs,pins,width):
    need(isinstance(width,F)and 0<=width<=cb.EPS)
    ids=list(pins)
    need(len(ids)==len(set(ids)) and all(type(i)is int for i in ids))
    m=ribs.Measured(jobs,{i:(i,width/cb.EPS) for i in ids})
    need(set(ids)<=set(m.base))
    m.known=frozenset(ids)
    # Express the parallel witnesses by common height intervals rather than by
    # their convex weights. No identifications between *different* vertices.
    seeds=set(m.parallel)-{int(f)for block in m.joins for f in block}
    proof={f:t for f,(tri,n,table) in m.rows.items()if set(tri)&set(m.initial)
            and (t:=cb.constant(m,tri)) is not None}
    need(set(proof)==seeds)
    m.parallel.update(proof)
    for i,p in m.pulses.items():
        need(F(1000*p,m.unit)==(width if i in m.known else cb.EPS))
    return m


def brackets(jobs,pins,key):
    """Find the last passing normal/non-overshoot cell of a dyadic partition.

    No tolerance or trigonometric rounding. At fixed sign pattern the score
    (cos_after-cos_before)*norm(target) varies affinely in the radius.
    """
    j=jobs[0]
    box=cb.Band(jobs,pins)
    depth=N
    witness=None
    for name,z in [('key',key),('eval',io.endpoint(j,key))]:
        for i in np.flatnonzero(z!=j.xyz[:,2]).tolist():
            slack=min(F(j.sign*1000)*(F(float(p.target[i,2]))-F(float(z[i])))for p in jobs)
            if i in pins:
                n=slack*N//cb.EPS
                if n<depth:
                    depth=n
                    witness=dict(vertex=i,value=name)
            else:
                need(slack>=cb.EPS)
    need(0<=depth<=N)
    _,end=box.moved(key)
    rows=[]
    for f,(tri,n,table)in box.rows.items():
        if not set(pins).intersection(tri):
            continue
        e=chord_vectors(end,tri)
        if all(u*e[2]==v*n[2] for u,v in zip(n,e)):
            continue
        for c,(side,bits)in enumerate(box.choices):
            start=table[c][0]
            goal={i:(*box.base[i][:2],box.nominal[side][i]+(2*b-1)*j.sign*box.pulse)
                  for i,b in zip(tri,bits)}
            t=chord_vectors(goal,tri)
            need(io.no_loss(n,e,start))
            if not io.no_loss(n,e,t):
                rows.append((n,e,start,t,f,c))
    def failure(q):
        if q>depth:
            return witness
        for n,e,a,b,f,c in rows:
            target=tuple((N-q)*u+q*v for u,v in zip(a,b))
            if not io.no_loss(n,e,target):
                return dict(face=f,choice=c)
        return None
    lo,hi=0,N+1
    while hi-lo>1:
        q=(lo+hi)//2
        if failure(q)is None:
            lo=q
        else:
            hi=q
    return dict(through=lo,denominator=N,mm=float(lo*cb.EPS/N),
                limiting=None if hi>N else failure(hi),bad_at_full=len(rows))


def arms():
    prior,a,b,extra=vd.files()
    for k,jobs,_ in study.inputs():
        offer=b[k]['tests']['F']
        record=offer if 'source' not in offer else a[k][offer['source']]
        if record['status']=='constructed':
            need(set(offer['pins'])==set(record['pins']))
            yield k,jobs,offer['pins'],io.key(jobs[0].xyz,record['key'])
