"""Integer/rational audit on a stored depth key, independent of the optimization rows.

Supported evaluation models: r=round32(key-z), z(w)=round32(z+w*r)
with or without an extra binary32 rounding of w*r. w in [0,1], nearest-even,
finite, no overflow, gradual underflow. The input w is the represented weight.
"""
from fractions import Fraction as F
from math import isqrt
import numpy as np

from paths import need
from stroke import evaluate

DISTANCE = 10**12
TRIG = 10**20
SQ = 2**72
PI_LOW = F(3141592653589793,10**15)
PI_HIGH = F(3141592653589794,10**15)


def floor(q):
    return q.numerator//q.denominator


def ceil(q):
    return -floor(-q)


def trig(x):
    """Outward sine/cosine numerators with fixed denominator TRIG, x in [0,.14]."""
    need(0<=x<=F(14,100))
    s = x-x**3/6+x**5/120-x**7/5040+x**9/362880
    c = 1-x**2/2+x**4/24-x**6/720+x**8/40320
    return (floor(TRIG*(s-x**11/39916800)),ceil(TRIG*s),
            floor(TRIG*(c-x**10/3628800)),ceil(TRIG*c))


def chord_vectors(xyz,tri):
    """Unnormalised oriented normal. All operations below on Python integers."""
    a,b,c = (xyz[i] for i in tri)
    x,y,z = [v-u for u,v in zip(a,b)]
    p,q,r = [v-u for u,v in zip(a,c)]
    return y*r-z*q,z*p-x*r,x*q-y*p


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def twice(a,b):
    """Degree 2 Bernstein coefficients of 2*(n_a(t) dot n_b(t))."""
    return [2*dot(a[0],b[0]),dot(a[0],b[1])+dot(a[1],b[0]),2*dot(a[1],b[1])]


def prod(a,b):
    # Six times Bernstein product. Both inputs already have scale 2.
    i,j,k = a
    r,s,t = b
    return [6*i*r,3*(i*s+j*r),i*t+4*j*s+k*r,3*(j*t+k*s),6*k*t]


def half(coeff):
    """Two exact midpoint subdivisions with a shared positive scale in each vector."""
    m = 1<<(len(coeff)-1)
    a,b = [],[]
    while coeff:
        a.append(coeff[0]*m)
        b.append(coeff[-1]*m)
        coeff = [x+y for x,y in zip(coeff[1:],coeff[:-1])]
        m //= 2
    return a,b[::-1]


def signs(dot_poly,squared,acute,depth=14):
    # Require d>=0 AND P>=0 for nonnegative threshold, d>=0 OR P<=0 for negative.
    if ((min(dot_poly)>=0 and min(squared)>=0) if acute else (min(dot_poly)>=0 or max(squared)<=0)):
        return True
    if not depth:
        return False
    for i in (0,-1):
        if (dot_poly[i]<0 or squared[i]<0) if acute else (dot_poly[i]<0 and squared[i]>0):
            return False
    l,r = half(dot_poly)
    u,v = half(squared)
    return signs(l,u,acute,depth-1) and signs(r,v,acute,depth-1)


def integer_vertices(xyz,ends,indices):
    raw = {int(i):[float(x).as_integer_ratio() for x in (*xyz[i],ends[i])] for i in indices}
    scale = max(d for nums in raw.values() for v,d in nums)
    flat = {i:tuple(a*(scale//d) for a,d in v) for i,v in raw.items()}
    return scale,{k:v[:3] for k,v in flat.items()},{k:(v[0],v[1],v[3]) for k,v in flat.items()}


def normal_error(vertices,tri,base_normal,errors):
    # The derivative norm of g -> (-g,1)/sqrt(1+g.g) is at most one.
    # Integrating along the slope segment bounds the spherical angle in radians.
    value = F(0)
    for j,i in enumerate(tri):
        a,b = vertices[tri[j-2]],vertices[tri[j-1]]
        value += errors[i]*(abs(b[0]-a[0])+abs(b[1]-a[1]))
    return ceil(value*DISTANCE/base_normal[2])


def bounding_cosines(a,b,angle,upper):
    """c/(SQ*TRIG*sqrt(w)) bounds cos(theta0+angle), for the stated side."""
    aa,bb,d0 = dot(a,a),dot(b,b),dot(a,b)
    w = aa*bb
    sin_lo,sin_hi,cos_lo,cos_hi = trig(angle)
    # Check theta0+angle < pi via a conservative condition cos(theta0)>-.99.
    # For these graphs the facing gate in both views actually gives >-.955.
    need(d0>=0 or 10000*d0*d0<9801*w, "obtuse angle outside supported cone")
    cr = isqrt((w-d0*d0)*SQ*SQ)
    if upper:
        c = d0*(cos_hi if d0>=0 else cos_lo)*SQ-cr*sin_lo
    else:
        c = d0*(cos_lo if d0>=0 else cos_hi)*SQ-(cr+1)*sin_hi
    return w,c


def check_edge(a,b,error):
    slack = PI_LOW*2/45-F(error,DISTANCE)
    if slack<=0:
        return False
    w,c = bounding_cosines(a[0],b[0],slack,True)
    aa,bb,d = twice(a,a),twice(b,b),twice(a,b)
    poly = [w*(TRIG*SQ)**2*p-c*c*q for p,q in zip(prod(d,d),prod(aa,bb))]
    return signs(d,poly,c>=0)


def proof(job,key):
    need(np.asarray(key).dtype==np.float32 and np.isfinite(key).all())
    changed = job.xyz[:,2]!=key
    need((key[job.locked]==job.xyz[job.locked,2]).all() and
         (evaluate(job.xyz[:,2],key)[job.locked]==job.xyz[job.locked,2]).all())
    for z in (key.astype(float),evaluate(job.xyz[:,2],key)):
        need(np.all(job.sign*(z-job.xyz[:,2])>=0.) and
             np.all((z-job.target[:,2])[changed]*job.sign<=0.),"change outside target interval")
    if not np.any(changed):
        return dict(ok=True,hinges=0,active=0,max_rounding_nrad=0.)
    need(np.max(abs(job.xyz))<1. and np.max(abs(key))<1.)
    used = np.unique(job.patch)
    den,start,end = integer_vertices(job.xyz,key,used)
    u = F(1,2**24)
    errs = {int(i): 4*u*abs(end[i][2]-start[i][2])+2*u*abs(start[i][2])+F(8*den,2**149)
            if changed[i] else F(0) for i in used}
    records = {}
    max_budget = 0
    moving = set(np.flatnonzero(changed[job.tri].any(axis=1)))
    need(moving<=set(job.support) and not moving.intersection(job.risk))
    for face in set(job.edges[:,:2].ravel()):
        ids = job.tri[face]
        n0,n1 = chord_vectors(start,ids),chord_vectors(end,ids)
        need(n0[2]==n1[2] and n0[2]>0)
        err = normal_error(start,ids,n0,errs)
        if min(dot(n0,n0),dot(n0,n1))*DISTANCE<=max(abs(n0[0]),abs(n0[1]))*n0[2]*err:
            return dict(ok=False,reason="orientation",face=int(face))
        records[face] = (n0,n1),err
    count = 0
    for i,j,*_ in job.edges:
        if i in moving or j in moving:
            a,ea = records[i]
            b,eb = records[j]
            max_budget = max(max_budget,ea+eb)
            if not check_edge(a,b,ea+eb):
                return dict(ok=False,reason="crease_interval",edge_faces=[int(i),int(j)])
            count += 1
    return dict(ok=True,active=len(moving),hinges=count,max_rounding_nrad=max_budget/1000.)


def violates(w,c,u,v):
    d = dot(u,v)
    q = d**2*w*(TRIG*SQ)**2-c**2*dot(u,u)*dot(v,v)
    return (d<0 or q<0) if c>=0 else (d<0 and q>0)


def uniform_limit(job,step):
    """First proved inadmissible scalar witness. Applies to a continuous linear ramp only."""
    if step==64:
        return dict(fraction_upper=1.,reason="full")
    from stroke import normals
    q = np.flatnonzero(~job.locked)
    _,start,target = integer_vertices(job.xyz,job.target[:,2],np.unique(job.patch))
    target = {i:(start[i] if job.locked[i] else val) for i,val in target.items()}

    def inspect(s):
        desired = job.mm.copy()
        desired[q,2] += job.hi*job.sign*float(s)
        bend = job.bends(normals(desired,job.tri))-job.old_bend
        k = int(np.argmax(bend))
        i,j = job.edges[k,:2]
        u,v = [chord_vectors(start,job.tri[t]) for t in (i,j)]
        w,c = bounding_cosines(u,v,PI_HIGH*2/45,False)
        y = {vid:tuple(start[vid][d]*(s.denominator-s.numerator)+target[vid][d]*s.numerator
             for d in range(3)) for vid in set(job.tri[i])|set(job.tri[j])}
        p,r = [chord_vectors(y,job.tri[t]) for t in (i,j)]
        return [int(i),int(j)] if violates(w,c,p,r) else None

    lo,hi = F(step,64),F(1)
    face = inspect(hi)
    if not face:
        return dict(fraction_upper=1.,reason="no_violation_proved")
    for _ in range(20):
        t = (lo+hi)/2
        pair = inspect(t)
        if pair:
            hi,face = t,pair
        else:
            lo = t
    return dict(fraction_upper=float(hi),rational=str(hi),reason="strict_crease_violation",
                pair=face)
