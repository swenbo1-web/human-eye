"""Continuous obstruction to *any* uniform scaling of an old key.

The allowed envelope even includes adversarial, independent Z rounding
of each displaced vertex. Height codes, geometric threshold, and the set
of possible lights are unchanged. Neither the midpoint evaluations nor
the high-precision render alone are evidence of an interval sign.
"""
from fractions import Fraction as F
from math import isqrt,lcm
from paths import need
import mixed_bounds as mb
import numpy as np

S=10**12
CUT=F(11,20)
EPS=F(1,100000)   # millimetres


def ceildiv(a,b):
    return -((-a)//b)


def sqrtup(x):
    return isqrt(x.numerator*S*S//x.denominator)+1


def square(p):
    return sum(x*x for x in p)


def startup(row):
    # In the area-weighted triangular RMS seminorm the improvement is
    # at most the norm of the displacement. The nominal target belongs
    # to the box. Include the worst independent height approximation.
    _,_,j,_,y,c,_,_=row
    source=j.xyz
    den=lcm(*(float(w).as_integer_ratio()[1]for a in (source,y,c)for w in a.ravel()))
    ids=set(j.patch.ravel().tolist())
    x,v,t=(mb.mesh(a,ids,den)for a in (source,y,c))
    mass=length=0
    for tri in j.patch.tolist():
        a=isqrt(square(mb.graph(t,tri)))
        height=[1000*(v[i][-1]-x[i][-1])for i in tri]
        mass+=(a+1)*(sum(height)**2+square(height))
        length+=a
    norm=F(mass,length*12*den**2)
    score=sqrtup(norm*CUT**2)+int(EPS*S)
    need(score<21*10**9)
    return score


def error(row,edges,unit):
    # The signed slope is affine in heights. Unit normalization on
    # vectors (s_x,s_y,1) is 1-Lipschitz. Clamping preserves the bound.
    _,_,j,_,y,_,_,_=row
    tri=[t for t in j.patch.tolist()if any(j.xyz[i,2]!=y[i,2]for i in t)]
    g=mb.mesh(j.xyz,set(p for t in tri for p in t),unit)
    varying=storage=F()
    for (a,b,c),(o,n,t)in zip(tri,edges,strict=True):
        den=o[2]
        constant=F(10**6,2*unit**2*den)
        varying+=square([i-j for i,j in zip(o,n)])*constant
        # Each coefficient of the height perturbation is the opposite
        # projected edge rotated by ninety degrees. Apply Cauchy in R^3.
        grad=sum(square([g[i][p]-g[k][p]for p in range(2)])
                  for i,k in ((a,b),(b,c),(c,a)))
        storage+=constant*3*grad*EPS**2*unit**2/10**6
    return sqrtup(varying*19),sqrtup(storage*19)


def compare(row,record,lo=CUT,limit=4096):
    edges,unit=mb.edges(row,record['flags'],False)
    lights=record['lights']
    original=mb.interval(edges,unit,lights,3)
    need(len(lights)>=2)
    before=isqrt(original['before'][1]*S)+1
    speed,rounding=error(row,edges,unit)
    todo=[(lo,F(1),0)]
    gap=None
    depth=closed=visits=0
    while todo:
        a,b,k=todo.pop()
        visits+=1
        need(visits<=limit,'continuous bound incomplete')
        mid=(a+b)/2
        width=mid-a
        d,r=mid.denominator,mid.numerator
        total=0
        # Compute only the residual norm at the middle. The perturbed
        # normals are independently perturbed by the full interval budget.
        for x,y,t in edges:
            n=tuple(i*(d-r)+j*r for i,j in zip(x,y))
            total+=x[2]*mb.square(mb.score(n,lights),mb.score(t,lights))[0]
        z=2*(sum(p[2]for p in lights)*mb.RAD*unit)**2
        residual=isqrt(total*10**6*S**2//z)
        err=ceildiv(width.numerator*speed,width.denominator)+rounding
        margin=residual-err-before
        if margin<=0:
            todo.extend(((a,mid,k+1),(mid,b,k+1)))
        else:
            closed+=1
            depth=max(depth,k)
            gap=margin if gap is None else min(margin,gap)
    need(2*closed==visits+1 and gap>0)
    return dict(light_bound_before=before,velocity=speed,noise=rounding,intervals=closed,
                depth=depth,residual_advantage_before=gap)


def run(row,witness):
    return dict(low_endpoint_limit=startup(row),high=compare(row,witness))
