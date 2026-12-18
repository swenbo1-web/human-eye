"""Separate check for a one-light conflict.

The objective uses midpoint quadrature, a lower norm by duality, and
only integer arithmetic. The slope set uses conic support planes, *not*
a squared ellipse. Enclosures of the piecewise clamped illumination use
affine fractional bounds on the length, *not* any Hessian estimates.
"""
from math import isqrt
from fractions import Fraction as F
from heapq import heappop,heappush
from itertools import product
from paths import need
import proof_io as io
import lighting_sources as src
from trajectory import chord_vectors,dot

S=1<<45
J=1<<32
PRICE=10**12
R=(0,0)
FRONT=(0,0,1)


def segment(v,i):
    return v[i-1]+v[i]


def energy(m,rec,span):
    """Use the three edge midpoints of each face. The mass formula is exact."""
    U=m.unit//1000
    j=m.jobs[0]
    r=io.key(j.xyz,rec['goal'])
    triangle={}
    d={}
    u={}
    for i,(x,y,z)in m.base.items():
        q=int(F(float(r[i]))*m.unit)
        need(F(q,m.unit)==F(float(r[i])))
        need(abs(q-m.nominal[0][i])<=m.pulses[i])
        d[i]=j.sign*(q-z)
        need(d[i]>=span.get(i,0))
        triangle[i]=(x,y,q)
    y={i:round(F(p)*U)for i,p in zip(j.free.tolist(),rec['probe'])}
    grad={i:0 for i in span}
    lo=hi=before=support=inner=0
    for ids in j.patch.tolist():
        n=chord_vectors(triangle,ids)
        t=isqrt(dot(n,n))
        lo+=t
        hi+=t+1
        for v,w in zip(ids,ids[1:]+ids[:1]):
            h=d[v]+d[w]
            test=max(0,h-y.get(v,0)-y.get(w,0))
            before+=(t+1)*h*h
            support+=(t+1)*test*test
            inner+=t*test*h
            for i in (v,w):
                if i in span:
                    grad[i]+=t*test
    D=1+isqrt(12*hi*support)
    first=F(1+isqrt(before//(12*lo)),U)
    return first-F(inner,D*U),{i:F(g,D)for i,g in grad.items()}


def clip(points,g):
    """Cyclic clipping by a closed support halfspace g0+g1*x+g2*y>=0."""
    out=[]
    def test(p):
        return g[0]+g[1]*p[0]+g[2]*p[1]
    q=points[-1]
    w=test(q)
    for p in points:
        t=test(p)
        if (t<0)!=(w<0):
            a=F(w,w-t)
            r=tuple(c+a*(d-c)for c,d in zip(q,p))
            if not out or r!=out[-1]:
                out.append(r)
        if t>=0 and (not out or p!=out[-1]):
            out.append(p)
        w,q=t,p
    if len(out)>1 and out[0]==out[-1]:
        out.pop()
    need(out and g[0]>=0)
    return out


def support(n,B,t,w):
    """n.t |v| <= |n| t.v   and  v.w <= |v||w|."""
    z=dot(n,t)
    need(z>0)
    l=dot(n,n)*dot(w,w)
    L=isqrt(l)
    if L*L!=l:
        L+=1
    a=tuple(L*x-z*y for x,y in zip(t,w))
    return [dot(a,e)for e in (n,*B)]


def outer(n,B,C,targets,rounds):
    a,b,c=C
    p=list(dict.fromkeys([(-a,c),(-a,-a),(b,-a),(b,c)]))
    for g in ((c,1,-1),(b,-1,1)):
        p=clip(p,g)
    for t in targets:
        p=clip(p,support(n,B,t,n))
    for _ in range(rounds):
        cuts=[]
        for x,y in p:
            v=tuple(h+round(x)*i+round(y)*k for h,i,k in zip(n,*B))
            valid=[support(n,B,t,v)for t in targets]
            def error(q):
                return q[0]+q[1]*x+q[2]*y
            best=min(valid,key=error)
            if error(best)<0:
                cuts.append(best)
        if not cuts:
            break
        for g in cuts:
            p=clip(p,g)
    # The fan at the origin covers the polygon. We round its vertices
    # independently and include a separate perturbation allowance.
    return list(dict.fromkeys((round(x),round(y))for x,y in p))


def clipped(v,lamp):
    s=S*max(0,dot(v,lamp))
    den=dot(lamp,lamp)*dot(v,v)
    return isqrt(s*s//den)


class Beam:
    def __init__(self,n,B,ray,target,U,price,mu):
        self.n=n
        self.B=B
        self.ray=ray
        self.rr=dot(ray,ray)
        self.h=n[2]*mu*J
        self.pen=[-p*2*U*S*S for p in price]
        self.origin=clipped(n,ray)
        self.target=clipped(target,ray)
        self.peak=(abs(self.origin-self.target)+1)**2
        self.cache={}
        self.high=0

    def vertex(self,p):
        if p in self.cache:
            return self.cache[p]
        a,b=p
        v=tuple(h*J+a*i+b*k for h,i,k in zip(self.n,*self.B))
        q=clipped(v,self.ray)
        price=dot(p,self.pen)
        self.high=max(self.high,price+self.h*(self.peak-(abs(q-self.target)+1)**2))
        self.cache[p]=(v,price,S*dot(v,self.ray))
        return self.cache[p]

    def test(self,tri):
        normal,offset,proj=zip(*(self.vertex(p)for p in tri))
        g=[sum(v)for v in zip(*normal)]
        h=clipped(g,self.ray)-self.target
        if h>=0:
            # Signed projection divided by the chordal upper length.
            # A negative numerator itself already gives a valid lower bound.
            D=[1+isqrt(dot(v,v)*self.rr)for v in normal]
        else:
            # Positive parts of the projections give a convex upper bound.
            # The denominator is affine and positive on this simplex.
            proj=list(map(lambda x:max(x,0),proj))
            if any(dot(n,g)<=0 for n in normal):
                g=FRONT
            num=isqrt(self.rr*(1<<80))
            div=(1+isqrt(dot(g,g)*(1<<80)))
            D=[dot(v,g)*num//div for v in normal]
            need(min(D)>0)
        const=self.h*(self.peak+h*h+2*h*(self.target+(h>=0)))
        scale=-2*h*self.h
        # Multiply the affine cost by the affine positive denominator.
        # All barycentric product weights are nonnegative, so the max of
        # the six coefficient ratios bounds the complete triangle.
        v=[offset[i]-((-scale*proj[i])//D[i])for i in range(3)]
        for i in range(3):
            x=offset[i]*D[i-1]+offset[i-1]*D[i]+scale*segment(proj,i)
            v.append(-((-x)//segment(D,i)))
        return const+max(v)

    def envelope(self,p,slack,limit):
        pool=[]
        k=0
        def add(a,b,c,depth):
            heappush(pool,(-self.test((a,b,c)),depth,(a,b,c)))
        vertices=[tuple(x*J for x in t)for t in p]
        for i,v in enumerate(vertices):
            add(R,vertices[i-1],v,0)
        while -pool[0][0]>self.high+slack and k<limit and pool[0][1]<16:
            _,depth,pts=heappop(pool)
            mids=[]
            for i,w in enumerate(pts):
                need(all((t+s)%2==0 for t,s in zip(w,pts[i-1])))
                mids.append(tuple((t+s)//2 for t,s in zip(w,pts[i-1])))
            for i,w in enumerate(pts):
                add(w,mids[i],mids[i-2],depth+1)
            add(*mids,depth+1)
            k+=1
        return max(0,-pool[0][0]),len(pool)


def certify(j,ans,rec,rounds=6,slack=400000,budget=1500):
    m=src.pc.ps.model(j,ans)
    image,=rec['images']
    ray=tuple(image['point'])
    mu=round(image['weight']*PRICE)
    need(ray==(-11,0,4)and mu>0)
    U=m.unit//1000
    need(U*1000==m.unit and j.sign in (-1,1)and type(U)is int)
    span={i:min(3*U//5,j.sign*(m.nominal[0][i]-m.base[i][2])-m.pulses[i])for i in j.free.tolist()}
    need(min(span.values())>0 and set(span)==set(m.initial))
    scene={i:(x,y,m.nominal[0][i])for i,(x,y,z) in m.base.items()}
    need(len(image['samples'])==len(dict(image['samples'])))
    for i,s in image['samples']:
        x,y,z=scene[i]
        need(type(s)is int and abs(s)==1)
        scene[i]=(x,y,z+s*m.pulses[i])
    b,g=energy(m,rec,span)
    scale=2*U*U*PRICE*S*S*J
    need(len(rec['face'])==len(j.actual_faces))
    bump=0
    total=0
    work=0
    local={}
    for f,vector in zip(j.actual_faces.tolist(),rec['face']):
        ids,n,choices=m.rows[f]
        need(n[2]>0 and list(ids)==j.tri[f].tolist())
        B=[]
        for i in ids[1:]:
            change={a:(x,y,z+j.sign*(i==a))for a in ids for x,y,z in (m.base[a],)}
            B.append(tuple(q-h for q,h in zip(chord_vectors(change,ids),n)))
        price=tuple(round(q*PRICE)for q in vector)
        for i,v in zip(ids,(-sum(price),*price)):
            if i in g:
                g[i]+=F(v,PRICE)
        # Projected area fixed. Rounding a polygon corner changes either
        # slope by <=1. |ds| <= |dv|/n_z, radiance loss is 2-Lipschitz.
        bump+=F(mu*sum(1+isqrt(dot(w,w))for w in B),PRICE*U*U)+F(sum(map(abs,price)),PRICE*U)
        p=outer(n,B,[span.get(i,0)for i in ids],list(dict.fromkeys(row[0]for row in choices)),rounds)
        q=Beam(n,B,ray,chord_vectors(scene,ids),U,price,mu)
        value,polys=q.envelope(p,scale*slack//10**12,budget)
        total+=value
        work+=polys
        local[f]=int((value*10**12+scale-1)//scale)
    amount=F(total,scale)+b+bump+sum(max(F(),h)*F(span[i],U)for i,h in g.items())
    return dict(upper_pm=-((-amount*10**12)//1),terminals=work,
                rounding_pm=-((-bump*10**12)//1),local=local)
