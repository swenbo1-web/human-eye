"""Exact face-wise tests and a uniform scene RMS bound for independent vertex intervals."""
import sys
from pathlib import Path
from fractions import Fraction as F
from itertools import product
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import chord_vectors,dot
from stroke import evaluate
import agreement_bound as ab
import duality as du

CORNERS=list(product((0,1),repeat=3))


def exact_xyz(xyz,ids):
    return {i:tuple(F(float(q))*1000 for q in xyz[i])for i in ids}


def prepare(jobs):
    a,b=jobs
    ab.models(jobs)
    need(np.array_equal(a.support,b.support) and np.array_equal(a.moving,b.moving))
    ids=np.unique(a.patch).tolist()
    x=exact_xyz(a.xyz,ids)
    return x,[exact_xyz(j.target,ids) for j in jobs]


def form(triangle,axis):
    n=chord_vectors(triangle,axis)
    need(n[2]>0)
    return n


def normal_ok(n,e,r):
    # Use signed cosines. Avoid normalising and comparing rounded angles.
    s=dot(n,r)
    t=dot(e,r)
    if (s>=0)!=(t>=0):
        return t>=0
    diff=t*t*dot(n,n)-s*s*dot(e,e)
    return diff>=0 if s>=0 else diff<=0


def data(jobs,key):
    """Corner normals, lower / upper area, and the MSE difference for each vertex box."""
    x,t=prepare(jobs)
    after=evaluate(jobs[0].xyz[:,2],key)
    state={i:(p[0],p[1],F(float(after[i]))*1000) for i,p in x.items()}
    faces=[]
    def ms(z):
        return (sum(z)**2+dot(z,z))/12
    for f,ids in zip(jobs[0].support.tolist(),jobs[0].patch.tolist()):
        n=form(x,ids)
        e=form(state,ids)
        choices=[]
        low=[None]*3
        high=[None]*3
        v=[]
        for binary in CORNERS:
            tri={i:t[q][i] for q,i in zip(binary,ids)}
            aim=form(tri,ids)
            need(n[2]==e[2]==aim[2])
            loss=ms([tri[i][2]-state[i][2]for i in ids])
            base=ms([tri[i][2]-x[i][2] for i in ids])
            need(base>=loss)
            choices.append((aim,base-loss,loss))
            v.append(dot(aim,aim))
            for dim in range(3):
                low[dim]=min(low[dim],aim[dim]) if low[dim] is not None else aim[dim]
                high[dim]=max(high[dim],aim[dim]) if high[dim] is not None else aim[dim]
        # Norm of a convex combination is at most the largest endpoint norm.
        # A componentwise box around the zonotope gives a valid lower bound.
        least=sum(max(0,l,-h)**2 for l,h in zip(low,high))
        min_area,max_area=du.lo_root(least)/2,du.up_root(max(v))/2
        need(0<min_area<=max_area)
        faces.append((f,n,e,choices,min_area,max_area))
    return faces


def contrast(row,radius=1):
    """At diameter r, the domain is (1-r)*diagonal_segment + r*cube."""
    f,n,e,choices,*_=row
    for index,(v,_,_) in enumerate(choices):
        if radius==1:
            if not normal_ok(n,e,v):
                return dict(face=f,bits=CORNERS[index],at=0)
            continue
        for base in (0,-1):
            a=choices[base][0]
            current=tuple(c+radius*(q-c) for c,q in zip(a,v))
            if not normal_ok(n,e,current):
                return dict(face=f,bits=CORNERS[index],at=int(base!=0))
    return None


def diameter(faces):
    """Return an included lower endpoint and an excluded upper endpoint; no extrapolation from samples."""
    fail=[r for r in faces if contrast(r)]
    if not fail:
        return dict(lower=1.,upper=None,failed=0)
    left,right=F(0),F(1)
    latest=contrast(fail[0])
    for _ in range(44):
        radius=(left+right)/2
        bad=None
        for row in fail:
            bad=contrast(row,radius)
            if bad:
                break
        if bad:
            right=radius
            latest=bad
        else:
            left=radius
    return dict(lower=float(left),upper=float(right),failed=len(fail),witness=latest)


def guarantee(faces,estimate):
    """All targets simultaneously, via AM-GM and concavity of a face residual margin.

    For loss V and improvement Z the condition is Z > tau^2 A + 2*tau*sqrt(V*A).
    Fix k>0. Replace the last term by tau*(V/k+k A). The unweighted
    inequality is a concave quadratic over three interval coordinates.
    Its minimum is at a corner. Use the appropriate outward area for its sign.
    """
    tau=F(21,1000)
    def bound(k):
        need(k>0)
        result=F(0)
        for _,_,_,vertices,lo,hi in faces:
            value=min(delta-tau*tau-tau*(loss/k+k)for _,delta,loss in vertices)
            result+=value*(lo if value>=0 else hi)
        return result
    k=max(F(1,1000),F(round(10000*estimate),10000))
    best=bound(k)
    # A first success suffices, otherwise try a small deterministic spread.
    if best<=0:
        for s in [8,12,6,14,9,11,7,13]:
            t=k*F(s,10)
            b=bound(t)
            if b>best:
                k,best=t,b
            if best>0:
                break
    return dict(pass_rms_for_whole_box=bool(best>0),margin_mm4=du.down(best),
                support_k_mm=str(k))


def inspect(jobs,key):
    rows=data(jobs,key)
    ratio=diameter(rows)
    limit=guarantee(rows,sum(j.statistics(key)['rms_mm']for j in jobs)/2)
    return dict(normals=ratio,energy=limit,faces=len(rows),
                geometric_tests_pass=not ratio['failed'] and limit['pass_rms_for_whole_box'])


def color(j):
    # Distinct nonzero binary vectors with a leading one. Every three distinct
    # vectors are linearly independent over F_2. Consequently the parity
    # assignments below contain every per-triangle choice of bits.
    adjacent={int(i):set()for i in np.unique(j.patch)}
    for tri in j.patch.tolist():
        for v in tri:
            adjacent[v].update(set(tri)-{v})
    labels={}
    for i in sorted(adjacent,key=lambda r:(-len(adjacent[r]),r)):
        cousins={labels[v]for v in adjacent[i] if v in labels}
        labels[i]=min(set(range(len(cousins)+1))-cousins)
    size=2**max(labels.values()).bit_length()
    codes={k:size+v for k,v in labels.items()}
    # Verify actual coverage even on a graph with an unexpected colouring.
    patterns={tuple(codes[i] for i in t)for t in j.patch.tolist()}
    for tri in patterns:
        need({tuple((w&i).bit_count()%2 for i in tri) for w in range(size*2)}==set(CORNERS))
    return codes,size*2


def assignments(jobs):
    import copy
    a,b=jobs
    codes,size=color(a)
    views=[]
    for w in range(size):
        p=copy.copy(a)
        p.target=a.target.copy()
        use=[i for i,c in codes.items() if (c&w).bit_count()%2]
        p.target[use]=b.target[use]
        p.goal=p.target*1000
        p.demand=p.sign*(p.goal[:,2]-p.mm[:,2])
        p.hi=p.demand[p.free]
        # All remaining fields describe the same current surface and domain.
        # Area and objective fields are not used on these auxiliary face rows.
        views.append(p)
    return views
