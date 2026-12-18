"""Post-lock development. Reuse the frozen numerical planner and change just
its test for the fold swept by two ideal affine unnormalized face normals.
No application, mutable module state, or file input.
"""
import math
from types import FunctionType,SimpleNamespace
import stroke as s
import plan as a

COS_HI=990268068741571
COS_LO=990268068741570
SIN_LO=139173100960065


def subdivide(coeff):
    left,right=[],[]
    while coeff:
        mult=1<<(len(coeff)-1)
        left.append(mult*coeff[0])
        right.append(mult*coeff[-1])
        coeff=[x+y for x,y in zip(coeff,coeff[1:])]
    return left,right[::-1]


def either(d,m,remaining):
    # d >= 0 OR m <= 0. May use different proofs on the two halves.
    if min(d)>=0 or max(m)<=0:
        return True
    if remaining<=0 or any(d[j]<0 and m[j]>0 for j in (0,-1)):
        return False
    return all(either(x,y,remaining-1)for x,y in zip(subdivide(d),subdivide(m)))


def bound(dot,q):
    # cos(theta+8 deg)=(dot*cos(8)-sqrt(q-dot^2)*sin(8))/sqrt(q).
    # For theta+8 > pi this still gives a sufficient bound.
    gap=q-dot*dot
    if gap<0 or q<=0:
        raise ArithmeticError('normal')
    # Scaling is necessary also for the small analytic test vectors.
    k=10**24
    top=dot*k*(COS_HI if dot>=0 else COS_LO)-math.isqrt(gap*k*k)*SIN_LO
    r=math.isqrt(q*k*k)
    return top,10**15*(r+(1 if top<0 else 0))


def complete(a,b,c,d):
    dot=s.dot(a,b)
    num,den=bound(dot,s.dot(a,a)*s.dot(b,b))
    da,db=s.diff(c,a),s.diff(d,b)
    # Mesh normal lines have a common strictly positive last coordinate.
    if min(a[2],b[2],c[2],d[2])<=0:
        return False
    z=s.poly(a,da,b,db)
    x,y,w=z
    D=[2*x,2*x+y,2*(x+y+w)]
    if min(D)>=0 and num<=0:
        return True
    m=s.product(s.poly(a,da,a,da),s.poly(b,db,b,db))
    h,i,j,l,r=[e*den**2-f*num**2 for e,f in zip(s.product(z,z),m)]
    F=[12*h,12*h+3*i,12*h+6*i+2*j,12*h+9*i+6*j+3*l,12*(h+i+j+l+r)]
    if num<=0:
        return either(D,F,14)
    return s.bernstein(D) and s.bernstein(F)


def bind(function,**imports):
    """Same code object and defaults, with explicit local dependencies."""
    return FunctionType(function.__code__,dict(function.__globals__,**imports),
                        function.__name__,function.__defaults__,function.__closure__)


def using(fold,cone=s.cosine_ok):
    ops=SimpleNamespace(**{k:getattr(s,k)for k in dir(s)if not k.startswith('_')})
    ops.fold_path=fold
    ops.cosine_ok=cone
    ops.solve=bind(s.solve,fold_path=fold,cosine_ok=cone)
    return bind(a.plan,s=ops,proposal=bind(a.proposal,s=ops))


certify=using(complete)
