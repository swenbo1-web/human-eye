"""Check a lower bound for direct irradiance gain on a continuous direction box.

One unit albedo, one light, projected front area, no cast shadows or indirect
transport. Flat faces, correspondence coordinates, linear radiance. A proof
about material contributions, never a claim about a full camera image.
All certificate arithmetic uses unbounded integers.
"""
from itertools import product
from math import isqrt,lcm
import numpy as np
from paths import need

D=1<<42
BITS=tuple(product((-1,1),repeat=3))
PAIRS=((0,0),(1,1),(2,2),(0,1),(0,2),(1,2))
ONE=(1,1,1)
ZERO=(0,0,0)
CORNERS=tuple((p,q)for p in range(4)for q in range(p,4))


def vdiff(t,s):
    return t[0]-s[0],t[1]-s[1],t[2]-s[2]


def dot(t,p):
    return t[0]*p[0]+t[1]*p[1]+t[2]*p[2]


def det(a,b,c):
    x,y,z=vdiff(b,a)
    u,v,w=vdiff(c,a)
    return y*w-z*v,z*u-x*w,x*v-y*u


def trunc(a,b):
    r=isqrt(a*a*D*D//b)
    return r if a>=0 else -r


def normal(w):
    s=dot(w,w)
    need(w[2]>0)
    return tuple(trunc(v,s)for v in w)


def up(x,y=D):
    return (x+y-1)//y


def metric(r,signs):
    return tuple(sum(a[i]*b for a,b in zip(r,signs))for i in range(3))


def target(x,h):
    t=det(*x)
    base=normal(t)
    q=dot(t,t)
    r=[]
    for i,height in enumerate(h):
        v=list(x)
        a,b,c=v[i]
        v[i]=(a,b,c+height)
        r.append(vdiff(det(*v),t))
    return cone(t,r)


def cone(t,r):
    base=normal(t)
    q=dot(t,t)
    products=[dot(t,w)for w in r]
    b=sum(map(abs,products))
    # When the whole cone is in front of the nominal tangent plane.
    # Otherwise keep just a unit sphere bound for the remainder.
    if q<=b:
        return (ZERO,)*3,ZERO,(D,)*3,None,t,r
    tangent=tuple(tuple(trunc(q*z-p*s,q**3)for z,s in zip(w,t))
                  for p,w in zip(products,r))
    corners=[metric(r,v)for v in BITS]
    extent=max(q*dot(w,w)-dot(w,t)**2 for w in corners)
    # |1-(1+c)/d| <= alpha and |1/d-1| <= beta where d = |normal+error|.
    alpha=up(D*extent,2*(q-b)**2)
    beta=max(up(D*b,q-b),up(D*b+q*alpha,q+b))
    # Include all four component-wise truncations.
    rem=tuple(4+up(alpha*(abs(base[i])+1)
                +beta*sum(abs(s[i])+1 for s in tangent)) for i in range(3))
    return tangent,base,rem,(alpha,beta),t,r


def outer(a,b,c=1):
    return tuple(c*(a[i]*b[j]+a[j]*b[i])for i,j in PAIRS)


def matrix(q,p,r):
    a,b,c=p
    x,y,z=r
    return (q[0]*a*x+q[1]*b*y+q[2]*c*z+q[3]*(a*y+b*x)+q[4]*(a*z+c*x)+q[5]*(b*z+c*y))


def add(a,b):
    return tuple(x+y for x,y in zip(a,b))


def fixed(v):
    return tuple(abs(x)for x in v)


class Face:
    def __init__(self,candidate,original,center,radii,verts):
        t,u=det(*original),det(*candidate)
        need(t[2]==u[2] and t[2]>0)
        self.a=t[2]
        self.n=normal(t)
        self.w=normal(u)
        self.verts=verts
        row=target(center,radii)
        self.update(verts,self.n,self.w,self.a,row[4],row[5],row)
        self.zero=all(t[i]==u[i]for i in range(3))

    def update(self,verts,n,w,a,raw,noise,row=None):
        self.verts,self.n,self.w,self.a=verts,n,w,a
        self.h,self.z,self.rm,self.curves,self.raw,self.noise=row if row is not None else cone(raw,noise)
        self.err=tuple(self.rm[i]+sum(abs(k[i])for k in self.h) for i in range(3))
        self.zero=False
        self.zlit=self.approx(False)
        self.dark=self.approx(True)

    def approx(self,off):
        # Symmetric matrix stores twice (x-y)(x+y-2z). Corrections linear in e_i.
        a=self.a
        d=vdiff(self.n,self.w)
        z=ZERO if off else self.z
        b=tuple(x+y-2*q for x,y,q in zip(self.n,self.w,z))
        dabs=tuple(abs(x)+2 for x in d)
        e2=(2,2,2)
        if off:
            budget=fixed(b)
            r=e2
        else:
            budget=tuple(abs(b[i])+2*sum(abs(s[i])for s in self.h)for i in range(3))
            r=tuple(2+2*u for u in self.rm)
        safe=add(outer(e2,budget,a),outer(dabs,r,a))
        parts=()if off else tuple((i,outer(d,s,-2*a))for i,s in zip(self.verts,self.h))
        return outer(d,b,a),safe,parts

    def classify(self,pts):
        # Sign of the raw normal suffices at all corner products, including 0.
        n,w=self.n,self.w
        x=[];y=[]
        for p,r,s in pts:
            # x,y refer to q*D with an outward component truncation.
            x.append(dot(n,p))
            y.append(dot(w,p))
        if all(x[i]<=-v[2]and y[i]<=-v[2] for i,v in enumerate(pts)):
            return 'zero',None
        if all(x[i]>=v[2]and y[i]>=v[2] for i,v in enumerate(pts)):
            pos=neg=True
            for p,_,_ in pts:
                m=dot(self.raw,p)
                e=sum(abs(dot(z,p))for z in self.noise)
                pos &= m>=e
                neg &= m<=-e
                if not(pos or neg):
                    break
            if pos:
                return 'regular',self.zlit
            if neg:
                return 'regular',self.dark
        return 'other',self.partial(x,y,pts)

    def signal(self,p,L):
        d=dot(vdiff(self.n,self.w),p)
        s=dot(add(self.n,self.w),p)
        if self.curves is None:
            return d,abs(s)+2*D*L+2*L,(2*D+2)*L,(2*D+2)*L
        z=dot(self.z,p)
        require=z>=-L
        need(require)
        alpha,beta=self.curves
        tangent=sum(abs(dot(w,p))for w in self.h)
        # z_true-z-h.u = -eta*z+delta*(h.u)+small truncations.
        # 0<=eta<=alpha/D, |delta|<=beta/D, nominal z_exact >= 0.
        e=10*L+2*up(beta*(tangent+3*L))
        high=e+2*up(alpha*(z+L))
        return d,abs(s-2*z)+2*tangent+high,e,high

    def partial(self,x,y,pts):
        z=[dot(self.z,p)for p,_,_ in pts]
        ez=[dot(self.err,q)for _,q,_ in pts]
        e=[a[2]for a in pts]

        def rg(u,v):
            return min(a-b for a,b in zip(u,v)),max(a+b for a,b in zip(u,v))
        def light(u,r):
            p,q=rg(u,r)
            return max(0,p),max(0,q)
        def change(u,b,r,c,fr,to):
            # 0<=slope of max(0,. )<=1. Intersect with the raw interval.
            lo,hi=rg([s-t for s,t in zip(u,b)],[s+t for s,t in zip(r,c)])
            return max(min(0,lo),fr[0]-to[1]),min(max(0,hi),fr[1]-to[0])
        rx,ry,rz=light(x,e),light(y,e),light(z,ez)
        d,g=change(x,y,e,e,rx,ry)
        u,v=change(x,z,e,ez,rx,rz)
        p,q=change(y,z,e,ez,ry,rz)
        return self.a*2*min(d*(u+p),d*(v+q),g*(u+p),g*(v+q))


class Priced:
    def __init__(self,prior,rows):
        self.val,self.err,self.cost=((0,)*6,(0,)*6,{})if prior is None else (
            prior.val,prior.err,prior.cost.copy())
        for m,e,c in rows:
            self.val=add(self.val,m)
            self.err=add(self.err,e)
            for v,l in c:
                self.cost[v]=add(self.cost.get(v,(0,)*6),l)

    def lower(self,pts,independent=0):
        # Combination weights at p,q are nonnegative and sum to one.
        # Keeping the same unknown vertex coefficient across adjoining faces
        # before taking the absolute value is essential.
        result=None
        for i,j in CORNERS:
            u,x,_=pts[i]
            v,y,_=pts[j]
            z=matrix(self.val,u,v)-matrix(self.err,x,y)+independent
            a,b,c=u
            d,e,f=v
            aa,bb,cc,ab,ac,bc=a*d,b*e,c*f,a*e+d*b,a*f+c*d,b*f+e*c
            z-=sum(abs(r*aa+s*bb+t*cc+k*ab+l*ac+m*bc)for r,s,t,k,l,m in self.cost.values())
            result=z if result is None else min(result,z)
        return result


def grid(*fields):
    return lcm(2000000,*(float(x).as_integer_ratio()[1]for f in fields for x in f.ravel()))


def units(p,unit):
    def change(x):
        n,d=float(x).as_integer_ratio()
        need(unit%d==0)
        return n*(unit//d)
    return tuple(change(x)for x in p)


def rectangle(axis,u,v,start=0,end=None):
    if end is None:
        end=v
        start=u
    return tuple(tuple((1 if x is None else x) for x in axis(a,b))
                 for a,b in ((u,start),(u,end),(v,start),(v,end)))


def lift(p):
    return p,fixed(p),sum(abs(x)for x in p)


def quarters(P):
    a,b,c,d=P
    h=add(a,b)
    g=add(c,d)
    v=add(a,c)
    w=add(b,d)
    mid=add(a,d)
    return ((add(a,a),h,v,mid),(h,add(b,b),mid,w),(v,mid,add(c,c),g),(mid,w,g,add(d,d)))


def face_table(xyz,on,center,patch,narrow,exact=False):
    need(np.array_equal(xyz[:,:2],on[:,:2])and np.array_equal(xyz[:,:2],center[:,:2]))
    u=grid(xyz,on,center)
    out=[]
    for tri in patch.tolist():
        vals=lambda z:tuple(units(z[i],u)for i in tri)
        r=tuple(0 if exact else u//(2000000 if i in narrow else 125000)for i in tri)
        f=Face(vals(on),vals(xyz),vals(center),r,tuple(tri))
        if not f.zero:
            out.append(f)
    need(out)
    return out,u


def box(p=1,q=1):
    need(type(p)is int and type(q)is int and p>0 and q>0)
    return rectangle(lambda x,y:(x,y,q),-p,p)


def decrease(regular,pts,prior,perturbation):
    # Replace only the truncation and normalization allowances, keep the
    # exact affine sharing. Optional stronger test, identical domain.
    data=[]
    for part in regular:
        data.append((part.a,[part.signal(p,s)for p,_,s in pts]))
    value=None
    for i,j in CORNERS:
        u,_,l=pts[i]
        v,_,r=pts[j]
        f=matrix(prior.val,u,v)+perturbation
        f-=sum(abs(matrix(m,u,v))for m in prior.cost.values())
        if f<0:
            return f
        for a,row in data:
            p,x,s,t=row[i]
            q,y,g,h=row[j]
            f-=a*(2*l*y+2*r*x+max(p*g,-p*h)+max(q*s,-q*t))
        value=f if value is None else min(value,f)
        if value<0:
            return value
    return value


def outside(frame):
    # Discard only boxes outside x^2+y^2<=z^2. Used with constant z.
    need(len(set(p[2]for p in frame))==1)
    def near(i):
        x=[p[i]for p in frame]
        return max(0,min(x),-max(x))
    return near(0)**2+near(1)**2>frame[0][2]**2


def check(table,unit,base,depth=10,quota=2048,keep=False,refine=True,bridge=False,assist=None,level=0,disk=False):
    stub=Priced(None,[])
    terms=[]
    nodes=0
    floor=None
    left=0
    def loop(remaining,frame,weighted,d,regular):
        nonlocal nodes,floor,left
        nodes+=1
        if disk and outside(frame):
            return True
        pts=tuple(lift(p)for p in frame)
        rows=[]
        positive=list(regular)
        other=[]
        adjust=0
        for part in remaining:
            flag,item=part.classify(pts)
            if flag=='regular':
                rows.append(item)
                if item is part.zlit:
                    positive.append(part)
                else:
                    positive.append(None)
            elif flag=='other':
                other.append(part)
                adjust+=item
        basis=Priced(weighted,rows)if rows else weighted
        value=basis.lower(pts,adjust)
        if value<0 and refine and depth-d+level>=5 and None not in positive:
            value=decrease(positive,pts,basis,adjust)
        if value<0 and bridge and depth-d+level>=6:
            from light_bridge import lower
            value=lower(table,pts)
        if value>=0:
            if keep:
                terms.append((frame,value))
            den=max(dot(p,p)for p in frame)
            pm=10**18*value//(4*unit**2*D**2*den)
            floor=pm if floor is None else min(floor,pm)
            return True
        if assist is not None:
            sub=assist(frame,depth-d+level,d)
            if sub is not None:
                floor=sub if floor is None else min(floor,sub)
                return True
        if not d or nodes>=quota:
            left=(frame,value)
            return False
        return all(loop(other,z,basis,d-1,positive)for z in quarters(frame))
    ok=loop(table,base,stub,depth,())
    return dict(status='covered'if ok else 'open',cells=nodes,lower_pm=floor if ok else None,
                leaves=terms,first_uncovered=left)
