"""Second derivation. Enclose endpoint irradiance directly in shared affine forms.

No import from lamp_proof, light_bridge or the search. The corner bounds
below use different lower tangents and upper secants. If needed, bound the
sign of the derivative using scalar products and interval division.
"""
from itertools import product
import math
from paths import need
import numpy as np

S=10**19
B=1024
SMALL=(0,0,0)
TRIPLES=tuple(product([-1,1],repeat=3))
SLOTS=((0,1,2),(1,2,0),(2,0,1))


def ratio(x,v):
    # floor S*x/sqrt(v)
    z=math.isqrt((S*x)**2//v)
    return z if x>=0 else -z-int(z*z*v!=(S*x)**2)


def proj(p,v):
    return p[0]*v[0]+p[1]*v[1]+p[2]*v[2]


def plus(p,v):
    return p[0]+v[0],p[1]+v[1],p[2]+v[2]


def times(a,b,x,y):
    t=a*x,a*y,b*x,b*y
    return min(t),max(t)


def div(a,b,L,H):
    return a//(L if a<0 else H),-((-b)//(H if b<0 else L))


def fix(t):
    m=proj(t,t)
    return tuple(ratio(v,m)for v in t)


def make(x,y,z):
    # Projected signed twice area and the two signed moments in XY.
    return (sum(z[i]*(y[k]-y[j])for i,j,k in SLOTS),
            sum(z[i]*(x[j]-x[k])for i,j,k in SLOTS),
            sum(x[i]*(y[j]-y[k])for i,j,k in SLOTS))


class Piece:
    def __init__(self,base,new,t,h,ids):
        self.old=base
        self.new=new
        self.ids=ids
        self.raw=t
        self.base_area=base[2]
        need(t[2]==base[2]==new[2]>0)
        self.left=fix(base)
        self.right=fix(new)
        self.goal=fix(t)
        self.effects=h
        # Extremal raw normals on the independent cube.
        vertices=[tuple(p+sum(r*v[k]for r,v in zip(q,h)) for k,p in enumerate(t)) for q in TRIPLES]
        self.box=vertices
        self.H=math.isqrt(max(proj(u,u)for u in vertices))+1
        r=proj(t,t)
        c=min(proj(t,u)for u in vertices)
        need(c>0)
        self.L=math.isqrt(c*c//r)
        need(self.L>0)
        # alpha = 1-cos. Use the worst tangent/cos ratio at the corners
        # of the positive half-space cone, and drop the sqrt denominator.
        alpha=0
        for w in vertices:
            d=proj(t,w)**2
            alpha=max(alpha,-((S*(d-r*proj(w,w)))//(2*d)))
        self.alpha=alpha
        # ratio of normalization denominators in [1-beta,1+beta]
        upper=math.isqrt(r)+1
        self.beta=max(S-(upper-1)*S//self.H,-((-upper*S)//self.L)-S)
        self.g=[tuple(ratio(r*p-proj(t,u)*q,r*r*r) for p,q in zip(u,t)) for u in h]

    def prepared(self,frame,sz):
        # [lo,hi] for the clipped radiance of unchanged and moved faces.
        x=[proj(p,self.left)for p in frame]
        y=[proj(p,self.right)for p in frame]
        cx=sum(x)>0
        cy=sum(y)>0
        # The lower form is valid on the whole cell. The upper bound
        # follows by convex interpolation of the corner clamps.
        parents=[]
        signal=[]
        for i,p in enumerate(frame):
            length=sz[i]
            ox,oy=x[i],y[i]
            l0=(ox-length if cx else 0)
            l1=(oy-length if cy else 0)
            u0=max(0,ox+length)
            u1=max(0,oy+length)
            parents.append((l0-u1,u0-l1,l0+l1,u0+u1))
            # Bound r as -l..u in T dot p = nominal + slopes + r.
            a=proj(p,self.goal)
            h=tuple(proj(p,v)for v in self.g)
            total=sum(map(abs,h))
            e=4*length-((-self.beta*(total+3*length))//S)
            l=e-((-self.alpha*max(0,a+length))//S)
            u=e-((-self.alpha*max(0,length-a))//S)
            signal.append((a-l,a+u,total,h))
        # One tangent weight, valid for zeroth and first order throughout.
        lo=min(a-r for a,_,r,_ in signal)
        hi=max(b+r for _,b,r,_ in signal)
        lw=B if lo>=0 else (0 if hi<=0 else (hi*B)//(hi-lo))
        out=[]
        for (x,y,a,b),(t,v,g,h)in zip(parents,signal):
            # z+ <= maximum of affine upper form at two endpoints of its
            # range, interpolated by a linear secant. Slope can differ by vertex.
            m,n=v-g,v+g
            uw=B if m>=0 else (0 if n<=0 else n*B//(n-m))
            excess=max((B-uw)*n,-uw*m)
            low=B*a-2*(uw*v+excess)
            top=B*b-2*lw*t
            cap=max(-low+2*uw*g,top+2*lw*g)
            need(x<=y and cap>=0 and low<=top)
            out.append((x+y,y-x,low,top,cap,uw,lw,h))
        return out

    def gradient(self,frame,sz):
        # For each i bound 2*A*(w+ - n+)*d(t+)/dz_i, up to a common
        # positive factor. Use separate enclosures of e.t and p.t.
        l,h=self.L,self.H
        z=[proj(q,p)for p in frame for q in self.box]
        if max(z)<=0:
            return [(0,0)]*3
        xl=min(max(0,proj(p,self.right)-k)-max(0,proj(p,self.left)+k) for p,k in zip(frame,sz))
        xh=max(max(0,proj(p,self.right)+k)-max(0,proj(p,self.left)-k) for p,k in zip(frame,sz))
        raw=[proj(p,self.right)-proj(p,self.left) for p in frame]
        xl=max(xl,min(0,min(q-2*k for q,k in zip(raw,sz))))
        xh=min(xh,max(0,max(q+2*k for q,k in zip(raw,sz))))
        if min(z)<0:
            xl,xh=min(0,xl),max(0,xh)
        a,b=div(min(z)*S,max(z)*S,l,h)
        out=[]
        for delta in self.effects:
            top=[proj(p,delta)for p in frame]
            side=[proj(t,delta)for t in self.box]
            c,d=div(min(side)*S,max(side)*S,l,h)
            aa,bb=times(a,b,c,d)
            u,v=div(min(top)*S**2-bb,max(top)*S**2-aa,l,h)
            m,n=times(xl,xh,u,v)
            out.append((self.base_area*m,self.base_area*n))
        return out

    def reduced(self,pinned):
        if not any(i in pinned for i in self.ids):
            return self
        t=self.raw
        slopes=[]
        for i,h in zip(self.ids,self.effects):
            if i in pinned:
                t=plus(t,tuple(pinned[i]*v for v in h))
                slopes.append(SMALL)
            else:
                slopes.append(h)
        return Piece(self.old,self.new,t,slopes,self.ids)


def lower(pieces,frame,sz):
    # Pairs include the symmetric cross terms of all products of convex
    # corner coefficients. Each product carries its own shared linear form.
    fields=[(f.base_area,f.ids,f.prepared(frame,sz))for f in pieces]
    result=None
    for i in range(4):
        for k in range(i+1):
            price={}
            x=0
            for area,ids,row in fields:
                p,r,v,w,h,ma,mb,g=row[i]
                q,s,u,t,b,n1,n2,f=row[k]
                x+=area*(p*(u if p>=0 else t)+q*(v if q>=0 else w)-r*b-s*h)
                a1=p*(n1 if p>=0 else n2)*area
                a2=q*(ma if q>=0 else mb)*area
                for vertex,j in zip(ids,range(3)):
                    price[vertex]=price.get(vertex,0)-2*(a1*f[j]+a2*g[j])
            aux=x-sum(map(abs,price.values()))
            if aux<0:
                return aux
            if result is None or aux<result:
                result=aux
    return result


def cut(pieces,frame,sizes):
    lo={}
    hi={}
    for p in pieces:
        for i,(x,y) in zip(p.ids,p.gradient(frame,sizes)):
            lo[i]=lo.get(i,0)+x
            hi[i]=hi.get(i,0)+y
    fixed={i:(-1 if v>=0 else 1) for i,v in lo.items() if v>=0 or hi[i]<=0}
    return [p.reduced(fixed)for p in pieces]


def prepare(j,on,reference,answers,exact):
    z=j.xyz
    need(np.array_equal(reference[:,:2],z[:,:2])and np.array_equal(on[:,:2],z[:,:2]))
    unit=math.lcm(2000000,*(float(v).as_integer_ratio()[1]for data in [z,on,reference]for v in data.ravel()))
    def encode(v):
        a,b=float(v).as_integer_ratio()
        return a*(unit//b)
    pieces=[]
    for ids in j.patch.tolist():
        x,y=tuple([encode(z[i,k])for i in ids]for k in (0,1))
        v,w,t=[make(x,y,[encode(arr[i,2])for i in ids])for arr in (z,on,reference)]
        if v==w:
            continue
        cols=[]
        for i in ids:
            d=0 if exact else unit//(2_000_000 if i in answers else 125_000)
            cols.append(make(x,y,[d*int(i==q)for q in ids])[:2]+(0,))
        pieces.append(Piece(v,w,t,cols,ids))
    need(pieces)
    return pieces,unit


def box(pieces,unit,domain,quota=2600,depth=13):
    radius=3 if domain=='square_3'else 1
    if domain in ('axis','five'):
        work=[(0,0,0,0,1,0,pieces)]
        if domain=='five':
            work.extend((x,x,y,y,1,0,pieces)for x,y in [(-1,0),(1,0),(0,-1),(0,1)])
    else:
        work=[(-radius,radius,-radius,radius,1,0,pieces)]
    cells=discarded=reduce=0
    lowest=None
    while work:
        a,b,c,d,m,k,state=work.pop()
        if domain=='disk_45'and (max(a,-b,0)**2+max(c,-d,0)**2>m*m):
            discarded+=1
            continue
        frame=[(x,y,m)for x in (b,a)for y in (c,d)]
        sizes=[sum(map(abs,p))for p in frame]
        cells+=1
        order=lower(state,frame,sizes)
        if order<0 and (k in (6,8,10,12)or a==b):
            state=cut(state,frame,sizes)
            order=lower(state,frame,sizes)
            reduce+=1
        if order<0:
            if cells>=quota or k>=depth or a==b:
                return dict(status='open',at=frame,cells=cells,reductions=reduce)
            for x,y in ((b+a,b*2),(a*2,b+a)):
                for s,t in ((2*c,c+d),(c+d,2*d)):
                    work.append((x,y,s,t,m*2,k+1,state))
        else:
            # x+y doubles the first factor, i,k + k,i doubles again.
            # projected area here is twice area in squared grid units.
            row=10**18*order//(8*S*S*unit**2*max(proj(p,p)for p in frame)*B)
            lowest=row if lowest is None else min(lowest,row)
    need(lowest is not None)
    return dict(status='covered',lower_pm=lowest,cells=cells,reductions=reduce,discarded=discarded)
