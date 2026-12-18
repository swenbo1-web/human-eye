"""Independent signed check by angle addition and interval Taylor expansion.
Unlike the proposal, use the unscaled initial cosine and compare tangents
of the allowed positive increment via a separate rational enclosure.
"""
import math
from fractions import Fraction as Q
import crosscheck as g
from crosscheck import demand


def taylor():
    # Machin formula and alternating Taylor bounds. Enclosures are rational.
    def atan(q,n):
        return sum(Q((-1)**j,(2*j+1)*q**(2*j+1))for j in range(n))
    th=Q(2,45)*(16*atan(5,18)-4*atan(239,7))
    high=Q(2,45)*(16*atan(5,19)-4*atan(239,6))
    def series(x,r,t):
        return sum((-1)**j*x**(2*j+r)/math.factorial(2*j+r)for j in range(t))
    sl,cl,cu=series(th,1,10),series(high,0,10),series(th,0,11)
    demand(10**15*sl>139173100960065 and 10**15*cl>990268068741570 and
           10**15*cu<990268068741571)
    demand(sl/cu>Q(140540834702391,10**15))


taylor()


def cone(v,w,q):
    # Is cos(w,q)>=cos(v,q)? The derivative test also covers the path
    # from v to w when the starting angle is obtuse.
    U,W=g.norm(v),g.norm(w)
    before,after=g.dot(v,q),g.dot(w,q)
    if before>=0:
        demand(after>=0 and after*after*U>=before*before*W,'positive angle')
    else:
        demand(after>=0 or after*after*U<=before*before*W,'negative angle')
        demand(after*U>=before*g.dot(v,w),'initial derivative')


def evaluate(c,d,y):
    # Half-open issues are avoided by covering the full two closed halves.
    # On [-1,1], absolute value of all nonconstant terms is at most their l1 sum.
    if c[0]>=sum(map(abs,c[1:])) or g.positive(d):
        return True
    if y==0:
        return False
    def half(poly,dir):
        n=len(poly)
        z=[0]*n
        for k in range(n-1,-1,-1):
            # Horner substitution (X+dir)/2, overall scale 2**(n-1).
            z=[a*dir+b for a,b in zip(z,[0]+z[:-1])]
            z[0]+=poly[k]<<(n-1-k)
        return z
    return all(evaluate(half(c,r),half(d,r),y-1)for r in [-1,1])


def sweep(a,b,c,d):
    demand(min(p[2]for p in [a,b,c,d])>0)
    # cos(alpha+8)= (dot - sqrt(M-dot^2) * T)/sqrt(M*(1+T^2)).
    # Use lower bound on T = tan 8. If alpha+8 crosses pi the constraint
    # is automatic. Here we still impose the tighter of the two sine branches.
    k=g.dot(a,b)
    q=g.norm(a)*g.norm(b)
    h=10**31
    root=math.isqrt((q-k*k)*h*h)
    base=10**15
    t=140540834702391
    high=k*h*base-root*t
    low=math.isqrt(q*h*h*(base**2+t**2))+(1 if high<0 else 0)
    if k<0 and root*base<(-k)*h*t-2*base:
        # pi-alpha < atan(t/base) < 8 degrees.
        return
    R=[(i+j,j-i)for i,j in zip(a,c)]
    S=[(i+j,j-i)for i,j in zip(b,d)]
    N=g.product_poly(R,S)
    M=g.times(g.product_poly(R,R),g.product_poly(S,S))
    result=[x*low**2-y*high**2 for x,y in zip(g.times(N,N),M)]
    if high>0:
        demand(g.positive(N)and g.positive(result),'acute path')
    else:
        demand(evaluate(N,[-z for z in result],16),'signed path')


def independent():
    # Retain the exact same area and dose checks with our signed-angle proof.
    from types import FunctionType
    return FunctionType(g.action.__code__,dict(g.action.__globals__,path=sweep,angular=cone))


verify=independent()
