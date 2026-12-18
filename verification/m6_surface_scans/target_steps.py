"""Exact robust normal test when ONE child height uses the three parent samples.

Fix the material weights q_i / W > 0 and the two stored endpoints of
the action. For child (a,b,u) the sign test is a linear functional of
(h_a,h_b,round(sum(q_i h_i)/W)). All coefficients can be compared as
a difference of two square roots by clearing signs and squaring once.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from interior_sites import rc,tr,WIDTH as W
S=rc.S


def plane(n,m,g):
    return rc.orientation(n,m,g)


def slopes(n,m,u,v,x,y):
    return plane(n,m,tuple(i*x-j*y for i,j in zip(u,v)))


def ranges(lo,hi):
    # Positive or negative side without underflow; split at binades.
    need(lo*hi>0 and lo<=hi and max(abs(lo),abs(hi))<S)
    # The corpus has |h| > 2^-35 throughout. Spacing/2 is integral.
    limit=S>>35
    need(min(map(abs,(lo,hi)))>limit)
    bound=S
    while bound>min(abs(lo),abs(hi)):
        u=bound>>1
        if u<=max(abs(lo),abs(hi)):
            a,b=((u,bound) if lo>0 else (-bound,-u))
            if lo<=b and hi>=a:
                step=u>>23
                need(step>0 and step%2==0 and step<<23==u)
                yield max(lo,a),min(hi,b),step
        bound=u


def nearest(h,step):
    a,b=divmod(h,step)
    inc=2*b>step or (2*b==step and a%2==1)
    return (a+int(inc))*step


def tests(low,high):
    # With fixed spacing every translated family of left or right
    # limits is affine in the integer cell ID. Only its ends can bind.
    for a,b,d in ranges(low,high):
        yield a,nearest(a,d)
        yield b,nearest(b,d)
        half=d//2
        first=(a+half-1)//d
        last=(b-half)//d
        for j in {first,first+1,last-1,last}:
            if first<=j<=last:
                x=j*d+half
                if x>a:
                    yield x,j*d
                if x<b:
                    yield x,(j+1)*d


def exact_edge(n,m,p,g,h,r,q):
    # g = three raw-normal derivatives, ordered a,b,new.
    a,b,c=q
    low=[hx-rx for hx,rx in zip(h,r)]
    high=[hx+rx for hx,rx in zip(h,r)]
    if plane(n,m,g[2])<0:
        low[2]=high[2]
    pivot=0 if slopes(n,m,g[0],g[1],b,a)<=0 else 1
    def material():
        s=sum(x*y for x,y in zip(low,q))
        need(s%W==0)
        return s//W
    x=material()
    for idx in (pivot,1-pivot):
        d=q[idx]
        stop=low.copy()
        low[idx]=high[idx]
        y=material()
        for pos,at in tests(x,y):
            # Positions in the same units as the two known heights.
            # At Δx = pos-x, h_idx has increased by W*Δx/d.
            offsets=(stop[0]*d,stop[1]*d,at*d)
            t=tuple(d*p[ax]+sum(g[i][ax]*offsets[i]for i in range(3))+
                    g[idx][ax]*W*(pos-x) for ax in range(3))
            if plane(n,m,t)<0:
                return False
        x=y
    return True


def qualify(R,tri,weights,i,data,extra=None):
    src,keys,end=data
    z=tuple(map(rc.component,src[i]))
    e=tuple(map(rc.component,end[i]))
    for a in range(3):
        u,v,w=(a+t for t in (0,1,2))
        cycle=[u,v%3,w%3]
        q=[weights[l]for l in cycle]
        j,k,y=[tri[l]for l in cycle]
        h=[R.mean[l]for l in (j,k,y)]
        r=[R.radius[l]for l in (j,k,y)]
        if extra is not None:
            target,sign=extra
            p=cycle.index(target)
            need(r[p]%2==0)
            r[p]//=2
            h[p]+=sign*r[p]
        p,b=R.x0[j],R.x0[k]
        n=tr.chord_vectors((p,b,z),(0,1,2))
        m=tr.chord_vectors((R.x1[j],R.x1[k],e),(0,1,2))
        if n[2]<=0:
            return False
        if n==m:
            continue
        g=rc.gradients(p,b,z)
        # Unrounded affine images attain their worst case at a corner.
        comb=[tuple(g[l][ax]*W+g[2][ax]*q[l]for ax in range(3))if l<2 else
              tuple(v*q[2]for v in g[2])for l in range(3)]
        choice=[hi+ri*(-1 if plane(n,m,d)>0 else 1)for hi,ri,d in zip(h,r,comb)]
        at=(0,0,n[2])
        t=tuple(at[ax]*W+sum(h_i*vec[ax] for h_i,vec in zip(choice,comb))for ax in range(3))
        if plane(n,m,t)<0 or not exact_edge(n,m,at,g,h,r,q):
            return False
    return True
