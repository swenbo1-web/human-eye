"""Research-only axial action on actual sample addresses.

No edit authorization or disk writer. A timing grid is never used to certify
a continuous-angle bound. Native binary32 endpoints are checked as stored.
"""
import math, itertools
from collections import defaultdict
import numpy as np
from patch import must
from surface import K,IN,U,encode,f32,tick


def tiles(i,j):
    a,b,c,d=(i,j),(i+1,j),(i+1,j+1),(i,j+1)
    return [(a,b,c),(a,c,d),(a,b,d),(b,c,d)]


TRI=[]
EDGES=defaultdict(list)
PATCH=[]
for j in range(-4,4):
    for i in range(-4,4):
        k=len(TRI)
        for f,t in enumerate(tiles(i,j),k):
            TRI.append(t)
            for p,q in zip(t,t[1:]+t[:1]):
                EDGES[tuple(sorted([p,q]))].append(f)
        if -3<=j<3 and -3<=i<3:
            PATCH.append(k)

# Across neighbouring cells any two choices of diagonal are possible.
# Within a cell, the two incident faces must share the same diagonal.
PAIRS=sorted(set((a,b)for ids in EDGES.values()for a,b in itertools.combinations(ids,2)
                 if a//4!=b//4 or a//2==b//2))
ACTIVE=[n for n,t in enumerate(TRI)if any(i in IN for i in t)]
SCALES=[(1,1),(3,4),(1,2),(3,8),(1,4),(1,8),(1,16)]
MARGIN=U*21//1000


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def diff(a,b):
    return a[0]-b[0],a[1]-b[1],a[2]-b[2]


def raw(a,b,c):
    x,y,z=diff(b,a)
    r,s,t=diff(c,a)
    return y*t-z*s,z*r-x*t,x*s-y*r


def cosine_ok(u,v,goals):
    aa,bb=dot(u,u),dot(v,v)
    for w in goals:
        a,b=dot(u,w),dot(v,w)
        # If the starting cosine is nonnegative, its superlevel set is convex.
        if a<0 or b<0 or b*b*aa<a*a*bb:
            return False
    return True


def poly(a,da,b,db):
    return dot(a,b),dot(a,db)+dot(b,da),dot(da,db)


def product(a,b):
    x,y,z=a
    u,v,w=b
    return [x*u,x*v+y*u,x*w+y*v+z*u,y*w+z*v,z*w]


def bernstein(coef,depth=0):
    if min(coef)>=0:
        return True
    if depth==9 or min(coef[0],coef[-1])<0:
        return False
    # de Casteljau at one half. Scale both coefficient arrays by 2^degree.
    left,right=[],[]
    for p in range(len(coef)-1,-1,-1):
        left.append(coef[0]<<p)
        right.append(coef[-1]<<p)
        coef=[a+b for a,b in zip(coef,coef[1:])]
    return bernstein(left,depth+1) and bernstein(right[::-1],depth+1)


def fold_path(a,b,c,d):
    # Bound cos(old angle+8deg) from above. Reject obtuse starts.
    # D(t)=n_a(t).n_b(t), E(t)=|n_a(t)|^2|n_b(t)|^2.
    # Sufficient: D>=0 and D^2>=E*cos_bound^2 on the entire segment.
    cross=dot(a,b)
    square=dot(a,a)*dot(b,b)
    if cross<0:
        return False
    den=10**15*math.isqrt(square)
    num=max(0,cross*990268068741571-139173100960065*math.isqrt(square-cross*cross))
    da,db=diff(c,a),diff(d,b)
    ab=poly(a,da,b,db)
    x,y,z=ab
    if not bernstein([2*x,2*x+y,2*(x+y+z)]):
        return False
    if not num:
        return True
    terms=product(poly(a,da,a,da),poly(b,db,b,db))
    u,v,w,r,s=[e*den**2-f*num**2 for e,f in zip(product(ab,ab),terms)]
    return bernstein([12*u,12*u+3*v,12*u+6*v+2*w,
                      12*u+9*v+6*w+3*r,12*(u+v+w+r+s)])


def possible_normals(points,t,limits):
    variants=[]
    for p in t:
        a,b,_=points[p]
        x,y=limits[p]
        variants.append([(a,b,x)]if x==y else[(a,b,x),(a,b,y)])
    return [raw(*vs)for vs in itertools.product(*variants)]


def gain_bound(now,shift,initial,limits):
    # Projected-area integration across each independent choice of diagonal.
    old=0
    savings=0
    weight=0
    for k in PATCH:
        options=[]
        for f in (k,k+2):
            acc=delta=area=0
            for i in (f,f+1):
                t=TRI[i]
                coef=initial[i][2]
                area+=coef
                size=[max(abs(v-now[p][2])for v in limits[p])for p in t]
                acc+=coef*(sum(x*x for x in size)+sum(size)**2)
                step=[shift.get(p,0)for p in t]
                for p,v in zip(t,step):
                    mass=(sum(step)+v)
                    a,b=limits[p]
                    delta+=coef*mass*(2*((a if mass>=0 else b)-now[p][2])-v)
            options.append((acc,delta,area))
        must(options[0][2]==options[1][2] and options[0][2]>0)
        old+=max(x for x,_,_ in options)
        savings+=min(y for _,y,_ in options)
        weight+=12*options[0][2]
    goal=weight*MARGIN**2
    ok=savings>goal and (savings+goal)**2>4*old*goal
    return ok,(old,savings,weight)


def rounded(level,n,d):
    a=level
    goal=level+n/d
    out=encode(goal)
    travel=out-level
    if abs(travel)*d>abs(n):
        # Round one native unit toward the original level before acceptance.
        value=np.nextafter(np.float32(out/(U*1000)),np.float32(a/(U*1000)))
        out=tick(value)
    travel=out-level
    return out if abs(travel)*d<=abs(n)and travel*n>=0 else level


def solve(points,limits):
    must(set(points)==set(K)==set(limits))
    base=[raw(*(points[p]for p in t))for t in TRI]
    if min(v[2]for v in base)<=0:
        return dict(status='not_graph')
    wanted={}
    for p in IN:
        L,R=limits[p]
        h=points[p][2]
        must(L<=R)
        delta=max(L-h,min(0,R-h))
        if delta:
            cap=3*U//5
            wanted[p]=max(-cap,min(cap,delta))
    if not wanted:
        return dict(status='no_certain_change')
    variants={i:possible_normals(points,TRI[i],limits)for i in ACTIVE}
    refused=[]
    for n,d in SCALES:
        trial={}
        for p,w in wanted.items():
            h=points[p][2]
            new=rounded(h,n*w,d)
            if new!=h:
                trial[p]=new-h
        if not trial:
            break
        must(sum(map(abs,trial.values()))<=16*U and max(map(abs,trial.values()))*5<=3*U)
        e=dict(points)
        for p,w in trial.items():
            x,y,h=e[p]
            must((w>0 and h+w<=limits[p][0])or(w<0 and h+w>=limits[p][1]))
            e[p]=(x,y,h+w)
        nxt=base.copy()
        failed=None
        for i in ACTIVE:
            if not any(p in trial for p in TRI[i]):
                continue
            nxt[i]=raw(*(e[p]for p in TRI[i]))
            must(nxt[i][2]==base[i][2])
            if nxt[i]!=base[i] and not cosine_ok(base[i],nxt[i],variants[i]):
                failed=('angle',i)
                break
        if failed:
            refused.append(failed)
            continue
        ok,(upper,gain,weight)=gain_bound(points,trial,base,limits)
        if not ok:
            refused.append(('area',0))
            # All smaller scales are still tested; componentwise rounding can differ.
            continue
        for a,b in PAIRS:
            if nxt[a]==base[a]and nxt[b]==base[b]:
                continue
            if not fold_path(base[a],base[b],nxt[a],nxt[b]):
                failed=('fold',a,b)
                break
        if failed:
            refused.append(failed)
            continue
        floor=(math.sqrt(upper/weight)-math.sqrt((upper-gain)/weight))/U
        return dict(status='candidate',scale=[n,d],refused=refused,sites=len(trial),
                    changes=[[x,y,v]for (x,y),v in trial.items()],
                    guaranteed_mm=floor,total_mm=sum(map(abs,trial.values()))/U,
                    peak_mm=max(map(abs,trial.values()))/U)
    return dict(status='unresolved',refused=refused,eligible=len(wanted))
