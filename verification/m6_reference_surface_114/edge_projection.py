"""Private numerical control. No Blender or product imports, no action generation."""
from __future__ import annotations

import math
import numpy as np

from matched_budget import projection
from transition import check, norms, compare
from verify_scope import close


def slope_rows(x, ref, tri, edges, ids):
    """Affine jump relative to the reference, using the two opposite vertex heights."""
    require_same = np.array_equal(x[:,:2],ref[:,:2])
    check(require_same and len(ids)==len(set(ids)),"axial_support")
    s = np.sign(ref[ids,2]-x[ids,2])
    check(min(s)==max(s) and abs(s[0])==1,"direction")
    xy = x[:,:2]*1000
    z = (x[:,2]-ref[:,2])*1000
    cols = dict(zip(ids, range(len(ids))))
    G = np.zeros((len(edges),len(ids)))
    jump = np.zeros(len(edges))
    for k,(a,b,i,j,_) in enumerate(edges):
        v = xy[b]-xy[a]
        n = np.asarray([-v[1],v[0]])/np.linalg.norm(v)
        for side,face in ((1,i),(-1,j)):
            c, = [p for p in tri[face] if p not in (a,b)]
            w = xy[c]-xy[a]
            t = (v@w)/(v@v)
            height = w@n
            check(abs(height)>1e-10,"vertical_or_degenerate")
            for p,u in ((a,t-1),(b,-t),(c,1)):
                scale = side*u/height
                jump[k] += scale*z[p]
                if p in cols:
                    G[k,cols[p]] += scale*s[cols[p]]
    check(np.allclose(jump,compare(x,ref,tri,edges)[1],atol=1e-10,rtol=0),"derivative_check")
    return G,jump


def project_steps(G, jump, t, uniform, caps):
    """Minimize ||amounts-uniform||²/2 in the zero-total-change subspace.

    Project each inequality normal onto the constant-sum hyperplane. Solve its
    dual by cyclic coordinate minimization. Use the unscaled inequalities again
    to verify the projected iterate. Return no amount on unresolved problems.
    """
    size = len(uniform)
    total = math.fsum(uniform)
    target = (1-t*.5)*abs(jump)
    h = np.r_[target-jump,target+jump,caps,np.zeros(size)]
    M = np.vstack((G,-G,np.eye(size),-np.eye(size)))
    b = h-M@uniform
    A = M-M.mean(axis=1,keepdims=True)
    lengths = norms(A)
    keep = lengths > 1e-13
    if np.any(b[~keep] < -1.e-10):
        return None,dict(status="incompatible_constant", count=int(np.sum(b[~keep]<-1.e-10)))
    A = np.ascontiguousarray(A[keep]/lengths[keep,None])
    b = b[keep]/lengths[keep]
    d = np.zeros(size)
    lam = np.zeros(len(b))
    positive = np.zeros(len(b),dtype=bool)
    # Keep input order; no selection by known label, location or residual magnitude.
    for it in range(20001):
        res = A@d-b
        violation = max(0.,float(max(res)))
        if violation <= 1.e-11:
            displacement = -(lam@A)
            amounts = projection(uniform+displacement,caps,total)
            delta = amounts-uniform
            worst = max(0.,float(max(M@amounts-h)))
            # Weak duality holds for every nonnegative multiplier vector.
            lower = -.5*(displacement@displacement)-lam@b
            primal = .5*(delta@delta)
            gap = float(primal-lower)
            deviation = max(abs(delta-displacement))
            if worst<=1.e-10 and abs(gap)<=1.e-10 and deviation<=1.e-9:
                check(min(lam)>=0. and min(amounts)>=0. and np.all(amounts<=caps),"bounds")
                close(math.fsum(amounts),total)
                return amounts,dict(status="projected" if it else "unchanged",
                            iterations=it, multipliers=int(sum(lam>0)),
                            primal_cost_mm2=float(primal), dual_bound_mm2=float(lower),
                            numerical_gap_mm2=gap, worst_linear_error=worst,
                            stationarity_error_mm=float(deviation))
        if it == 20000:
            break
        # A lower bound on the sum of nonnegative weighted violations over
        # the allowed per-vertex box can prove infeasibility, independently of d.
        if it>0 and it%100==0:
            coeff=lam@A
            lo=np.where(coeff>=0,-uniform,caps-uniform)
            margin=float(coeff@lo-lam@b)
            if margin>1.e-8*max(1.,float(sum(lam))):
                return None,dict(status="incompatible",iterations=it,
                                 box_certificate_minimum=margin,dual_weight=float(sum(lam)))
        for i in np.flatnonzero(positive | (res>0)):
            old=lam[i]
            new=max(0.,old+float(A[i]@d)-b[i])
            d+=(old-new)*A[i]
            lam[i]=new
            positive[i]=new>0.
        if it%100==99:
            d=-(lam@A)
    return None,dict(status="iteration_limit",iterations=it,worst_mm=violation)


def trial(cur,ref,tri,pairs,ids,t,peak):
    distances = abs(cur[ids,2]-ref[ids,2])*1000
    uniform = t*distances
    caps = np.minimum(peak,distances)
    check(0 < t <= 1 and max(uniform)<=peak+1.e-9,"wrong_initial_amount")
    G,jump = slope_rows(cur,ref,tri,pairs,ids)
    base = cur.copy()
    base[ids] += t*(ref-cur)[ids]
    check(np.allclose(jump+G@uniform,compare(base,ref,tri,pairs)[1],atol=1e-10,rtol=0),
          "wrong_prediction")
    amounts,proof = project_steps(G,jump,t,uniform,caps)
    if amounts is None:
        return base,None,proof
    if proof["status"]=="unchanged":
        return base,base.copy(),proof
    test = cur.copy()
    test[ids,2] += np.sign(ref[ids,2]-cur[ids,2])*amounts*.001
    check(np.allclose(jump+G@amounts,compare(test,ref,tri,pairs)[1],atol=1e-10,rtol=0),
          "wrong_projection")
    return base,test,proof
