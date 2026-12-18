"""Bound all nonnegative mixtures of lights by optimizing just their mean direction.

For irradiances X,Y on unit normals a,b and a given incident direction p,
the deviation of X-Y from the signed linear expression equals
  J_ab = [-a.p]+ - [-b.p]+ .
For any fixed 0<=r<=1, J_ab <= [(-a+r*b).p]+. Negative deviations
use the reverse inequality. The right side is convex. On the *original*
light rectangle it is bounded by affine planes dominating all four corner
values. Expectations thus depend only on the mean, also on the boundary.
The smaller cells subdivide that mean, never the support of the light.
"""
from itertools import product
from paths import need
from lamp_proof import D,vdiff,dot,fixed,add,lift,box,quarters,up,grid,Priced,face_table

K=1024


def caps(h,w):
    a,b,c,d=h
    err=a+d-b-c
    for index in ((1,2)if err>=0 else (0,3)):
        y=list(h)
        y[index]+=abs(err)
        p,q,r,s=y
        need(p+s==q+r)
        # Multiply by 2w*K.
        plane=r-p,q-p,(q+r)*w
        need(all(dot(plane,k)==e*2*w for k,e in zip(box(w),y)))
        yield plane


def lines(low,high,w):
    # All slopes imply valid bounds, the crossing slopes make them tighter.
    steps={0,K}
    for a,b in zip(low,high):
        if b!=0:
            k=a*K//b
            steps.update(max(0,min(K,n))for n in (k,k+1))
    cut=set()
    for s in steps:
        z=[max(0,s*b-K*a)for a,b in zip(low,high)]
        cut.update(caps(z,w))
    # Drop only planes which are provably redundant on the entire square.
    if (0,0,0)in cut:
        return [(0,0,0)]
    rays=box(w)
    heights={p:[dot(p,q)for q in rays]for p in cut}
    return sorted(p for p in cut if not any(all(u<=v for u,v in zip(heights[o],heights[p]))
                   for o in cut if o!=p))


def amplitude(f,w):
    corners=[lift(p)for p in box(w)]
    envelopes=[]
    for v,b in ((f.n,(1,1,1)),(f.w,(1,1,1)),(f.z,f.err)):
        lower=[dot(v,p)-dot(b,s)for p,s,_ in corners]
        upper=[dot(v,p)+dot(b,s)for p,s,_ in corners]
        envelopes.append((lower,upper))
    # The raw triple may prove a face uniformly lit when component-wise
    # bounds do not. Any remaining face will be handled conservatively.
    ok=all(min(envelopes[i][0])>=0 for i in range(2))
    if ok and all(dot(f.raw,p)>=sum(abs(dot(r,p))for r in f.noise)for p,*_ in corners):
        return None
    return [lines(envelopes[i][0],envelopes[j][1],w)
            for i,j in ((0,1),(1,0),(0,2),(2,0),(1,2),(2,1))]


def bound_family(planes,pts,w):
    return up(min(max(dot(v,p)for p,_,_ in pts)for v in planes),2*w*K)


def correction(f,planes,pts,w):
    # Bound (d+u)(m+v)-d*m where d=X-Y, m=X+Y-2T signed, u/v corrections.
    d=vdiff(f.n,f.w)
    m=vdiff(add(f.n,f.w),add(f.z,f.z))
    small=[]
    large=[]
    for pt,abspt,k in pts:
        diff=dot(d,pt)
        val=dot(m,pt)
        e=2*(k+dot(f.rm,abspt)+sum(abs(dot(p,pt))for p in f.h))
        small.append((diff-2*k,val-e))
        large.append((diff+2*k,val+e))
    dlo,mlo=map(min,zip(*small))
    dhi,mhi=map(max,zip(*large))
    a,b,c,d0,e,g=(bound_family(p,pts,w)for p in planes)
    # Exact minimization of the multi-affine expression on this outer box.
    margin=min(u*v+u*(mlo if u>0 else mhi)+v*(dlo if v>0 else dhi)
                for u,v in product((-b,a),(-d0-g,c+e)))
    need(margin<=0)
    return 2*f.a*margin


def compute(row,width,measured,max_depth=10,quota=8000):
    _,_,j,ans,on,c,r,real=row
    table,unit=face_table(j.xyz,on,real if measured else c,j.patch,set(ans),measured)
    import sky_target as st
    corrections=[]
    targets=[]
    for f in table:
        planes=amplitude(f,width)
        if planes is not None:
            h=st.chart(f,width)
            if h is None or sum(len(z)for g,z in targets)+len(h)>9:
                corrections.append((f,planes))
            else:
                targets.append((f,h))
    base=Priced(None,[f.zlit for f in table])
    todo=[(0,box(width))]
    count=0
    upper=0
    least=None
    while todo:
        depth,frame=todo.pop()
        count+=1
        upper=max(upper,depth)
        pts=[lift(v)for v in frame]
        price=sum(correction(f,p,pts,width)for f,p in corrections)
        if targets:
            terms=st.extra(targets,pts,width)
            result=st.lower(base,pts,terms,price)
        else:
            result=base.lower(pts,price)
        if result<=0 and depth>=3 and not measured:
            terms=st.extra(targets,pts,width)
            result=st.lower(base,pts,terms,price,st.sharp_errors(table,pts))
        # All four rays have the same third coordinate.
        norm=4*(D*unit*frame[0][2])**2
        score=(10**18*result)//norm
        if score>=0:
            least=score if least is None else min(least,score)
        elif depth<max_depth and count<quota:
            todo.extend((depth+1,t)for t in quarters(frame))
        else:
            return dict(status='open',work=count,cell=frame,value=score,shading=len(corrections),target=len(targets))
    return dict(status='covered',work=count,depth=upper,minimum_pm=least,shading=len(corrections),target=len(targets))
