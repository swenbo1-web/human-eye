"""Checkable bound on the best attainable RMS under per-face normal preservation.

The solver can return any nonnegative weights, even if no optimal solution
is found. Every weighted inequality is re-created using rational arithmetic.
"""
from fractions import Fraction as F
from math import pi
import numpy as np
from paths import need
from stroke import evaluate
from trajectory import dot,chord_vectors,trig,PI_HIGH
import duality as du
import cones
from face_progress import slopes
from normal_barrier import propagate


def graph_normal(coords,ids):
    n = chord_vectors(coords,ids)
    need(n[2]>0)
    return tuple(x/n[-1] for x in n)


def support(current,target,w,slack=0.):
    """Given any w, construct a valid half-space normal for permitted face normals."""
    a,b,c = dot(target,target),dot(current,current),dot(target,current)
    need(c>0)
    d,e = dot(w,w),dot(w,target)
    if slack:
        need(0<slack<=8.)
        _,s,c0,_ = trig(F(slack)*PI_HIGH/180)
        t = du.up_root(a*b-c*c)/c
        need(t*s<c0)
        tan_max = (t*c0+s)/(c0-t*s)
        radius = tan_max*du.up_root(a*d-e*e)
    else:
        radius = du.up_root((a*b-c*c)*(a*d-e*e))/c
    coeff = (e+radius)/a
    return tuple(p-coeff*q for p,q in zip(w,target))


def exact_row(job,base,goal,face,vector,slack=0.):
    """a.d <= z with d measured from the origin and all coordinates in mm."""
    ids = job.tri[face].tolist()
    n,t = graph_normal(base,ids),graph_normal(goal,ids)
    plane = support(n,t,tuple(F(v) for v in vector),slack)
    a = {}
    for i in ids:
        v = {j:base[j] for j in ids}
        x,y,z = v[i]
        v[i] = x,y,z+job.sign
        change = tuple(p-q for p,q in zip(graph_normal(v,ids),n))
        a[i] = dot(plane,change)
    intercept = -dot(n,plane)
    need(intercept>=0 and sum(a.values())==0)
    return a,intercept


def prices(job,origin,key,k=64,slack=0.):
    """An outer polygon and a linearized objective supply useful but untrusted prices."""
    ids = np.array(propagate(job,origin)["unresolved"],dtype=int) if not slack else job.free
    if not len(ids):
        return [],"forced"
    cols = job.index[ids]
    floor = job.motion(origin)[ids]
    gaps = job.demand[ids]-floor
    u,J,v,tri = slopes(job,ids,origin)
    faces = job.support[np.isin(job.patch,ids).any(axis=1)]
    need(np.array_equal(tri,job.tri[faces]))
    n0 = np.sum(u*v,axis=1)
    noise = u-v*n0[:,None]
    h = np.linalg.norm(noise,axis=1)
    if (n0<=0.).any() or np.min(h)<1.e-14:
        return [],"normal_outside_domain"
    p = noise/h[:,None]
    q = np.cross(v,p)
    angles = np.arange(k)*2*pi/k
    W = np.cos(angles)[None,:,None]*p[:,None,:]+np.sin(angles)[None,:,None]*q[:,None,:]
    theta = np.arctan2(h,n0)+np.radians(slack)
    if np.max(theta)>=pi*.5:
        return [],"unbounded_cone"
    slope = np.tan(theta)
    W -= slope[:,None,None]*v[:,None,:]
    # Add the candidate tangent if distinct. Peaks in normal space occur between lattice rays.
    f = u+np.einsum("bij,j->bi",J,job.motion(key)[ids]-floor)
    ray = f-v*(f*v).sum(axis=1)[:,None]
    axis = ray/np.maximum(1e-12,np.linalg.norm(ray,axis=1))[:,None]
    W = np.concatenate([W,(axis-slope[:,None]*v)[:,None,:]],axis=1)
    A = np.matmul(W,J).reshape(-1,len(ids))
    b = -np.einsum('bki,bi->bk',W,u).ravel()
    b = np.maximum(b,0.)
    scales = np.max(abs(A),axis=1)
    scales = np.maximum(scales,1.e-9)
    H,g = job.quadratic()
    grad = (H@job.motion(key)[job.free]+g)[cols]*job.areas.sum()
    try:
        _,money = cones.optimize(A/scales[:,None],b/scales,np.zeros(len(ids)),gaps,grad*100.)
    except (ValueError,ArithmeticError) as e:
        return [],str(e)
    result = []
    for index in np.flatnonzero(money>1.e-9):
        i,j = divmod(index,k+1)
        result.append(dict(face=int(faces[i]),w=W[i,j].tolist(),price=float(money[index]/(100*scales[index]))))
    return result,"generated"


def exact(job,origin,key,money,slack=0.):
    areas,denom = du.exact_mass(job)
    target = du.exact_targets(job)
    allowed = set(propagate(job,origin)["unresolved"]) if not slack else set(map(int,job.free))
    used = sorted(target)
    start = evaluate(job.xyz[:,2],origin)
    result = evaluate(job.xyz[:,2],key)
    goal = {i:tuple(F(float(v))*1000 for v in job.target[i]) for i in used}
    base = {i:(*goal[i][:2],F(float(start[i]))*1000) for i in used}
    motion = {i:job.sign*(F(float(result[i]))-F(float(start[i])))*1000 for i in used}
    residual = {i:job.sign*(goal[i][2]-base[i][2]) for i in used}
    need(all(residual[i]>=motion[i]>=0 and (i in allowed or not motion[i]) for i in used))
    x = {i:motion[i] for i in allowed}
    val,g = du.normal_cost(areas,residual,x)
    ground,_ = du.normal_cost(areas,residual,{i:residual[i] for i in allowed})
    correction = {i:-v for i,v in g.items()}
    total = F(0)
    for row in money:
        v = F(row["price"])
        need(v>=0 and row["face"] in job.support and len(row["w"])==3)
        a,b = exact_row(job,base,goal,row["face"],row["w"],slack)
        total += v*b
        for j,p in a.items():
            if j in allowed:
                correction[j] -= v*p
    remainder = sum(max(0,d)*residual[i] for i,d in correction.items())
    estimate = val-sum(x[i]*g[i] for i in allowed)-total-remainder
    lower = max(ground,estimate)
    need(lower<=val)
    raw,_ = du.normal_cost(areas,residual,{})
    base_area = sum(a for _,a in areas)
    return dict(normal_lower_mm=du.down(du.lo_root(lower/denom)),
                max_gain_mm=du.up(du.up_root(raw/base_area)-du.lo_root(lower/denom)),
                proved_gain_mm=du.down(du.lo_root(raw/denom)-du.up_root(val/base_area)),
                barrier_lower_mm=du.down(du.lo_root(ground/denom)),
                price_count=len(money),dual_remainder_mm4=du.up(remainder),
                further_gain_mm_upper=du.up(du.up_root(val/sum(a for _,a in areas))-du.lo_root(lower/denom)))
