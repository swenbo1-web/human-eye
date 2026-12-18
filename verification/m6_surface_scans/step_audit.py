"""A second robust test without choosing a preferred vertex or marginal slope.

Freeze the unsnapped interior height s. A linear form on the remaining
box slice is minimised at a vertex of that slice. These vertices all lie
on the 12 original edges. Along any one edge the value on either side of
the jumps is an arithmetic progression inside each binary binade.
"""
from pathlib import Path
from itertools import product
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import verify_interior as vi
import density_audit as da
from verify_interior import it,rc,tr


def breaks(a,b):
    need(a<=b and a*b>0)
    cuts=[a,b]
    u=rc.S
    sign=1 if a>0 else -1
    while u>min(abs(a),abs(b)):
        if a<u*sign<b:
            cuts.append(u*sign)
        u//=2
    cuts.sort()
    for x,y in zip(cuts,cuts[1:]):
        quantum=rc.S>>23
        while min(abs(x),abs(y))<quantum<<23:
            need(quantum%2==0)
            quantum>>=1
        need(quantum<<23<=min(abs(x),abs(y))<=max(abs(x),abs(y))<=quantum<<24)
        for d in (x,y):
            a0,r=divmod(d,quantum)
            nearest=a0+int(2*r+(a0%2)>quantum)
            yield d,quantum*nearest
        # Only strict, internal jumps; an endpoint jump also has its
        # single reachable inner limit and the endpoint value above.
        half=quantum//2
        need(2*half==quantum)
        first=x+(half-x)%quantum
        last=y-(y-half)%quantum
        for u in (first,first+quantum,last-quantum,last):
            if x<u<=y:
                yield u,u-half
            if x<=u<y:
                yield u,u+half


def verify_one(R,tri,weights,idx,data,cut=(0,0,0),div=2,details=None):
    # For positive cut t, [m-r,m+r] becomes [m-r+t*2r/div,m+r].
    # Negative t removes the top instead. Divisor chosen for exact halves.
    x0=[R.x0[i]for i in tri]
    x1=[R.x1[i]for i in tri]
    x0.append(tuple(map(rc.component,data[0][idx])))
    x1.append(tuple(map(rc.component,data[2][idx])))
    den=it.WIDTH
    limits=[]
    for i,delta in zip(tri,cut):
        c,r=R.mean[i],R.radius[i]
        need((2*r)%div==0 and abs(delta)<=div)
        unit=(2*r)//div
        limits.append((c-r+unit*max(delta,0),c+r+unit*min(delta,0)))
    axes=[]
    for side in ((0,1,3),(1,2,3),(2,0,3)):
        n=tr.chord_vectors(x0,side)
        m=tr.chord_vectors(x1,side)
        need(n[2]>0)
        if n==m:
            continue
        a,b,c=[x0[i]for i in side]
        axes.append((n,m,side[0],side[1],a[0]-c[0],a[1]-c[1],b[0]-c[0],b[1]-c[1]))
    def comparison(h,v,d):
        for n,m,i,j,x,y,u,w in axes:
            a=h[i]-v
            b=h[j]-v
            target=(y*b-w*a,u*a-x*b,n[2]*d)
            if da.cosine(n,m,target)>0:
                return False
        return True
    for h in product(*limits):
        z=sum(x*y for x,y in zip(weights,h))
        need(z%den==0)
        if not comparison(h,z//den,1):
            return False
    for k in range(3):
        for edge in product(*(x if i!=k else x[:1] for i,x in enumerate(limits))):
            z0=sum(x*y for x,y in zip(weights,edge))
            step=weights[k]
            z1=z0+step*(limits[k][1]-limits[k][0])
            need(z0%den==z1%den==0)
            for a,w in breaks(z0//den,z1//den):
                heights=[j*step for j in edge]
                heights[k]+=den*a-z0
                if not comparison(heights,w*step,step):
                    return False
    return True
