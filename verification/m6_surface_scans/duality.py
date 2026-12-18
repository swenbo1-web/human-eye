"""Outward bound for an axial edit with prescribed held vertices.

Solver rows and multipliers may be approximate. Only recomputed support
functions, finite boxes and nonnegative multipliers enter the certificate.
"""
from fractions import Fraction as F
from itertools import product
from math import isqrt
import numpy as np

from paths import need
from trajectory import (PI_HIGH,TRIG,trig,chord_vectors,ceil,floor,dot)
import cones

S = 10**16


def lo_root(z):
    need(z>=0)
    return F(isqrt(floor(z*S*S)),S)


def up_root(z):
    return lo_root(z)+F(1,S)


def down(z,scale=10**12):
    return floor(z*scale)/scale


def up(z,scale=10**12):
    return ceil(z*scale)/scale


def exact_mass(job):
    """Lower-weight energy and an upper denominator. All dot products here are rational."""
    xyz = {int(k):tuple(F(float(v)) for v in job.goal[k]) for k in np.unique(job.patch)}
    portions,hi_area = [],F(0)
    for row in job.patch.tolist():
        n = chord_vectors(xyz,row)
        a = lo_root(dot(n,n))/2
        need(a>0)
        portions.append((row,a))
        hi_area += a+F(1,S)
    return portions,hi_area


def exact_targets(job):
    return {int(k):job.sign*(F(float(job.goal[k,2]))-F(float(job.mm[k,2]))) for k in np.unique(job.patch)}


def normal_cost(parts,target,x):
    value,g = F(0),{i:F(0) for i in x}
    for row,area in parts:
        r = [target[i]-x.get(i,0) for i in row]
        value += area*(sum(r)**2+dot(r,r))/12
        for i,e in zip(row,r):
            if i in g:
                g[i] -= area*(sum(r)+e)/6
    return value,g


def angle_bound(G,p,m,d):
    """Lower cot(theta0+8 deg). Only used for hinges where theta0+8 is strictly below pi."""
    s2 = G+p*p
    U = s2+m*m-d*d
    lo,hi = 2*lo_root(s2)*abs(d),2*up_root(s2)*abs(d)
    sl,sh,cl,ch = trig(PI_HIGH*2/45)
    N = min(U*cl,U*ch)-hi*sh
    Dlo,Dhi = min(U*sl,U*sh)+lo*cl,max(U*sl,U*sh)+hi*ch
    need(Dlo>0)
    return F(floor((N/(Dhi if N>=0 else Dlo))*S),S)


def hinge_terms(job,k):
    ids = job.edges[k,2:].tolist()
    data = [tuple(F(float(q)) for q in job.mm[i]) for i in ids]
    u,v = data[:2]
    dx,dy = v[0]-u[0],v[1]-u[1]
    G = dx*dx+dy*dy
    need(G>0)
    terms = []
    for x,y,_ in data[2:]:
        w = (x-u[0])*dx+(y-u[1])*dy
        across = (y-u[1])*dx-(x-u[0])*dy
        need(across!=0)
        terms.append((w,across))

    def heights(x):
        z = [h[2]+job.sign*x.get(i,0) for h,i in zip(data,ids)]
        p = z[1]-z[0]
        b,c = ((G*(q-z[0])-w*p)/across for q,(w,across) in zip(z[2:],terms))
        return p,(b+c)/2,(b-c)/2
    return ids,G,heights


def relaxation(job,k,sig,coefs,box,focus):
    """Bound row*x by a convex majorant maximized on at most 16 endpoint choices."""
    ids,G,get = hinge_terms(job,k)
    cols = [i for i in ids if i in box]
    need(set(coefs)<=set(cols))
    p0,_,_ = get(focus)
    s0 = up_root(G+p0*p0)
    c = angle_bound(G,*get({}))
    possible = []
    for values in product(*[(0,box[i]) for i in cols]):
        x = dict(zip(cols,values))
        p,m,d = get(x)
        r2 = G+p*p
        T = up_root((1+c*c)*r2+m*m)
        s = (G+p*p0)/s0 if c>=0 else up_root(r2)
        possible.append(T-c*s-sig*d+sum(a*x[i] for i,a in coefs.items()))
    return F(ceil(max(possible)*S),S)


def generate_dual(job,at,key):
    """Seek useful multipliers only. Dropping budgets relaxes the problem."""
    x = job.motion(key)[job.free]
    n = len(x)
    h,c = job.quadratic()
    mat,b,labels = cones.cone(job, job.motion(at)[job.free])
    area = float(job.areas.sum())
    try:
        _,y = cones.optimize(mat,b,np.zeros(n),job.hi,(h@x+c)*area*100.)
    except (ArithmeticError,ValueError):
        return []
    indices = np.flatnonzero(y>1e-8)
    return [dict(k=int(labels[j][0]),sig=int(labels[j][1]),multiplier=float(y[j]/100.),
                 coefficients={str(job.free[v]):float(mat[j,v]) for v in np.flatnonzero(mat[j])})
            for j in indices]


def bounds(job,key,dual,uniform_upper):
    """Valid even for an arbitrary list of otherwise well-formed nonnegative prices."""
    areas,A = exact_mass(job)
    target = exact_targets(job)
    need(min(target.values())>=0)
    box = {int(j):target[int(j)] for j in job.free}
    upper = F(uniform_upper)
    need(F(0)<=upper<=1)
    val_free,_ = normal_cost(areas,target,box)
    val_scalar,_ = normal_cost(areas,target,{i:upper*x for i,x in box.items()})
    x = {int(v):F(float(dx)) for v,dx in enumerate(job.motion(key)) if v in box}
    initial,g = normal_cost(areas,target,x)
    correction = {i:-v for i,v in g.items()}
    total = F(0)
    for e in dual:
        k,sig,y = e["k"],e["sig"],F(e["multiplier"])
        need(0<=k<len(job.edges) and sig in (-1,1) and y>=0)
        a = {int(i):F(v) for i,v in e["coefficients"].items()}
        limit = relaxation(job,k,sig,a,box,x)
        total += limit*y
        for i,coef in a.items():
            correction[i] -= coef*y
    remainder = sum(max(F(0),c)*box[v] for v,c in correction.items())
    bound = initial-sum(v*x[i] for i,v in g.items())-total-remainder
    best = max(bound,val_free)
    need(best <= initial+F(1,10**12),"incorrect certificate")
    return dict(dual_terms=len(dual),nominal_scalar_path_rms_lower_mm=down(lo_root(val_scalar/A)),
                fixed_only_rms_lower_mm=down(lo_root(val_free/A)),
                physical_rms_lower_mm=down(lo_root(best/A)),dual_unbalanced_mm4=up(remainder),
                ignored="total, peak, orientation, pointwise progress vs A, later visibility, key storage")


def certify(job,a,key,uniform):
    u = uniform.get("rational","1")
    dual = generate_dual(job,a,key) if len(job.free) else []
    return bounds(job,key,dual,u),dual
