"""Weight the uncertain triangle before reducing the pixel objective.

The new camera term is movement of the projected edges. With fixed image
rows only the two heights of an edge move its horizontal intercept. This
allows a certificate without a full-frame loss for each uncertain vertex.
"""
from fractions import Fraction as F
import math,itertools
import sensor_projection as sp
import numpy as np
import lamp_proof as lp
from paths import need
import rig_proof as rp

S=10**12
ZERO=F(0)
D=sp.D
Q=rp.Q


def integrate(a,c,ctx):
    low,bot,high,top=ctx.s.box
    accum=[ZERO,ZERO]
    for row,x,y,length in sp.strip(a,c):
        if bot<=row<top:
            start,end=sp.nonzero_line(x,y,low,high)
            v0,v1=ctx.prefix[row-bot][start-low]
            accum[0]+=length*v0
            accum[1]+=length*v1
            for col in range(start,end):
                weight=sp.partial(x,y,col)*length
                p,q=ctx.image[row-bot][col-low]
                accum[0]+=weight*p
                accum[1]+=weight*q
    return [math.floor(t)for t in accum]


def nearby(x,y,s,r):
    if x==y:
        return int(abs(x-s)<r)
    lo,hi=min(x,y),max(x,y)
    return max(0,min(hi,s+r)-max(lo,s-r))/(hi-lo)


class Ramp:
    """Integral of the field to the left of one projected rising edge."""
    def __init__(self,ctx,i,j):
        self.n=ctx.n
        s=ctx.s
        self.r=s.rad
        a,b=s.xy[i],s.xy[j]
        self.lips=[]
        self.jumps=[]
        low,bot,high,top=s.box
        self.data=np.zeros((self.n+1,self.n+1,2),object)
        if a[1]==b[1]:
            return
        need(a[1]<b[1])
        if self.r:
            def shifted(c,k):
                return (c[0]+ctx.axis*F(2*k-self.n,self.n),c[1])
            for u,v in itertools.product(range(self.n+1),repeat=2):
                self.data[u,v]=integrate(shifted(a,u),shifted(b,v),ctx)
        else:
            self.data[:]=integrate(a,b,ctx)
            return
        # Endpoint oscillation on a bin, plus a Jensen defect bound
        # for the kinks of the integrated (piecewise constant) field.
        for row,x,y,len0 in sp.strip(a,b):
            if bot<=row<top:
                A=max(low,math.floor(min(x,y)-self.r))
                B=min(high,math.ceil(max(x,y)+self.r))
                if A>=B:
                    continue
                line=ctx.image[row-bot]
                def seek(col):
                    return line[col-low]if low<=col<high else (0,0)
                v=(max(row,a[1])+min(row+1,b[1]))/F(2)
                eta=(v-a[1])/(b[1]-a[1])
                span=2*self.r/self.n*len0
                self.lips.append((span*(1-eta),span*eta,line[A-low:B-low]))
                for col in range(A,B+1):
                    d=nearby(x,y,col,self.r)
                    if d:
                        p,q=seek(col)
                        r,t=seek(col-1)
                        self.jumps.append((len0*d*self.r/(2*self.n),p-r,q-t))
        need(all(type(x)is F and type(y)is F for x,y,_ in self.lips))

    def bound(self,rat):
        a,b=rat
        first=second=dev=ZERO
        for h,k,values in self.lips:
            biggest=max(abs(a*u+b*v)for u,v in values)
            first+=biggest*h
            second+=biggest*k
        for m,u,v in self.jumps:
            dev+=m*abs(a*u+b*v)
        # Numerators, in pixel-weight units of (a+b)/D.
        return math.ceil(first),math.ceil(second),math.ceil(dev)


def weights(dat,L,n):
    grid=list(itertools.product(range(-n,n+1,2),repeat=3))
    f=dat
    hi=[]
    lo=[]
    for ray in L:
        a,b=rp.bounds(f,grid,n,ray)
        lo.append(a)
        hi.append(b)
    # Bound the oscillation of signed and clipped normalized dot products
    # alike on any one knot bin, with other variables held fixed.
    e=[rp.ceil(2*436*(math.isqrt(lp.dot(t,t)*Q*Q)+1),100*n*f.raw[2])for t in f.noise]
    return np.array(lo,object).T,np.array(hi,object).T,e


class Balance:
    def __init__(self,sensor,aft,L,n):
        need(2<=n<=12 and type(n)is int and len(L)==2)
        self.s=s=sensor
        need(aft in (1,2))
        self.L=L
        self.n=n
        self.axis=F(sp.VIEW[s.view][1])*640/sp.SCALE/125000
        self.start=start=s.exposure(0,L)
        self.end=after=s.exposure(aft,L)
        rows=sp.diff(start,after)
        self.image=[rows[v*s.cols:(v+1)*s.cols]for v in range(s.rows)]
        self.prefix=[]
        for line in self.image:
            prefix=[(0,0)]
            for x,y in line:
                a,b=prefix[-1]
                prefix.append((a+x,b+y))
            self.prefix.append(prefix)
        self.base=np.array(start,object).T@np.array(start,object)-np.array(after,object).T@np.array(after,object)
        self.cache={}
        self.ids=[]
        self.grid=list(itertools.product(range(n+1),repeat=3))
        self.incidence=[]
        self.table=[]
        self.values=[]
        self.rings=[]
        co=s.row[5]
        vertices=set(v for f in s.mesh for v in f)
        scale=math.lcm(125000,*(float(x).as_integer_ratio()[1]for x in co.ravel()))
        hidden=sp.mb.mesh(co,vertices,scale)
        for f in s.mesh:
            terms=[]
            for q,r in sp.cycle([0,1,2]):
                i,j=f[q],f[r]
                sig=1
                if s.xy[i][1]>s.xy[j][1]:
                    i,j=j,i
                    q,r=r,q
                    sig=-1
                if (i,j)not in self.cache:
                    self.cache[i,j]=Ramp(self,i,j)
                terms.append((sig,q,r,self.cache[i,j]))
            data=np.zeros((len(self.grid),2),object)
            for sig,q,r,edge in terms:
                u=[g[q]for g in self.grid]
                v=[g[r]for g in self.grid]
                data+=sig*edge.data[u,v]
            # Include even a face with zero footprint at all knots. A
            # moving edge can cross a pixel boundary strictly inside a bin.
            tri=tuple(tuple(hidden[x])for x in f)
            raw=sp.mb.graph(hidden,f)
            basis=[]
            for i in range(3):
                a=[list(p)for p in tri]
                a[i][-1]+=scale//125000
                basis.append(lp.vdiff(lp.det(*a),raw))
            shape=type('Field',(),{'raw':raw,'noise':basis})()
            self.incidence.append(f)
            self.table.append(weights(shape,L,n))
            self.values.append(data)
            self.rings.append(terms)
        self.memo={}

    def rates(self,t):
        if t not in self.memo:
            a,b=t
            z=a+b
            reports={e:e.bound(t)for e in self.cache.values()}
            costs=[]
            for (_,_,e),sides in zip(self.table,self.rings):
                y=[6*z]*3
                # Three edge truncations are < 3 units. Different
                # rounded nodes may augment a bin's oscillation by < 6.
                d=3*z
                for _,i,j,edge in sides:
                    u,v,w=reports[edge]
                    d+=w
                    y[i]+=u
                    y[j]+=v
                # Each weight is in 1/D. A transfer from the height
                # matrix to the radiance matrix pays its covariance.
                costs.append(436*Q*d+25*lp.dot(y,e))
            self.memo[t]=sum(costs)
        return self.memo[t]

    def matrix(self,x,y):
        a=np.array([x.numerator,x.denominator-x.numerator],object)
        b=np.array([y.numerator,y.denominator-y.numerator],object)
        h=x.denominator*y.denominator
        need(F(0)<=x<=y<=1)
        base=int(a@self.base@b)
        # Start/end rounding changes each of the two quadratic errors
        # by at most 4.36*4/D. No perturbation of the target is hidden.
        fixed=(base-40*D*self.s.size*h)*S//(D*D*h)
        # An independent coordinate's oscillations give |cov| <= uv/4
        # by bounded martingale differences. Kinks are paid additionally.
        err=self.rates(tuple(a))*sum(b)+self.rates(tuple(b))*sum(a)
        fixed-=rp.ceil(err*S,100*D*Q*h)
        costs=[]
        for table,(lo,hi,_)in zip(self.values,self.table,strict=True):
            wa=table@a
            wb=table@b
            # Use the upper or lower target enclosure after weighting
            # by the signed footprint at this node. No assumption that
            # all rays of a blend light a triangle on the same side.
            first=np.maximum(wa*(lo@b),wa*(hi@b))
            second=np.maximum(wb*(lo@a),wb*(hi@a))
            costs.append(-(first+second)*S//(D*Q*h))
        return fixed,np.array(costs,object)

    def check(self,x,y,rates):
        fixed,components=self.matrix(x,y)
        amount=self.n*fixed
        prices=sp.ms.io.unpack(rates,'<i8').reshape((len(components),3)).tolist()
        correct={}
        domain=np.array(self.grid,object)*2-self.n
        for ids,pos,r in zip(self.incidence,components,prices,strict=True):
            amount+=min(pos*self.n-domain@np.array(r,object))
            for i,k in zip(ids,r):
                correct[i]=correct.get(i,0)+k
        return amount//self.n-sum(abs(v)for v in correct.values())
