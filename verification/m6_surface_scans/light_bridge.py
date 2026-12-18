"""Optional stronger cell bound including partially lit faces.

For any fixed s in [0,1], max(0,z)=s*z+r with 0<=r<=max(-s*lo,(1-s)*hi).
The residual is convex in direction even when the target height is hidden.
Retain affine dependence on the same corner variables on both sides of a
light terminator. A local per-face worst case loses that information.
"""
from lamp_proof import dot,up,D,CORNERS
# Scale all amplitude enclosures by B as well as D.
B=64


def active(v):
    return B if sum(v)>=0 else 0


def ordinary(raw,pts):
    u=[dot(raw,q)for q,_,_ in pts]
    s=active(u)
    return [(s*x,s*L+max(-s*(x-L),(B-s)*(x+L)))for x,(_,_,L)in zip(u,pts)]


def scores(f,pts):
    x,y=ordinary(f.n,pts),ordinary(f.w,pts)
    info=[]
    for q,a,L in pts:
        z=dot(f.z,q)
        v=[dot(r,q)for r in f.h]
        e=sum(map(abs,v))
        if f.curves is None:
            down=upper=D*L
        else:
            alpha,beta=f.curves
            err=4*L+up(beta*(e+3*L))
            down=err+up(alpha*max(0,z+L))
            upper=err+up(alpha*max(0,L-z))
        info.append((z,v,z-e-down,z+e+upper,down,upper))
    lo=min(r[2]for r in info)
    hi=max(r[3]for r in info)
    s=(B if lo>=0 else 0 if hi<=0 else (2*B*hi+(hi-lo))//(2*(hi-lo)))
    out=[]
    for (xp,r),(yp,t),(z,v,l,u,down,upper)in zip(x,y,info):
        d=xp-yp
        m=xp+yp-2*s*z
        g=[-2*s*q for q in v]
        # Deviation -down_sum..up_sum from the affine approximation to B.
        rt=r+t
        down_sum=rt+2*(s*upper+max((B-s)*u,-s*l))
        up_sum=rt+2*s*down
        cap=abs(m)+sum(map(abs,g))+max(up_sum,down_sum)
        out.append((d,m,g,rt,down_sum,up_sum,cap))
    return out


def lower(remaining,pts):
    tables=[(f.a,f.verts,scores(f,pts)) for f in remaining]
    answer=None
    for i,j in CORNERS:
        base=0
        price={}
        for a,ids,r in tables:
            p,x,g,s,lo,hi,cap=r[i]
            q,y,h,t,vl,vh,amp=r[j]
            base+=a*(p*y+q*x-max(p*vl,-p*vh)-s*amp-max(q*lo,-q*hi)-t*cap)
            for v,z,w in zip(ids,g,h):
                price[v]=price.get(v,0)+a*(p*w+q*z)
        base=(base-sum(map(abs,price.values())))//(B*B)
        if base<0:
            return base
        if answer is None or base<answer:
            answer=base
    return answer
