"""Independent research adapter for the measured material vertices.

A viewer cannot issue a registration by asserting a flag. The external
assumption tested here is a witnessed production history. This module
operates on numerical research cases only and has no editor entry point.
"""
from fractions import Fraction as F
from functools import lru_cache
import math, struct
import numpy as np
import readout as rd
from patch import must


# Millimetres. One epsilon = 1/8000 mm. The large ticks preserve native bits.
U=8000*(1<<64)
ETA=U//8000
K=rd.grid(4)
LOCAL=rd.grid(8)
IN=rd.CENTRE
RING=rd.OUTER


def tick(m):
    p,q=float(m).as_integer_ratio()
    z,r=divmod(p*1000*U,q)
    must(not r,'f32 ordinate outside storage scale')
    return z


def f32(m):
    return struct.unpack('<f',struct.pack('<f',float(m)))[0]


def encode(t):
    return tick(f32(t/(U*1000)))


def integral(x):
    return -((-x.numerator)//x.denominator)


def projected(xyz):
    # Right handed. +height is toward the frontal camera (-Y in Blender).
    return (tick(xyz[0]),tick(xyz[2]),-tick(xyz[1]))


def native(v):
    return [f32(c/(1000*U))for c in (v[0],-v[2],v[1])]


def moment(p):
    a,b=p
    return [a**i*b**j for i in range(4) for j in range(4)]


def gram_inverse(A):
    # SPD. Exact integer Gauss-Jordan, no fitting coefficients supplied by assets.
    n=len(A)
    mat=A.copy()
    Y=np.eye(n,dtype=object)
    old=1
    for i in range(n):
        col=mat[:,i]
        pivot=col[i]
        must(pivot>0,'rank')
        sub=np.arange(n)!=i
        Y[sub]=(pivot*Y[sub]-np.outer(col[sub],Y[i]))//old
        mat[sub]=(pivot*mat[sub]-np.outer(col[sub],mat[i]))//old
        old=pivot
    gcd=math.gcd(*Y.flat)
    X,d=Y//gcd,old//gcd
    must((A@X==np.eye(n,dtype=object)*d).all())
    return X,d


@lru_cache(256)
def projector(points):
    a=np.array(list(map(moment,points)),dtype=object)
    inv,d=gram_inverse(a.T@a)
    # X z / d is a polynomial. row_i is the residual operator of the i-th sample.
    X=inv@a.T
    R=a@X-np.eye(len(points),dtype=object)*d
    norms=abs(R).sum(axis=1)
    return X,d,R,norms


def least_squares(points,values,eps=ETA):
    """All relations use only the supplied points.

    A residual larger than ||row||_1*eps rules the model out. A maximum
    error <= eps is a positive witness. Neither implication is reversed.
    """
    X,d,res,norm=projector(points)
    z=np.array(values,dtype=object)
    errors=abs(res@z)
    return bool((errors<=eps*norm).all()),bool(max(errors)<=eps*d),X,d,z,max(errors)


def enclose(ring,extra,out,eta=ETA):
    # Conditional interior estimates from the one-probe theorem. To handle the
    # incident normals, also include the full range of possible original heights
    # on a physically damaged outer strip. This never reads that strip as truth.
    if not out.ranges:
        return None,'empty'
    data=ring|extra
    ok=[]
    plausible=[]
    bands={}
    for k in out.considered:
        kept=tuple(p for p in RING if p not in rd.FAULTS[k])+tuple(sorted(extra))
        allowed,fitted,X,d,z,_=least_squares(kept,[data[p]for p in kept],eta)
        if not allowed:
            continue
        plausible.append(k)
        if fitted:
            ok.append(k)
        for p in RING:
            if p not in rd.FAULTS[k]:
                a=b=ring[p]
            else:
                w=moment(p)@X
                err=eta*(d+sum(map(abs,w)))
                value=w@z
                a,b=(value-err)//d,-((-(value+err))//d)
            if p in bands:
                l,r=bands[p]
                a,b=min(l,a),max(r,b)
            bands[p]=(a,b)
    if not ok:
        return None,'no_witness'
    for p,(lo,hi)in out.ranges.items():
        bands[p]=(math.floor(lo),math.ceil(hi))
    return bands,dict(possible=plausible,witness=ok)


def estimate(ring,ask,policy='adaptive',eta=ETA):
    extra={}
    def fetch(site):
        must(site not in extra)
        reply=ask(site)
        extra[site]=reply
        return reply
    out=rd.recover(ring,eta,fetch,policy)
    result,reason=enclose(ring,extra,out,eta)
    return result,reason,out


def covered(coordinates,limits):
    return all(lo<=coordinates[k][2]<=hi for k,(lo,hi)in limits.items())


def formal_patch(cloud):
    """Evaluator only. An explicit polynomial fitting all 289 clean positions."""
    printed=[]
    for j in (0,1,2):
        allowed,fitted,X,d,z,err=least_squares(tuple(LOCAL),[cloud[p][j]for p in LOCAL])
        printed.append(dict(allowed=allowed,fits=fitted,max_mm=err/d/U))
    return printed
