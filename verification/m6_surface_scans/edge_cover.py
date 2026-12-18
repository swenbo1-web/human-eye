"""Certify partitions of the displacement space along actual, shared edges.

A branch carries extra necessary halfspaces on every triangle containing the
chosen edge. For a negative split either side may exclude the origin. Retain
negative supremum values. A full binary tree is required to prove exclusion.
Additional angular tangents may be proposed at arbitrary trial slopes. The
inequality itself and all decisions about pruning are rational.
"""
from heapq import heappush,heappop
from fractions import Fraction as F
import slope_closure as qc
from slope_closure import sc
from shade_ceiling import J,S,dist
from paths import need

sh=sc.sh
GRID=1000000


def constraints(b,f,route):
    # A question is (v,w,k). Test x_v-x_w <= k/GRID versus >=, both closed.
    tri=b.check.tri[f]
    ids=[i if b.caps.get(i,0)else -1 for i in tri]
    lines=[]
    for v,w,k,sign in route:
        need(all(type(n)is int for n in (v,w,k,sign))and v!=w and sign in (-1,1))
        need(v in b.caps and (w==-1 or w in b.caps))
        if v in ids and w in ids:
            u=ids.index(v)
            z=ids.index(w)
            lines.append((sign*GRID*((u==1)-(z==1)),sign*GRID*((u==2)-(z==2)),sign*k*b.L))
    return lines


def clip(points,line):
    u,v,k=line
    out=[]
    if not points:
        return []
    x=points[-1]
    p=u*x[0]+v*x[1]-k*x[2]
    for y in points:
        q=u*y[0]+v*y[1]-k*y[2]
        if p*q<0:
            out.append(sh.clean(*(q*a-p*t for a,t in zip(x,y))))
        if q<=0:
            out.append(y)
        x,p=y,q
    return sh.distinct(out)


def vertices(poly):
    # Convex hull of outward-rounded vertices. No origin for split branches.
    grid={(i,j)for x,y,d in poly for i in (x//d,-((-x)//d))for j in (y//d,-((-y)//d))}
    ordered=sorted(grid)
    if len(grid)<=2:
        return ordered
    def chain(order):
        seq=[]
        for x in order:
            while len(seq)>1 and sh.orientation(seq[-2],seq[-1],x)<=0:
                seq.pop()
            seq.append(x)
        return seq[:-1]
    return chain(ordered)+chain(reversed(ordered))


def domain(b,f,route,points,rounds=6):
    g=b.check
    t=g.tri[f]
    n,B,_,_=g.differentials[f]
    ell=[]
    for s in sc.sp.SIGNS:
        v=g.vertex(f,[g.d[i]+k*b.radii[i]for i,k in zip(t,s)])
        c=sc.sp.metric(n,B,v)
        if c is not None:
            ell.append(c)
    poly=[(*x,1)for x in sh.polygon([b.caps.get(i,0)for i in t],ell,b.L,rounds)]
    for line in constraints(b,f,route):
        poly=clip(poly,line)
    for x,y in points:
        if not poly:
            break
        need(type(x)is int and type(y)is int)
        for e in ell:
            line=sh.axis_ellipse(e,x,y)
            if any(line[0]*u+line[1]*v>line[2]*d for u,v,d in poly):
                poly=clip(poly,line)
                if not poly:
                    break
    return vertices(poly)


def cells(points):
    if len(points)==1:
        yield (points[0],)*3
    elif len(points)==2:
        yield points[0],points[1],points[1]
    else:
        work=[(0,len(points)-1)]
        while work:
            i,j=work.pop()
            if i+1<j:
                k=(i+j)//2
                yield points[i],points[k],points[j]
                work.extend([(i,k),(k,j)])


class Charge(qc.Quad):
    def __init__(self,b,f,cost,quad):
        super().__init__(b,f,cost,quad)
        self.top=None
        self.loc=None
        self.best=0

    def eval(self,p):
        if p in self.exact:
            return self.exact[p]
        n,cost,cos=sc.Piece.eval(self,p)
        val=cost+self.qval(p,p)
        for s,(mu,c,d,err)in zip(cos,self.data):
            lo,hi=sc.adj(s)
            val+=self.face*mu*(err-max(hi-c,d-lo)**2)
        if self.top is None or self.top<val:
            self.top=val
            self.loc=p
        return n,cost,cos

    def support(self,poly,tol,budget):
        queue=[]
        def add(nodes,depth):
            h,i=self.triangle(nodes)
            heappush(queue,(-h,depth,i,nodes))
        for row in cells([(x*J,y*J)for x,y in poly]):
            add(row,0)
        while -queue[0][0]>self.top+tol and self.calls<budget and queue[0][1]<28:
            cost,depth,i,tr=heappop(queue)
            x,y,z=tr[i],tr[i-2],tr[i-1]
            mid=tuple((a+b)//2 for a,b in zip(y,z))
            need(all(2*h==a+b for a,b,h in zip(y,z,mid)))
            add((x,y,mid),depth+1)
            add((x,z,mid),depth+1)
        return -queue[0][0]


def charge(b,quad,route,anchors,tol,budget,rounds):
    total=count=0
    estimates=[]
    need(len(anchors)==len(b.faces))
    for f,points in zip(b.faces,anchors):
        poly=domain(b,f,route,points,rounds)
        if not poly:
            return dict(empty=f),[]
        piece=Charge(b,f,b.price[f],quad[f])
        value=piece.support(poly,b.den*tol//10**12,budget)
        count+=piece.calls
        total+=value
        estimates.append((piece.loc,value,piece.top,piece.calls))
    h=b.central+F(total,b.den)
    return dict(upper_pm=-((-h*10**12)//1),tested=count),estimates


def certify(j,s,w,route,anchors,settings):
    b=sc.Bound(j,s,w)
    qc.force(b,qc.src.pc.ps.model(j,s).closure()['layers'])
    quad=qc.edges(b,w['curves'])
    return charge(b,quad,route,anchors,*settings)[0]


def audit(j,s,tree,route=()):
    if 'test'in tree:
        need(set(tree)=={'test','le','ge'}and len(tree['test'])==3)
        measures=[audit(j,s,tree[name],(*route,(*tree['test'],q)))for name,q in [('le',1),('ge',-1)]]
        return dict(tests=1+sum(m['tests'] for m in measures),
                    cells=sum(m['cells'] for m in measures),
                    upper_pm=max(m['upper_pm']for m in measures))
    check=certify(j,s,tree['price'],route,tree['anchors'],tree['settings'])
    need(check==tree['bound'])
    if 'empty'in check:
        return dict(tests=0,cells=0,upper_pm=0)
    need(check['upper_pm']<=21_000_000_000)
    return dict(tests=0,cells=check['tested'],upper_pm=check['upper_pm'])
