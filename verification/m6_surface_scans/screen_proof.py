"""Proof kernel for a zero-answer stop. No LP, no service and no guess at true heights.

The LP merely proposes multipliers. This file performs the actual decision
in Z and Q, using the fixed admissible query set and the original coordinates.
The unit L is the number of integer subunits per scene millimetre.
"""
from fractions import Fraction as F
from itertools import product
from math import isqrt,floor
from collections import defaultdict
from paths import need
from trajectory import dot

SIGNS=tuple(product((-1,1),repeat=3))
DEN=10**9


def Z(p,r):
    return r[0]*p[0]+r[1]*p[1]


def metric(n,B,t):
    c=dot(n,t)
    nn=dot(n,n)
    if c<=0:
        return
    u,v=B
    U=Z(u,t)
    V=Z(v,t)
    xx=c*c*Z(u,u)-nn*U*U
    xy=c*c*Z(u,v)-nn*U*V
    yy=c*c*Z(v,v)-nn*V*V
    det=xx*yy-xy*xy
    if xx<=0 or det<=0:
        return
    x=c*(nn*U-c*Z(u,n))
    y=c*(nn*V-c*Z(v,n))
    return xx,xy,yy,x,y,det


def support(g,h):
    a,b,c,x,y,d=g
    i,k=h
    p=c*x-b*y
    q=a*y-b*x
    radius=(p*x+q*y)*(c*i*i+a*k*k-2*b*i*k)
    upper=p*i+q*k+1+isqrt(radius)
    need(upper>=0)
    return F(upper,d)


def init(j,window):
    # All positions used below are exact binary input values.
    ids=sorted(set(v for t in j.patch.tolist()for v in t))
    selected=set(window)
    need(selected<=set(ids) and len(selected)==len(window))
    L=125*max([1<<20]+[float(p).as_integer_ratio()[1]
        for i in ids for p in (*j.xyz[i],j.target[i,2])])
    def scaled(v):
        a,b=float(v).as_integer_ratio()
        return a*1000*(L//b)
    current={i:tuple(map(scaled,j.xyz[i])) for i in ids}
    q={i:j.sign*(scaled(j.target[i,2])-current[i][-1]) for i in ids}
    value=L//2000
    need(L%2000==0 and min(q.values())>=0)
    eps=16*value
    caps={i:min(3*L//5,q[i]+(14*value if i in selected else -eps))for i in j.free.tolist()}
    need(min(caps.values())>0 and j.sign in (1,-1))
    return L,value,current,q,caps


class Check:
    def __init__(self,j,window):
        self.L,self.unit,self.xyz,self.d,self.caps=init(j,window)
        self.sign=j.sign
        self.tri={f:tuple(ids)for f,ids in zip(j.support.tolist(),j.patch.tolist())}
        self.pending=set(window)
        self.differentials={}
        self.mass=[]
        self.corners={}
        for f,t in self.tri.items():
            a,b,c=[self.xyz[v]for v in t]
            x,y,z=b[0]-a[0],b[1]-a[1],b[2]-a[2]
            p,q,r=c[0]-a[0],c[1]-a[1],c[2]-a[2]
            n=(y*r-z*q,z*p-x*r,x*q-y*p)
            need(n[2]>0)
            u,v=(-q*self.sign,p*self.sign),(y*self.sign,-x*self.sign)
            nominal=tuple(self.d[i] for i in t)
            future=tuple(int(i in self.pending) for i in t)
            self.differentials[f]=(n,(u,v),nominal,future)
            self.mass.append(self.area(f))

    def vertex(self,f,heights):
        n,(u,v),_,_=self.differentials[f]
        a,b,c=heights
        return (n[0]+u[0]*(b-a)+v[0]*(c-a),n[1]+u[1]*(b-a)+v[1]*(c-a),n[2])

    def area(self,f):
        n,u,d,pending=self.differentials[f]
        mid=self.vertex(f,d)
        norm=dot(mid,mid)
        r=isqrt(norm)
        if not any(pending):
            return self.tri[f],r,r+1
        h=15*self.unit
        lo=hi=norm
        for p in product(*[(z-h,z+h)if m else (z,) for m,z in zip(pending,d)]):
            v=self.vertex(f,p)
            lo=min(lo,dot(v,mid))
            hi=max(hi,dot(v,v))
        return self.tri[f],max(n[2],lo//(r+1)),isqrt(hi)+1

    def curves(self,f,which):
        key=f,which
        if key in self.corners:
            return self.corners[key]
        n,B,d,pending=self.differentials[f]
        if which=='common':
            need(sum(pending)<=1)
            radii=[self.unit if sum(pending)else 16*self.unit]*3
        else:
            radii=[self.unit*(14 if s else 16)for s in pending]
        obj=[]
        for label in SIGNS:
            t=self.vertex(f,[v+r*k for v,r,k in zip(d,radii,label)])
            q=tuple(s for s,b in zip(label,pending)if b)
            obj.append((q,metric(n,B,t)))
        self.corners[key]=obj
        return obj

    def row(self,term):
        # (a,b) are coefficients at the second and third vertex.
        f=term[0]
        L=self.L
        t=self.tri[f]
        if len(term)==4:
            _,i,j,w=term
            need(type(i)is int and type(j)is int)
            grouped=defaultdict(list)
            for choice,g in self.curves(f,'effective'):
                grouped[choice]
                if g is not None:
                    grouped[choice].append(support(g,(i,j)))
            need(all(grouped.values()))
            a,b,z=F(i),F(j),max(min(q)for q in grouped.values())/L
        else:
            _,code,p,q,w=term
            need(type(code)is int and 0<=code<8)
            i,j=round(F(p)*L),round(F(q)*L)
            _,g=self.curves(f,'common')[code]
            need(g is not None)
            A,B,C,X,Y,_=g
            u,v=A*i+B*j,B*i+C*j
            a,b,z=F(u-X,L**11),F(v-Y,L**11),F(i*u+j*v,2*L**12)
        need(F(w)>=0 and z>=0)
        return t,(-a-b,a,b),z,F(w)

    def upper(self,prices):
        ids=list(self.caps)
        vector=prices['probe']
        L=self.L
        need(len(vector)==len(ids))
        p={i:round(F(v)*L)for i,v in zip(ids,vector)}
        u={i:v-p.get(i,0)for i,v in self.d.items()}
        power=area=original=0
        gain={i:0 for i in ids}
        for tri,lo,hi in self.mass:
            a,b,c=(u[i]for i in tri)
            x,y,z=(self.d[i]for i in tri)
            power+=lo*((a+b)**2+(a+c)**2+(b+c)**2)
            area+=lo
            original+=lo*((x+y)**2+(x+z)**2+(y+z)**2)
            for i,v in zip(tri,(a,b,c)):
                if i in gain:
                    g=v+a+b+c
                    gain[i]+=g*(hi if g>=0 else lo)
        need(power>0 and area>0)
        denom=isqrt(12*area*power)
        beta=max(1,isqrt((original*DEN*DEN)//power))
        err=0
        a={i:15*self.unit*DEN if i in self.pending else 0 for i in u}
        d={i:v*DEN-beta*u[i] for i,v in self.d.items()}
        for (i,j,k),lo,hi in self.mass:
            b=abs(d[i]+d[j])+a[i]+a[j]
            c=abs(d[k]+d[j])+a[k]+a[j]
            e=abs(d[i]+d[k])+a[i]+a[k]
            err+=hi*(b*b+c*c+e*e)
        top=F(prices['budget'])
        need(top>=0)
        g={i:F(v,denom)-top for i,v in gain.items()}
        intercept=F(err,2*beta*DEN*L*denom)+16*top
        for item in prices['cuts']:
            tri,row,h,w=self.row(item)
            intercept+=w*h
            for i,v in zip(tri,row):
                if i in g:
                    g[i]-=w*v
        total=sum(self.caps[i]*v for i,v in g.items()if v>0)
        return intercept+total/L if total else intercept
