"""Independent, solver-free checker for the X / P reading gate.

Use normals formed by crossing actual endpoint differences. Rebuild quadratic
coefficients by polynomial interpolation. Rebuild the RMS estimate with edge
quadrature and use independent indexing for the 2^16 response assignments.
No calls to screen_proof, screen_fast or screen_split.
"""
from collections import Counter,defaultdict
from itertools import combinations,product
from fractions import Fraction as F
from math import isqrt,ceil,floor,lcm
import json,gzip
import numpy as np
from paths import need,hashed,encoded
from trajectory import dot
import prospect_protocol as pc
import proof_io as io

SPACE=1<<20
R=F(1,2000)
H=F(1,125)
BOUND=F(21,1000)
CAT=list(product((-1,1),repeat=3))


def double_check(j,ids):
    """Address and chart consistency. Does not authenticate a registration."""
    need(np.array_equal(j.tri[j.support],j.patch)and np.array_equal(j.free,np.where(~j.locked)[0]))
    need(j.xyz.shape==j.target.shape and np.array_equal(j.xyz[:,:2],j.target[:,:2]))
    need(all(np.isfinite(t).all()for t in (j.mm,j.xyz,j.target))and j.sign in (-1,1))
    chosen={int(u) for t in j.actual_faces for u in j.tri[t]if j.moving[u]and j.demand[u]>.03}
    cand=sorted(chosen,key=lambda u:(float(np.linalg.norm(j.mm[u,:2])),u))[:16]
    need(cand==ids==pc.window(j))
    need(not j.protected[j.free].any() and len(set(j.support))==len(j.support))
    return {int(f):tuple(map(int,j.tri[f]))for f in j.support}


class Exact:
    def __init__(self,j,ids):
        self.faces=double_check(j,ids)
        keys=set(i for t in self.faces.values()for i in t)
        self.bits={p:b for b,p in enumerate(ids)}
        need(0<len(self.bits)<=16 and set(ids)<=keys)
        self.sign=j.sign
        self.l=L=125*lcm(SPACE,*(F(float(a)).denominator for i in keys for a in (*j.xyz[i],j.target[i,2])))
        scaled=lambda a: F(float(a))*1000*L
        def z(a):
            v=scaled(a)
            need(v.denominator==1)
            return int(v)
        self.p={i:tuple(map(z,j.xyz[i]))for i in keys}
        self.d={i:(z(j.target[i,2])-self.p[i][-1])*j.sign for i in keys}
        self.basics=Counter()
        need(min(self.d.values())>=0)
        self.ranges={}
        for i in ids:
            center=F(float(j.target[i,2]))
            low=ceil((center-(H-R)/1000)*SPACE)
            high=floor((center+(H-R)/1000)*SPACE)
            ticks=list(range(low,high+1))
            need(len(ticks)>=4 and ticks==pc.ps.alphabet(j,i))
            step=sorted(j.sign*(F(a,SPACE)-center)*1000 for a in ticks)
            need(all(-H<=a-R<a+R<=H for a in step))
            half=len(step)//2
            # The most favorable response endpoint in either half, followed
            # by the unfavorable +/- measurement half-width.
            self.ranges[i]=[(u[0]+R,u[-1]-R)for u in (step[:half],step[half:])]
        self.caps={int(v):min(F(3,5),F(self.d[v],L)+(H-2*R if v in ids else -H))for v in j.free}
        need(len(self.caps)>0 and min(self.caps.values())>0)
        self.cache={}

    def normal(self,t,d):
        return io.chart_normal({i:(*self.p[i][:2],self.p[i][2]+self.sign*a)for i,a in zip(t,d,strict=True)},t)

    def quadratic(self,t,err):
        k=t,err
        if k in self.cache:
            return self.cache[k]
        n=io.chart_normal(self.p,t)
        target=self.normal(t,[self.d[i]+int(e*self.l)for i,e in zip(t,err,strict=True)])
        need(all((x*self.l).denominator==1 for x in err))
        if dot(n,target)<=0:
            return
        def q(x,y):
            w=self.normal(t,(0,x,y))
            return dot(n,target)**2*dot(w,w)-dot(w,target)**2*dot(n,n)
        a,b,c,d=q(1,0),q(-1,0),q(0,1),q(0,-1)
        xx,xy,yy=(a+b)//2,(q(1,1)-a-c)//2,(c+d)//2
        x,y=(b-a)//4,(d-c)//4
        need(q(3,-2)==9*xx-12*xy+4*yy-6*x+4*y)
        if xx<=0 or xx*yy<=xy*xy:
            return
        self.cache[k]=(xx,xy,yy,x,y)
        return self.cache[k]

    def support(self,coeff,i,k):
        """Strict outward rounding and an independent discriminant check."""
        a,b,c,u,v=coeff
        d=a*c-b*b
        z=(i*c-k*b)*u+(k*a-i*b)*v
        r=(u*u*c-2*u*v*b+v*v*a)*(i*i*c-2*i*k*b+k*k*a)
        w=isqrt(r)+1
        need((w-1)**2<=r<w*w and w+z>=0)
        self.basics['ellipses']+=1
        return F(w+z,d*self.l)

    def bank(self,t,label):
        groups=defaultdict(list)
        for signs in CAT:
            err=[]
            for i,h in zip(t,signs,strict=True):
                if i not in self.bits:
                    err.append(H*h)
                elif label is None:
                    err.append((H-2*R)*h)
                else:
                    err.append(self.ranges[i][label[i]][int(h>0)])
            key=tuple(h for i,h in zip(t,signs)if i in self.bits)
            g=self.quadratic(t,tuple(err))
            groups[key]
            if g is not None:
                groups[key].append(g)
        need(all(groups.values()))
        return list(groups.values())

    def angular(self,cut):
        t=self.faces[cut[0]]
        need(F(cut[-1])>=0)
        if len(cut)==4:
            _,a,b,w=cut
            need(type(a)is int and type(b)is int)
            h=max(min(self.support(g,a,b) for g in group) for group in self.bank(t,None))
        else:
            _,idx,x,y,w=cut
            need(sum(i in self.bits for i in t)<=1 and type(idx)is int and 0<=idx<=7)
            # For one pending corner, the released center's translation at
            # that corner can be chosen at both others throughout the small box.
            eps=R if set(t)&set(self.bits)else H
            A,B,C,D,E=self.quadratic(t,tuple(z*eps for z in CAT[idx]))
            L=self.l
            i,k=round(F(x)*L),round(F(y)*L)
            a,b=F(A*i+B*k-D,L**11),F(B*i+C*k-E,L**11)
            h=F(A*i*i+2*B*i*k+C*k*k,2*L**12)
        return dict(zip(t,(-a-b,a,b))),h,F(w)

    def labels(self,grouped):
        # Enumerate in reversed bit order and accumulate in Python integers.
        costs=[0]*(1<<len(self.bits))
        for f,rows in grouped.items():
            t=self.faces[f]
            dest=[i for i in t if i in self.bits]
            h=sum(F(q[-1])*q[1]for q in rows)
            u=sum(F(q[-1])*q[2]for q in rows)
            c=lcm(h.denominator,u.denominator)
            a,b=int(h*c),int(u*c)
            # A different order than the face-local table.
            table={}
            for flags in product((0,1),repeat=len(dest)):
                assignment=dict(zip(dest,flags))
                ways=[]
                for group in self.bank(t,assignment):
                    bound=min(self.support(g,a,b) for g in group)/c
                    if len(rows)>1:
                        z=sum(F(w)*min(self.support(g,i,k)for g in group)for _,i,k,w in rows)
                        bound=min(bound,z)
                    ways.append(bound)
                table[flags]=ceil(max(ways)*10**14)
            bits=[len(self.bits)-1-self.bits[i]for i in dest]
            for k in range(len(costs)):
                costs[k]+=table[tuple((k>>idx)&1 for idx in bits)]
        self.basics['assignments']+=len(costs)
        return F(max(costs),10**14)

    def rms(self,candidate):
        L=self.l
        p={i:round(F(a)*L)for i,a in zip(self.caps,candidate,strict=True)}
        d=self.d
        res={i:z-p.get(i,0)for i,z in d.items()}
        left=base=size=0
        intervals=[]
        for tri in self.faces.values():
            n=io.chart_normal(self.p,tri)
            t=self.normal(tri,[d[i]for i in tri])
            r=isqrt(dot(t,t))
            if any(i in self.bits for i in tri):
                roofs=[self.normal(tri,[d[i]+int((H-R)*L)*b*(i in self.bits)for i,b in zip(tri,a)])
                       for a in CAT]
                high=1+isqrt(max(dot(k,k)for k in roofs))
                low=max(n[2],min(dot(w,t)for w in roofs)//(1+r))
                need(all(low**2<=dot(w,w)<high**2 for w in roofs))
            else:
                low,high=r,r+1
            size+=low
            for i,k in combinations(tri,2):
                u=res[i]+res[k]
                v=d[i]+d[k]
                left+=u*u*low
                base+=v*v*low
            intervals.append((tri,low,high))
        divisor=isqrt(12*left*size)
        scale=10**9
        beta=max(1,isqrt(base*scale**2//left))
        error=0
        gain=defaultdict(int)
        for tri,a,b in intervals:
            trial=defaultdict(int)
            for i,k in combinations(tri,2):
                u=res[i]+res[k]
                trial[i]+=u
                trial[k]+=u
                e=abs((d[i]+d[k])*scale-u*beta)+sum(int((H-R)*L)*scale for v in (i,k)if v in self.bits)
                error+=b*e*e
            for i,t in trial.items():
                gain[i]+=max(a*t,b*t)
        return {i:F(gain[i],divisor)for i in p},F(error,2*beta*scale*L*divisor)

    def verdict(self,receipt):
        w=receipt['weights']
        terms,upper=self.rms(w['probe'])
        fee=F(w['budget'])
        need(fee>=0)
        upper+=16*fee
        added=F(0)
        grouped=defaultdict(list)
        for cut in w['cuts']:
            row,h,price=self.angular(cut)
            if len(cut)==4:
                grouped[cut[0]].append(cut)
                added+=price*h
            else:
                upper+=price*h
            for i,x in row.items():
                if i in terms:
                    terms[i]-=x*price
        upper+=sum(max(F(0),t-fee)*self.caps[v]for v,t in terms.items())
        if receipt['split']:
            added=min(added,self.labels(grouped))
        self.basics['cuts']+=len(w['cuts'])
        return upper+added


def unpack(file,digest):
    payload=file.read_bytes()
    need(hashed(payload)==digest)
    data=json.loads(gzip.decompress(payload))
    return data


def check(chart,sig,screen,digest):
    a=io.unbox(chart,sig)
    q=unpack(screen,digest)
    need(a['ordered']==q['order']and sorted(a['ordered'])==sorted(q['records'])and sig==q['chart'])
    verified={}
    basis=Counter()
    for k in a['ordered']:
        j=pc.job(a,k)
        item=q['records'][k]
        ids=item['nodes']
        double_check(j,ids)
        if k in q['stopped']:
            need(item['outcome']=='omit_only_this_list')
            arithmetic=Exact(j,ids)
            bound=arithmetic.verdict(item['receipt'])
            need(0<=bound<=BOUND and ceil(bound*10**9)==item['bound_pm'])
            basis+=arithmetic.basics
            verified[k]=ceil(bound*10**9)
        else:
            need(item['outcome']=='undetermined'and item['receipt']is None and item['bound_pm']is None)
    need(list(verified)==q['stopped'])
    return dict(bounds_pm=verified,checks=basis,present=len(a['ordered']),stopped=len(verified))
