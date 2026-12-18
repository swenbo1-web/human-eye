"""Motion of an actual quad. Coordinates are (X,Z,-Y) in exact native
ticks. cell order is the stored mesh loop rotation. No surface fitting.
"""
from fractions import Fraction as R
from math import isqrt,sqrt
from crosscheck import MM,dot,norm,normal,demand

SCALE=1000*MM
SUB={k:(SCALE**k+(1<<126)-1)>>126 for k in (1,2,4)}


def turn(u,v):
    return u[0]*v[1]-u[1]*v[0]


def diff(u,v):
    return tuple(a-b for a,b in zip(u,v))


def shape(q):
    a,b,c,d=q
    e=diff(c,a)
    w=diff(d,b)
    v=diff(b,a)
    den=turn(e,w)
    t=R(turn(v,w),den)
    u=R(turn(v,e),den)
    demand(0<t<1 and 0<u<1)
    return t,u


def patch(q):
    a,b,c,d=q
    t,u=shape(q)
    return ((1-t)*a[2]+t*c[2],(1-u)*b[2]+u*d[2])


def delta_squared(q):
    # Harmonic mean squared of the two perpendicular distances to AC.
    a,b,c,d=q
    e=diff(c,a)
    m,n=abs(turn(e,diff(b,a))),abs(turn(e,diff(d,a)))
    return R(4*m*m*n*n,(m+n)**2*norm(e[:2]))


def jump(before,after,i,j):
    demand(i!=j and all(v[:2]==w[:2]for v,w in zip(before,after)))
    f=before if i else after
    u,v=pair(f)
    demand(dot(u,v)<0)
    l,h=pair(after if i else before)
    demand(dot(l,h)>=0)
    floor=delta_squared(f)
    left=abs(patch(f)[0]-patch(f)[1])
    demand(left**2>floor)
    shift=max(abs(a[2]-b[2])for a,b in zip(before,after))
    centre=abs(patch(before)[i]-patch(after)[j])
    demand(centre>=left-shift and (centre+shift)**2>floor and centre>shift)
    # Exact area integral across a common four-triangle refinement.
    squared=overlay(before,i,after,j)
    return dict(native_mm=float(centre/MM),vertex_mm=shift/MM,min_ideal_mm=sqrt(floor)/MM,
                at_negative_mm=float(left/MM),rms_jump_mm=sqrt(squared)/MM)


def pair(q):
    return normal((0,1,2),q),normal((0,2,3),q)


def area(q):
    return sum(turn(a,b)for a,b in zip(q,q[1:]+q[:1]))


def overlay(q,i,w,j):
    """Mean-square height difference even when triangulation changes."""
    t,u=shape(q)
    common=[R(x)+t*(y-x)for x,y in zip(q[0],q[2])]
    values=[x[2]-y[2]for x,y in zip(q,w)]
    centre=patch(q)[i]-patch(w)[j]
    squares=0
    total=0
    for k in range(4):
        e=turn(diff(q[k-1],common),diff(q[k],common))
        demand(e>0)
        d=[values[k-1],values[k],centre]
        squares+=e*(norm(d)+sum(d)**2)
        total+=e
    demand(total==area(q))
    return squares/(total*12)


def rounded(m,order):
    # Absolute error in units of SCALE**order, for nonoverflowing operations.
    # Use 2^-23 (twice binary32 unit roundoff) plus one smallest normal.
    demand(m>=0 and m<64*SCALE**order)
    return ((m+(1<<23)-1)>>23)+SUB[order]


def influence(x,y):
    if x==y:
        return 0
    d=abs(y-x)
    e=rounded(d,1)
    e+=rounded(d+e,1)
    return e+rounded(max(abs(x),abs(y))+e,1)


def prod(x,y,k):
    u,r=x
    v,s=y
    m=u*v
    e=u*s+v*r+r*s
    return m,e+rounded(m+e,k)


def add(a,b,k):
    u,x=a
    v,y=b
    m=u+v
    return m,x+y+rounded(m+x+y,k)


def wedge(a,b):
    return [add(prod(a[(i+1)%3],b[(i+2)%3],2),
                prod(a[(i+2)%3],b[(i+1)%3],2),2)for i in range(3)]


def step_bound(start,end):
    def side(i):
        out=[]
        for k in range(3):
            a,b=start[i][k],start[0][k]
            c,d=end[i][k],end[0][k]
            m=max(abs(a-b),abs(c-d))
            e=influence(a,c)+influence(b,d)
            out.append((m,e+rounded(m+e,1)))
        return out
    r=side(2)
    left,right=wedge(side(1),r),wedge(r,side(3))
    terms=[prod(x,y,4)for x,y in zip(left,right)]
    whole=sum(m for m,e in terms)
    e=sum(e for m,e in terms)
    for _ in range(2):
        e+=rounded(whole+e,4)
    return e


def minpoly(x,y,z):
    # Bernstein endpoints x,z, twice cross coefficient y.
    a=x-y+z
    b=y-2*x
    if a>0 and -2*a<b<0:
        return R(4*a*x-b*b,4*a)
    return R(min(x,z))


def certify(start,end):
    demand(all(q[:2]==w[:2]for q,w in zip(start,end)))
    a,b=pair(start)
    c,d=pair(end)
    k=dot(a,b)
    mid=dot(a,d)+dot(b,c)
    h=dot(c,d)
    sign=1 if k>=0 else -1
    margin=minpoly(sign*k,sign*mid,sign*h)
    noise=step_bound(start,end)
    if margin>noise:
        reason='constant'
    elif sign*h<0 and min(abs(k),abs(h))>noise:
        reason='forced'
    elif margin< -noise:
        reason='crossing'
    else:
        reason='indeterminate'
    return reason,int(k<0),float(margin/noise)
