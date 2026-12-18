"""Research on simultaneous single-axis shape and face-normal progress.

Within a graph, every face normal divided by its vertical component is affine
in the heights. Use an inner polygon of its target cone, then check the actual
binary32 endpoints using integer dot products with no trigonometric tolerance.
"""
from pathlib import Path
import math
import time
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from stroke import evaluate,encode,admissible,angle,normals
from trajectory import chord_vectors,integer_vertices,dot,proof
from normal_barrier import propagate,edges
import cones


def progress(job,origin,key):
    """Compare every triangle's normal with the direction of that same target triangle."""
    used = np.unique(job.patch)
    _,_,before = integer_vertices(job.xyz,evaluate(job.xyz[:,2],origin),used)
    _,_,after = integer_vertices(job.xyz,evaluate(job.xyz[:,2],key),used)
    _,_,target = integer_vertices(job.xyz,job.target[:,2],used)
    counts = [0,0,0]
    lost = []
    gained = []
    for i,t in zip(job.support.tolist(),job.patch.tolist()):
        s,e,w = [chord_vectors(src,t) for src in (before,after,target)]
        sa = dot(s,w)
        ea = dot(e,w)
        if (sa<0)!=(ea<0):
            d = -1 if sa>=0 else 1
        else:
            delta = ea**2*dot(s,s)-sa**2*dot(e,e)
            d = (1 if sa>=0 else -1)*((delta>0)-(delta<0))
        counts[d+1] += 1
        if d<0:
            lost.append(i)
        elif d>0:
            gained.append(i)
    return dict(worse=counts[0],equal=counts[1],closer=counts[2],worse_faces=lost,closer_faces=gained)


def slopes(job,chosen,key):
    """n_f / n_f,z for each face touching one of the given movable vertices."""
    remap = np.full(job.n,-1,dtype=int)
    remap[chosen]=np.arange(len(chosen))
    faces = job.patch[(remap[job.patch]>=0).any(axis=1)]
    n = len(chosen)
    p = job.mm[faces]
    a = np.linalg.inv((p[:,1:,:2]-p[:,0:1,:2]))
    m = a@np.array([[1.,-1.,0.],[1.,0.,-1.]])
    pos = evaluate(job.xyz[:,2],key)*1000
    z = pos[faces]
    u = np.ones((len(faces),3))
    u[:,:2]=np.einsum('bij,bj->bi',m,z)
    target = normals(job.goal,faces)
    points = remap[faces]
    valid = points>=0
    J = np.zeros((len(faces),3,n))
    row,k = np.nonzero(valid)
    J[row,:2,points[valid]]=m[row,:,k]*job.sign
    check = job.mm.copy()
    check[:,2]=pos
    need(abs(u/np.linalg.norm(u,axis=1)[:,None]-normals(check,faces)).max()<1.e-9)
    return u,J,target,faces


def poly(u,J,target,k,reserve,slack=0.):
    """A cone contains the input direction as a generating ray of its inscribed polygon."""
    dot0 = (u*target).sum(axis=1)
    if (dot0<=0.).any():
        return None
    w = u-target*dot0[:,None]
    transverse = np.linalg.norm(w,axis=1)
    p = w/np.maximum(transverse,1.e-12)[:,None]
    flat = transverse<1.e-12
    if np.any(flat):
        if not slack:
            return None
        directions = np.cross(np.eye(3)[np.argmin(abs(target[flat]),axis=1)],target[flat])
        p[flat]=directions/np.linalg.norm(directions,axis=1)[:,None]
    q = np.cross(target,p)
    t = 2.*math.pi/k*(np.arange(k)+.5)
    c = math.cos(math.pi/k)
    extent = np.arctan2(transverse,dot0)+np.radians(slack)
    if extent.max()>=math.pi/2:
        return None
    tol = c*np.tan(extent)
    # At the input, two consecutive polygon planes give equality.
    W = np.cos(t)[None,:,None]*p[:,None,:]+np.sin(t)[None,:,None]*q[:,None,:]-(tol[:,None]*target)[:,None,:]
    a = np.matmul(W,J).reshape(-1,J.shape[2])
    b = (c-np.cos(t)[None,:])*transverse[:,None]
    if slack:
        b += (dot0*tol-c*transverse)[:,None]
    b -= (np.minimum(transverse*.001,reserve))[:,None]
    return a,b.ravel()


def problem(job,origin,unlocked,k,reserve,volume_caps=None,slack=0.):
    ids = np.array(unlocked,dtype=int)
    where = job.index[ids]
    alpha = job.motion(origin)[job.free]
    old = job.statistics(origin)
    margin = min(.003,.25*(8.-old["max_added_deg"]))
    if margin<=0.:
        return None
    base,rhs,_ = cones.cone(job,alpha,margin=margin)
    h = rhs-base@alpha
    active = base[:,where]
    u,J,t,faces = slopes(job,ids,origin)
    if isinstance(reserve,dict):
        bad = {tuple(job.tri[i]):eps for i,eps in reserve.items()}
        reserve = np.array([bad.get(tuple(f),0.) for f in faces])
    planes = poly(u,J,t,k,reserve,slack)
    if planes is None:
        return None
    poly_a,poly_b = planes
    aa = [active,poly_a,np.ones((1,len(ids)))]
    peak=.6
    if volume_caps is not None:
        peak,total,volume = volume_caps
        v = job.volume_weights[ids]
        aa.append(v[None,:])
    else:
        total = 16.
    margin_z = 2.5e-7
    bb = [h,poly_b,[total-alpha.sum()-len(ids)*margin_z]]
    if volume_caps is not None:
        bb.append([volume-old["swept_mm3"]-v.sum()*margin_z])
    a,b = np.vstack(aa),np.concatenate(bb)
    scales = np.max(abs(a),axis=1)
    keep = scales>0
    if (b[~keep]<-1.e-10).any():
        return None
    scales = scales[keep]
    mat = a[keep]/scales[:,None]
    vec = b[keep]/scales
    high = np.minimum(job.hi[where],peak-margin_z)-alpha[where]
    H,g = job.quadratic()
    return mat,vec,high,(H@alpha+g)[where],H[np.ix_(where,where)],where


def proposal(job,origin,mode,k=24,reserve=2.e-7,volume_caps=None,held=(),slack=0.):
    need(mode in ("depth","linear"))
    barrier = propagate(job,origin) if not slack else dict(unresolved=job.free.tolist())
    stats = dict(barrier=barrier,method=mode,sides=k,reserve=reserve)
    ids = sorted(set(barrier['unresolved'])-set(held))
    if not ids:
        return None,dict(stats,reason="normal_barrier")
    qp = problem(job,origin,ids,k,reserve,volume_caps,max(0.,slack-.0001))
    if qp is None:
        return None,dict(stats,reason="outside_inner_construction")
    mat,vec,upper,g,H,where = qp
    stats.update(rows=len(vec))
    if np.min(upper)<=0.:
        return None,dict(stats,reason="insufficient_storage_reserve")
    try:
        x,_ = cones.optimize(mat,vec,np.zeros_like(upper),upper,1.e4*g,H=1.e4*H if mode=="depth" else None)
    except (ArithmeticError,ValueError) as exc:
        return None,dict(stats,reason=str(exc))
    alpha = job.motion(origin)[job.free]
    trial = alpha.copy()
    trial[where] += x
    key = encode(job,trial,origin)
    # Retain the exact origin bits on vertices removed by the barrier.
    fixed = np.ones(job.n,dtype=bool)
    fixed[ids] = False
    key[fixed] = origin[fixed]
    return key,stats


def check(job,origin,key):
    result = job.statistics(key)
    actual = job.motion(key)
    base = job.motion(origin)
    marks = progress(job,origin,key)
    audit = proof(job,key)
    accepted = bool(admissible(result) and audit["ok"] and not marks["worse"] and
            np.all(actual>=base) and np.any(actual>base) and marks["closer"]>0)
    return dict(stats=result,normal=marks,interval=audit,accepted=accepted)


def development(job,keys,mode,start,k,reserve):
    origin = keys['A'] if start=='A' else job.xyz[:,2].astype('f')
    t = time.perf_counter()
    key,meta = proposal(job,origin,mode,k,reserve)
    status = None if key is None else check(job,origin,key)
    return key,meta,status,round(time.perf_counter()-t,3)


def repair(job,origin,mode='depth',k=24,volume_caps=None,tries=7):
    margins = {}
    held = set()
    history = []
    started = time.perf_counter()
    reserve_delta = 2.0e-7
    for i in range(tries):
        key,meta = proposal(job,origin,mode,k,margins.copy(),volume_caps,held)
        history.append(dict(meta,held=sorted(held)))
        if key is None:
            if meta["reason"]=="normal_barrier" or not margins:
                break
            for f in margins:
                held.update(job.tri[f].tolist())
            margins.clear()
            continue
        state = check(job,origin,key)
        history[-1]["stored"]=dict(accepted=state["accepted"],lost=state["normal"]["worse_faces"],
          closer=state["normal"]["closer"],interval=state["interval"],stats=state["stats"])
        if state["accepted"]:
            return key,state,history,time.perf_counter()-started
        lost = state["normal"]["worse_faces"]
        if not lost:
            break
        for f in lost:
            if f in margins:
                held.update(job.tri[f].tolist())
                del margins[f]
            else:
                margins[f] = reserve_delta
    return origin.copy(),check(job,origin,origin),history,time.perf_counter()-started
