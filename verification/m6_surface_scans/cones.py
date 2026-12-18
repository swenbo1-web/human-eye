"""Physical crease constraints on a depth graph.

A QP returns a proposal only. Separate code re-evaluates the actual stored
trajectory and gives an outward certificate without trusting optimality.
"""
from pathlib import Path
import itertools
import math
import sys
import numpy as np

from paths import need,pin
from stroke import THETA,encode,admissible

MODES = ("B","E","old_jump")
MARGIN_DEG = .003
INSTALL = {
    "highspy/highs.py":"8152cd809d54071cf9e780a1139f871d4eff2dc74f36724fe61bcb4c16a01e96",
    "highspy/__init__.py":"40f2917d65fe652bbe957f67a29ea6fd35d8fd4b69bfee30de2883fe24ab4b8c",
    "highspy/_core.cp312-win_amd64.pyd":"c5c3c1ab326740bc7d52354f649103f661a0f3e0a33275174aa09e9b159d63c6"
}


def runtime(root):
    for name,stamp in INSTALL.items():
        need(pin(root/name)["sha256"]==stamp,"different solver")
    sys.path.append(str(root))
    import highspy
    need(Path(highspy.__file__).resolve().parent==root/"highspy" and highspy.Highs().version()=="1.14.0")
    return highspy


def transform(xy):
    """p = delta Z across the common edge, b and c in the perpendicular direction.
    m = (b+c)/2 and d = (b-c)/2. No normalization by projected edge length.
    """
    u,v,i,j = xy
    e = v-u
    g = float(e@e)
    need(g>0.)
    p = np.array([-1.,1.,0.,0.])
    def side(w,k):
        a = w-u
        den = e[0]*a[1]-e[1]*a[0]
        need(abs(den)>1.e-13)
        t = np.zeros(4)
        t[k],t[0] = 1.,-1.
        return (g*t-(a@e)*p)/den
    b,c = side(i,2),side(j,3)
    return g,np.array([p,(b+c)*.5,(b-c)*.5])


def local(job,edge):
    verts = edge[2:]
    xyz = job.mm[verts]
    g,t = transform(xyz[:,:2])
    y = t@xyz[:,2]
    s = math.sqrt(g+y[0]**2)
    check = math.degrees(math.atan2(2*s*abs(y[2]),s*s+y[1]*y[1]-y[2]*y[2]))
    ix = job.index[verts]
    valid = ix>=0
    return g,y,t[:,valid]*job.sign,ix[valid],check


def constants(g,y,theta):
    p,m,d = y
    s = math.sqrt(g+p**2)
    c = 1/math.tan(theta)
    f = math.sqrt((1+c*c)*s*s+m*m)
    a,b = (1+c*c)*s/f-c,m/f
    return s,c,a,b


def cone(job,at,*,old=False,margin=MARGIN_DEG):
    """Global affine lower bound(s) on the allowed half jump, tight at 'at'."""
    n = len(job.free)
    mat,rhs,meta = [],[],[]
    for k,edge in enumerate(job.edges):
        g,y,D,cols,check = local(job,edge)
        need(abs(check-job.old_bend[k])<1e-8,"edge angle mismatch")
        theta = math.radians(check+THETA-margin)
        need(0<theta<math.pi)
        z = y+D@at[cols]
        s,c,a,b = constants(g,z,theta)
        if old:
            rules = [(0.,0.,math.sqrt(g)*math.tan(theta*.5))]
        elif a>=0:
            rules = [(a*z[0]/s,b,a*g/s)]
        else:
            rules = [(t,b,a*s-t*z[0]) for t in (a,-a)]
        for slope,mid,extra in rules:
            for sig in (-1,1):
                coeff = np.array([-slope,-mid,sig])
                row = np.zeros(n)
                row[cols] = coeff@D
                mat.append(row)
                rhs.append(extra-coeff@y)
                meta.append((k,sig))
    return np.array(mat),np.array(rhs),meta


def make_solver():
    import highspy as hp
    qp = hp.Highs()
    for name,value in (("output_flag",False),("threads",1),("random_seed",0),("time_limit",10.),
                       ("primal_feasibility_tolerance",1.e-9),("dual_feasibility_tolerance",1.e-9)):
        need(qp.setOptionValue(name,value)==hp.HighsStatus.kOk)
    return qp


def optimize(A,b,lower,upper,c,H=None):
    import highspy as hp
    k = make_solver()
    n = len(c)
    ok,fail = hp.HighsStatus.kOk,hp.HighsStatus.kError
    need(n and k.addCols(n,c,lower,upper,0,[],[],[])==ok)
    i,j=np.nonzero(A)
    ptr=np.r_[0,np.bincount(i,minlength=len(b)).cumsum()].astype(np.int32)
    need(k.addRows(len(b),np.full(len(b),-np.inf),b,len(j),ptr,j,A[i,j])!=fail)
    if H is not None:
        need(np.max(abs(H-H.T))<1.e-12)
        col,row = np.nonzero(np.triu(H))
        ptr = np.r_[0,np.bincount(col,minlength=n).cumsum()].astype(np.int32)
        need(k.passHessian(n,len(row),int(hp.HessianFormat.kTriangular),ptr,row,H[row,col])!=fail)
    status = k.run()
    if status!=ok or k.getModelStatus()!=hp.HighsModelStatus.kOptimal:
        raise ArithmeticError("solver "+str(k.getModelStatus()))
    ans = k.getSolution()
    p = np.asarray(ans.col_value)
    need(np.isfinite(p).all() and np.max(A@p-b)<2e-7 and np.max(p-upper)<2e-7
         and np.max(lower-p)<2e-7,"solver returned a loose point")
    return np.clip(p,lower,upper),np.maximum(0.,-np.asarray(ans.row_dual))


def limits(job,a,key):
    if key=="E":
        metrics = job.statistics(a)
        return metrics["peak_mm"],metrics["total_mm"],metrics["swept_mm3"]
    return .6,16.,None


def proposal(job,a,mode):
    """Same free vertices for every approach. Only B insists on the A progress floor."""
    need(mode in MODES)
    alpha = job.motion(a)[job.free]
    p,t,swept = limits(job,a,mode)
    if p<1.e-7 or not len(alpha):
        return a.copy(),"empty_set_or_budget"
    mat,rhs,_ = cone(job,alpha,old=mode=="old_jump")
    if mode=="old_jump" and np.any(rhs<0.):
        return None,"old_conservative_condition_excludes_start"
    low = alpha if mode=="B" else np.zeros_like(alpha)
    headroom = 2.e-7
    high = np.minimum(job.hi,p-headroom)
    if np.any(low>high):
        return None,"peak_reserve"
    extra = [np.ones(len(alpha))]
    caps = [t-headroom*len(alpha)]
    if swept is not None:
        v = job.volume_weights[job.free]
        extra.append(v)
        caps.append(swept-headroom*v.sum())
    M,c = job.quadratic()
    try:
        x,_ = optimize(np.vstack([mat,extra]),np.r_[rhs,caps],low,high,1.e4*c,1.e4*M)
    except ArithmeticError as error:
        return None,str(error)
    return encode(job,x,a if mode=="B" else None),None


def physical_caps(job,key,a,mode):
    values = job.statistics(key)
    if not admissible(values):
        return False
    p,t,budget = limits(job,a,mode)
    if mode=="B" and not np.all(job.motion(key)>=job.motion(a)):
        return False
    return values["peak_mm"]<=p and values["total_mm"]<=t and (budget is None or values["swept_mm3"]<=budget)
