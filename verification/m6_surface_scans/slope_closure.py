"""Exact replay of edge-moment dual transfers.

Let x_v be axial travel in millimetres and D_ab = x_a - x_b. A signed
transfer adds p*D_ab^2 on one triangle and subtracts it on another.
Check that both expressions have the same two endpoints. Zero-cap
vertices all have x_v=0, so they may share a displacement anchor. The
triangles still have separate normal, radiance, and area coefficients.
Only an outer relaxation is used. Satisfying it never permits a move.
"""
from fractions import Fraction as F
import shade_ceiling as sc
from shade_ceiling import S,J,M,dist
import lighting_sources as src
from paths import need

SIDES=((0,1),(0,2),(1,2))


def force(b,layers):
    for layer in layers:
        for node,(f,code) in layer.items():
            G=b.check
            ids=G.tri[f]
            n,(u,v),_,_=G.differentials[f]
            bits=sc.sp.SIGNS[code%8]
            t=G.vertex(f,[G.d[x]+bit*b.radii[x]for x,bit in zip(ids,bits)])
            c=sc.dot(n,t)
            z=sc.dot(n,n)
            gradient=[q*z-p*c for p,q in zip(n,t)]
            a,d=sc.dot(u,gradient),sc.dot(v,gradient)
            free=[b.caps.get(x,0)>0 for x in ids]
            need(c>0 and int(node)in ids and not all(free)and b.caps[int(node)]>0)
            need(all(h<=0 or not move for move,h in zip(free,[-a-d,a,d])))
        for node in layer:
            i=int(node)
            b.central-=F(b.caps[i],b.L)*max(0,b.grad[i])
            b.caps[i]=0


def edges(b,curves):
    q={f:[0,0,0]for f in b.faces}
    def apply(slot,price):
        index,side=slot
        need(type(index)is int and type(side)is int and 0<=index<len(b.faces)and 0<=side<3)
        f=b.faces[index]
        q[f][side]+=price
        seq=b.check.tri[f]
        return sorted(i if b.caps.get(i,0)else -1 for i in (seq[x]for x in SIDES[side]))
    for slot,peer,h in curves:
        p=round(h*M)
        left=apply(slot,p)
        right=apply(peer,-p)
        need(left==right,'edge mismatch')
    return q


class Quad(sc.Piece):
    def __init__(self,b,f,cost,quadratic):
        super().__init__(b,f,cost)
        self.scale=tuple(-2*S*S*v for v in quadratic)
        self.top=0

    def qval(self,x,y):
        # Polar form. Each coordinate is in units of 1/(L*J).
        a,b=self.scale[:2]
        c=self.scale[2]
        r=a*x[0]*y[0]+b*x[1]*y[1]+c*(x[0]-x[1])*(y[0]-y[1])
        return -((-r)//J)

    def eval(self,p):
        seen=p in self.exact
        n,cost,cos=super().eval(p)
        if not seen:
            val=cost+self.qval(p,p)
            for v,(mu,c,d,err)in zip(cos,self.data):
                lo,hi=sc.adj(v)
                val+=self.face*mu*(err-max(hi-c,d-lo)**2)
            self.top=max(self.top,val)
            self.best=self.top
        return n,cost,cos

    def triangle(self,nodes):
        self.calls+=1
        normals,costs,values=zip(*(self.eval(t)for t in nodes))
        v=list(costs)
        extra=0
        for (mu,c,d,err),s in zip(self.data,zip(*values)):
            a=sum(max(h,0)for h in s)//3-c
            const=err+a*a+2*a*(d if a>=0 else c)
            factor=self.face*mu
            extra+=factor*2*abs(a)*S
            for i,h in enumerate(s):
                v[i]+=factor*(const-2*a*(h if a>=0 else max(0,h+1)))
        upper=max(h+self.qval(x,x)for h,x in zip(v,nodes))
        longest=(-1,-1)
        for i in range(3):
            p,q=i-2,i-1
            gap=dist(normals[p],normals[q])
            longest=max(longest,(gap,i))
            cross=-((-(v[p]+v[q])*self.den-extra*gap)//(2*self.den))
            upper=max(upper,cross+self.qval(nodes[p],nodes[q]))
        return upper,longest[1]


def charge(b,q,tol,budget,rounds):
    total=0
    cells=0
    parts=[]
    for f in b.faces:
        p=Quad(b,f,b.price[f],q[f])
        hull=b.domain(f,rounds)
        cost=p.search(hull,b.den*tol//10**12,budget)
        total+=cost
        cells+=p.calls
        parts.append((f,cost,p.calls,p.best,len(hull)))
    bound=b.central+F(total,b.den)
    return dict(upper_pm=-((-bound*10**12)//1),tested=cells,settings=[tol,budget,rounds]),parts


def certify(j,ans,w,tol=12000,budget=16000,rounds=8):
    b=sc.Bound(j,ans,w)
    layers=src.pc.ps.model(j,ans).closure()['layers']
    force(b,layers)
    q=edges(b,w['curves'])
    return charge(b,q,tol,budget,rounds)[0]
