"""Outer polygons for robust angle constraints in the 2D edge-difference plane.

All half-planes are necessary, not acceptance tests. Only rational points.
Spherical caps give ellipses through the origin. Tangencies may be generated
heuristically as long as the full exact tangent inequality is regenerated.
"""
from math import gcd
from paths import need

ZERO=(0,0,1)


def clean(x,y,d):
    need(d!=0)
    g=gcd(x,y,d)
    if d<0:
        g=-g
    return x//g,y//g,d//g


def distinct(p):
    return list(dict.fromkeys(p))


def clip(poly,l,k,c):
    need(c>=0 and poly)
    out=[]
    a=poly[-1]
    u=l*a[0]+k*a[1]-c*a[2]
    for b in poly:
        v=l*b[0]+k*b[1]-c*b[2]
        if (u<0<v)or(v<0<u):
            out.append(clean(*(v*i-u*j for i,j in zip(a,b))))
        if v<=0:
            out.append(b)
        u,a=v,b
    need(out)
    return distinct(out)


def orientation(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def hull(points):
    # Round outwards. Each rational vertex is in the hull of the four
    # lattice vertices of its surrounding grid box, including ties.
    cloud={(a,b)for x,y,d in points for a in (x//d,-((-x)//d))
                                for b in (y//d,-((-y)//d))}
    cloud.add((0,0))
    order=sorted(cloud)
    if len(order)<=2:
        return order
    def chain(seq):
        half=[]
        for p in seq:
            while len(half)>=2 and orientation(half[-2],half[-1],p)<=0:
                half.pop()
            half.append(p)
        return half[:-1]
    return chain(order)+chain(reversed(order))


def axis_ellipse(g,u,v):
    a,b,c,x,y,det=g
    need(a>0 and c>0 and det==a*c-b*b>0)
    # Linearization of d^T A d - 2 b^T d <= 0 at any (u,v).
    m=a*u+b*v
    n=c*v+b*u
    return 2*(m-x),2*(n-y),u*m+v*n


def polygon(cap,curves,unit,rounds=6):
    a,b,c=cap
    p=distinct([(-a,-a,1),(b,-a,1),(b,c,1),(-a,c,1)])
    p=clip(p,-1,1,c)
    p=clip(p,1,-1,b)
    for g in curves:
        p=clip(p,*axis_ellipse(g,0,0))
    if p==[ZERO]:
        return [(0,0)]
    # Also cut at rounded violating vertices. An incomplete refinement
    # still contains every point of the intended domain.
    marked=set()
    for r in range(rounds):
        lines={}
        for u,v,w in p:
            if not (u or v):
                continue
            i=(2*u+w)//(2*w)
            j=(2*v+w)//(2*w)
            best=None
            for g in curves:
                d,e,f=axis_ellipse(g,i,j)
                excess=d*u+e*v-f*w
                if excess<=0:
                    continue
                key=excess/(abs(d)+abs(e))/w
                if key<unit*1.e-7:
                    continue
                if best is None or best[0]<key:
                    best=key,(d,e,f)
            if best is not None:
                lines[best[1]]=best[0]
        if not lines:
            break
        for item in sorted(lines,key=lambda key:-lines[key]):
            if item not in marked:
                p=clip(p,*item)
                marked.add(item)
    return hull(p)
