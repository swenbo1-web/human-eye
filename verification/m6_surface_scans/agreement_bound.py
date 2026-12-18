"""Proofs on a common motion. This module does not call a solver or choose a target.

Outward rounded bounds below have millimetre units. A point giving a lower
objective bound is evaluated from the real float32 shape key. For an upper
bound we may drop collision, angle and storage constraints. The reported
bound is on *any* solution in the original feasible set, not just this point.
"""
from fractions import Fraction as F
import numpy as np
from paths import need
from stroke import evaluate
import duality as du
import normal_barrier as barrier
import normal_bound as nb
from trajectory import chord_vectors,dot


def models(jobs):
    ref=jobs[0]
    need(len(jobs)==2 and all(np.array_equal(q.xyz,ref.xyz) and np.array_equal(q.tri,ref.tri) for q in jobs))
    need(all(q.sign==ref.sign for q in jobs))
    ids=set.intersection(*(set(map(int,j.free)) for j in jobs))
    return sorted(ids)


def propagation(jobs):
    """Join the face rules before iterating. Two separate closures need not suffice."""
    remaining=set(models(jobs))
    origin=jobs[0].xyz[:,2].astype('<f4')
    n=len(remaining)
    history=[]
    cuts=[barrier.edges(j,origin) for j in jobs]
    while True:
        new={}
        for side,rows in enumerate(cuts):
            for f,ids,a in rows:
                keep=[(i,s) for i,s in zip(ids,a) if i in remaining]
                if len(keep)==3 or any(s>0 for i,s in keep):
                    continue
                for v,_ in keep:
                    new.setdefault(v,[side,f])
        if not new:
            break
        history.append({str(k):v for k,v in sorted(new.items())})
        remaining.difference_update(new)
    return dict(eligible=n,remaining=sorted(remaining),layers=history,forced=n-len(remaining))


def tangent(job,allowed,probe):
    """Affine upper bound on the reduction in RMS for any point 0<=x<=d.

    With r=d-probe>=0 the mass inner product <r,d-x> is nonnegative.
    Cauchy gives RMS(d-x) >= <r,d-x> / sqrt(A <r,r>). Drop positive
    mass in the numerator and enlarge the denominator, with area enclosures.
    """
    parts,hi=du.exact_mass(job)
    lo=sum(a for ids,a in parts)
    d=du.exact_targets(job)
    n0,_=du.normal_cost(parts,d,{})
    upper0=du.up_root((n0+sum((F(1,du.S)*(sum(d[i] for i in ids)**2+sum(d[i]**2 for i in ids))/12)
                        for ids,_ in parts))/lo)
    y={i:min(max(F(probe.get(i,0)),0),x) for i,x in d.items()}
    maxparts=[(ids,a+F(1,du.S))for ids,a in parts]
    norm,_=du.normal_cost(maxparts,d,y)
    if not norm:
        return upper0,{i:F(0) for i in allowed}
    den=du.up_root(hi*norm)
    _,g=du.normal_cost(parts,d,y)
    # g is -2*M*(d-y).
    a={i:-v/(2*den) for i,v in g.items()}
    need(min(a.values())>=0)
    c=upper0-sum(a[i]*q for i,q in d.items())
    return c,{i:a[i] for i in allowed}


def upper(jobs,charges):
    """Bound min gain by a convex combination of response-plane bounds.

    All numeric charges are untrusted until pointwise regenerated. LP status
    and convergence are not used to exclude a motion.
    """
    ids=set(propagation(jobs)["remaining"])
    targets=[du.exact_targets(j) for j in jobs]
    hi={i:min(d[i] for d in targets) for i in ids}
    if not ids:
        return dict(upper_mm=0.,forced=True)
    coeff={i:F(0) for i in ids}
    total,weight=F(0),F(0)
    for line in charges['objective']:
        mass=F(line['weight'])
        need(mass>0 and line['side'] in (0,1))
        q={int(i):F(v) for i,v in line['probe'].items()}
        c,g=tangent(jobs[line['side']],ids,q)
        total+=mass*c
        weight+=mass
        for i in ids:
            coeff[i]+=mass*g[i]
    need(weight>0)
    raw=[]
    for job in jobs:
        keys=np.unique(job.patch)
        base={i:tuple(F(float(v))*1000 for v in job.xyz[i])for i in keys}
        goal={i:tuple(F(float(v))*1000 for v in job.target[i])for i in keys}
        raw.append((base,goal))
    for line in charges['face']:
        k=line['side']
        need(k in (0,1) and line['face'] in jobs[k].support and len(line['w'])==3)
        g,b=nb.exact_row(jobs[k],*raw[k],line['face'],line['w'])
        amount=F(line['weight'])
        need(amount>=0)
        total+=b*amount
        for i,a in g.items():
            if i in ids:
                coeff[i]-=amount*a
    # Over discarded constraints this residual is at most the box support.
    rest=sum(max(0,w)*hi[i] for i,w in coeff.items())
    bound=(total+rest)/weight
    need(bound>=0)
    return dict(upper_mm=du.up(bound),remainder_mm=du.up(rest/weight),
        contributing_sides=sorted(set(a["side"] for a in charges['objective'])),
        supporting_planes=len(charges['face']),tangents=len(charges['objective']))


def effective(job,key):
    end=evaluate(job.xyz[:,2],key)
    return {int(i):job.sign*1000*(F(float(end[i]))-F(float(job.xyz[i,2]))) for i in np.unique(job.patch)}


def gain(job,key):
    d=du.exact_targets(job)
    motion=effective(job,key)
    need(all(0<=motion[i]<=d[i] for i in d))
    parts,uparea=du.exact_mass(job)
    big=[(ids,a+F(1,du.S))for ids,a in parts]
    area=sum(a for _,a in parts)
    low=du.lo_root(du.normal_cost(parts,d,{})[0]/uparea)-du.up_root(du.normal_cost(big,d,motion)[0]/area)
    high=du.up_root(du.normal_cost(big,d,{})[0]/area)-du.lo_root(du.normal_cost(parts,d,motion)[0]/uparea)
    return dict(verified_mm=du.down(low),up_mm=du.up(high))


def uniform_terms(jobs,key):
    """Per-face squared areas, integrated squared residuals and their reductions.

    Face normals and vertex depths are affine in the *same global blend*
    of the targets. Triangles with a vertical projection degeneracy are not used.
    """
    first,second=jobs
    need(np.array_equal(first.support,second.support))
    used=np.unique(first.patch)
    xyz=[{int(i):tuple(F(float(v))*1000 for v in j.target[i]) for i in used} for j in jobs]
    d,e=map(du.exact_targets,jobs)
    x=effective(first,key)
    need(all(0<=x[i]<=min(d[i],e[i]) for i in d))
    data=[]
    def m(v,w):
        return (sum(v)*sum(w)+dot(v,w))/12
    for tri in first.patch.tolist():
        vs=[chord_vectors(p,tri) for p in xyz]
        need(vs[0][2]==vs[1][2]>0)
        n=vs[0]
        n1=[u-v for u,v in zip(vs[1],n)]
        # Four times squared area, quadratic in t.
        a=(dot(n,n),2*dot(n,n1),dot(n1,n1))
        r=[d[i]-x[i] for i in tri]
        h=[e[i]-d[i] for i in tri]
        step=[x[i] for i in tri]
        z=(m(r,r),2*m(r,h),m(h,h))
        # Difference of squared costs is affine in t.
        diff=(2*m(r,step)+m(step,step),2*m(h,step))
        data.append((a,z,diff))
    return data


def blend_lower(data,l,r):
    """Every coefficient is rational. Bounds use exact minima of convex quadratics."""
    def eval2(q,t):
        return q[0]+t*(q[1]+t*q[2])
    lower,upper,loss,delta=F(0),F(0),F(0),F(0)
    for a,z,diff in data:
        lv,rv=eval2(a,l),eval2(a,r)
        m=min(lv,rv)
        if a[2]>0 and -2*l*a[2]>=a[1]>=-2*r*a[2]:
            m=min(m,a[0]-a[1]**2/(4*a[2]))
        lo,hi=du.lo_root(m),du.up_root(max(lv,rv))
        need(0<lo<=hi and z[2]>=0)
        lower+=lo
        upper+=hi
        loss+=hi*max(eval2(z,l),eval2(z,r))
        improvement=diff[0]+diff[1]*(l if diff[1]>=0 else r)
        need(improvement>=0)
        delta+=lo*improvement
    # sqrt(loss+improvement)-sqrt(loss) increases with improvement and decreases with loss.
    worst=loss/lower
    return du.lo_root(worst+delta/upper)-du.up_root(worst)


def continuum(jobs,key,tau=F(21,1000)):
    if not np.array_equal(jobs[0].support,jobs[1].support):
        return dict(status='different_domains')
    data=uniform_terms(jobs,key)
    queue=[(F(0),F(1))]
    table=[]
    while queue:
        l,r=queue.pop()
        bound=blend_lower(data,l,r)
        if bound>tau or r-l<=F(1,256):
            table.append([float(l),float(r),du.down(bound)])
            if bound<=tau:
                return dict(status="unresolved",portion=table[-1],subdivisions=len(table))
        else:
            m=(l+r)/2
            queue.extend([(m,r),(l,m)])
    need(table[0][0]==0. and table[-1][1]==1. and all(a[1]==b[0] for a,b in zip(table,table[1:])))
    return dict(status='uniform_gain',intervals=table,worst_mm=min(t[-1] for t in table))
