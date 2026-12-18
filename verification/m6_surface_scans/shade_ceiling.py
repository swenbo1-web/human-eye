"""A joint impossibility witness for robust geometry and frontal radiance.

Free axial heights are continuous. Discard folds, finite encodings, total
dose, visibility and collision tests for an *outer* bound. Keep per-vertex
signs/caps, robust normals, a finite collection of material illumination
conditions, and one RMS tangent at an admissible target. No LP at verification.
"""
from math import isqrt
from fractions import Fraction as F
from heapq import heappush,heappop
import lighting_sources as src
import slope_hull as sh
import screen_proof as sp
import reading_close as rc
import agreement_bound as ab
from paths import need
from trajectory import dot

J=1<<28
S=10**12
M=10**12
O=(0,0)


def cosine(n,ray):
    """The closed interval [k,k+1]/S covers the signed cosine."""
    h=S*dot(n,ray)
    a=isqrt(h*h//(dot(n,n)*dot(ray,ray)))
    return a if h>=0 else -a-1


def adj(c):
    return max(0,c),max(0,c+1)


def dist(a,b):
    return sum((x-y)**2 for x,y in zip(a,b))


class Piece:
    """Upper hull of a blend of clipped, normalized direct irradiances."""
    def __init__(self,D,f,price):
        self.N,(self.U,self.V),_,_=D.check.differentials[f]
        L=self.L=D.L
        self.penalty=tuple(2*L*S*S*w for w in price)
        self.face=self.N[2]*J
        self.den=self.face**2
        self.lamps=[]
        self.exact={}
        self.data=[]
        self.best=0
        self.calls=0
        for ray,h,mu in D.images:
            a,b=adj(cosine(self.N,ray))
            Z=D.check.vertex(f,[h[i]for i in D.check.tri[f]])
            c,d=adj(cosine(Z,ray))
            err=max((a-d)**2,(b-c)**2)
            self.data.append((mu,c,d,err))
            self.lamps.append(ray)

    def eval(self,p):
        if p in self.exact:
            return self.exact[p]
        a,b=p
        n=(self.N[0]*J+self.U[0]*a+self.V[0]*b,self.N[1]*J+self.U[1]*a+self.V[1]*b,self.face)
        cost=-dot(self.penalty,p)
        cos=[cosine(n,q)for q in self.lamps]
        val=cost
        for v,(mu,c,d,err) in zip(cos,self.data):
            lo,hi=adj(v)
            # Used only to guide stopping and never subtracted from a bound.
            val+=self.face*mu*(err-max(hi-c,d-lo)**2)
        if val>self.best:
            self.best=val
        r=(n,cost,cos)
        self.exact[p]=r
        return r

    def triangle(self,nodes):
        """Bound via a scalar tangent + signed interpolant + convex hull.

        For s=l.n/|n| and unit l, |D2s[h,h]| <= 2 |h|^2/|n|^2.
        Interpolate s first. ReLU is convex for upper bounds; for a lower
        bound retain its signed input instead. Polarize the remainder to
        bound the quadratic by its largest Bernstein coefficient.
        """
        self.calls+=1
        data=[self.eval(t) for t in nodes]
        normals,costs,values=zip(*data)
        v=list(costs)
        extra=0
        for (mu,c,d,err),s in zip(self.data,zip(*values)):
            a=sum(max(h,0)for h in s)//3-c
            const=err+a*a+2*a*(d if a>=0 else c)
            factor=self.face*mu
            extra+=factor*2*abs(a)*S
            for i,h in enumerate(s):
                v[i]+=factor*(const-2*a*(h if a>=0 else max(0,h+1)))
        upper=max(v)
        longest=(-1,-1)
        for i in range(3):
            p,q=i-2,i-1
            gap=dist(normals[p],normals[q])
            longest=max(longest,(gap,i))
            # coef=(v[p]+v[q]+extra*gap/den)/2 rounded up.
            upper=max(upper,-((-(v[p]+v[q])*self.den-extra*gap)//(2*self.den)))
        return upper,longest[1]

    def search(self,poly,tol,budget):
        heap=[]
        def add(nodes,depth):
            upper,i=self.triangle(nodes)
            heappush(heap,(-upper,depth,i,nodes))
        for a,b in zip(poly,poly[1:]+poly[:1]):
            add((O,tuple(v*J for v in a),tuple(v*J for v in b)),0)
        while -heap[0][0]>self.best+tol and self.calls<budget and heap[0][1]<28:
            upper,depth,i,nodes=heappop(heap)
            x,y,z=nodes[i],nodes[i-2],nodes[i-1]
            mid=tuple((a+b)//2 for a,b in zip(y,z))
            need(all(2*h==a+b for a,b,h in zip(y,z,mid)))
            add((x,y,mid),depth+1)
            add((x,z,mid),depth+1)
        return max(0,-heap[0][0])


class Bound:
    def __init__(self,j,ans,witness):
        m=src.pc.ps.model(j,ans)
        job=m.jobs[0]
        G=self.check=sp.Check(job,[])
        self.L=L=G.L
        self.den=2*L*L*S*S*M*J
        self.ids=job.free.tolist()
        self.nominal={i:d for i,d in G.d.items()}
        self.radii=eps={i:G.unit*(1 if i in ans else 16)for i in G.d}
        self.caps={i:min(3*L//5,G.d[i]-eps[i])for i in self.ids}
        need(min(self.caps.values())>0 and len(witness['probe'])==len(self.ids))
        need(set(G.tri)==set(job.support.tolist()))
        self.faces=job.actual_faces.tolist()
        need(sorted(self.faces)==sorted(f for f,t in G.tri.items()if set(t)&set(self.ids)))
        # This particular full field only affects the RMS tangent. Its
        # admissibility is verified independently of the lamp scenarios.
        ctx,_=rc.context(m.jobs,list(ans),src.pc.ps.rt.R,0,witness['goal'])
        stress=ctx.jobs[0]
        for i,d in G.d.items():
            y=(F(float(stress.target[i,2]))-F(float(j.xyz[i,2])))*1000*L*j.sign
            need(abs(y-d)<=eps[i] and (i not in self.caps or y>=self.caps[i]))
        self.bias,self.grad=ab.tangent(stress,self.ids,dict(zip(self.ids,witness['probe'])))
        self.images=[]
        for a in witness['images']:
            ray=tuple(a['point'])
            x,y,z=ray
            need(all(type(t)is int for t in ray)and z>0 and max(abs(x),abs(y))<=3*z)
            h=G.d.copy()
            points=a['samples']
            need(len(dict(points))==len(points))
            for i,s in points:
                need(type(i)is int and type(s)is int and s in (-1,1)and i in G.d)
                h[i]+=s*eps[i]*j.sign
            mu=round(a['weight']*M)
            need(mu>=0)
            self.images.append((ray,h,mu))
        need(len(witness['face'])==len(self.faces)and self.images)
        self.price={f:tuple(round(a*M)for a in w)for f,w in zip(self.faces,witness['face'])}
        self.central=self.bias
        for f,(x,y) in self.price.items():
            for i,p in zip(G.tri[f],(-x-y,x,y)):
                if i in self.grad:
                    self.grad[i]+=F(p,M)
        self.central+=sum(F(self.caps[i],L)*max(0,p)for i,p in self.grad.items())

    def domain(self,f,steps):
        G=self.check
        t=G.tri[f]
        n,B,_,_=G.differentials[f]
        curves=[]
        for s in sp.SIGNS:
            v=G.vertex(f,[G.d[i]+k*self.radii[i]for i,k in zip(t,s)])
            c=sp.metric(n,B,v)
            if c is not None:
                curves.append(c)
        return sh.polygon([self.caps.get(i,0)for i in t],curves,self.L,steps)

    def certify(self,tol_pm=1000000,budget=1024,steps=6):
        details={}
        cost=0
        for f in self.faces:
            p=Piece(self,f,self.price[f])
            hull=self.domain(f,steps)
            upper=p.search(hull,self.den*tol_pm//10**12,budget)
            cost+=upper
            details[f]=dict(upper_pm=-((-upper*10**12)//self.den),hull=len(hull),
                            calls=p.calls,nodes=len(p.exact))
        value=self.central+F(cost,self.den)
        return dict(upper_pm=-((-value*10**12)//1),central_pm=-((-self.central*10**12)//1),
                    tested=sum(d['calls']for d in details.values()),faces=details)
