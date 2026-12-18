"""When a cell is tight, certify the worst value of whole vertex heights.

Every partial derivative is enclosed on the full height domain and the
full directional tile. Copied shared heights only if the sum is one-sided.
The subbox has lower dimension without multiplying individual samples.
"""
from lamp_proof import (D,dot,vdiff,add,metric,BITS,lift,trunc,Face,up,check)
from math import isqrt
from paths import need


class Derivative:
    def __init__(self,f):
        self.f=f
        self.vectors=[add(f.raw,metric(f.noise,c))for c in BITS]
        self.cases=[]
        self.lo=None
        self.hi=None
        for i,a in enumerate(self.vectors):
            for b in self.vectors[i:]:
                d=dot(a,b)
                self.lo=d if self.lo is None else min(d,self.lo)
                self.hi=d if self.hi is None else max(d,self.hi)
                self.cases.append([tuple(2*d*x-dot(a,h)*y-dot(b,h)*z
                    for x,y,z in zip(h,b,a)) for h in f.noise])
        self.lo=4*self.lo**3
        self.hi=4*self.hi**3

    def bounds(self,points):
        f=self.f
        low=[];high=[]
        for q,_,s in points:
            n=dot(f.n,q)
            w=dot(f.w,q)
            # w+ - n+, the sign carried by d/dheight of the loss reduction.
            low.append(max(max(0,w-s)-max(0,n+s),min(0,w-n-2*s)))
            high.append(min(max(0,w+s)-max(0,n-s),max(0,w-n+2*s)))
        low,high=min(low),max(high)
        need(high>=low)
        if self.lo<=0:
            return None
        s=[dot(raw,q)for raw in self.vectors for q,_,_ in points]
        if max(s)<=0 or low==high==0:
            return [(0,0)]*3
        out=[]
        for i in range(3):
            numbers=[dot(entry[i],q)for entry in self.cases for q,_,_ in points]
            first,last=min(numbers),max(numbers)
            t=trunc(first,self.hi if first>=0 else self.lo)-1
            u=trunc(last,self.lo if last>=0 else self.hi)+1
            terms=[low*t,low*u,high*t,high*u]
            if min(s)<0:
                terms.append(0)
            out.append((f.a*min(terms),f.a*max(terms)))
        return out


def forced(data,frame):
    low={}
    high={}
    invalid=set()
    pts=[lift(p)for p in frame]
    for d in data:
        limits=d.bounds(pts)
        if limits is None:
            invalid.update(d.f.verts)
            continue
        for i,(x,y)in zip(d.f.verts,limits):
            low[i]=low.get(i,0)+x
            high[i]=high.get(i,0)+y
    return {i:(-1 if a>=0 else 1)for i,a in low.items()
                              if i not in invalid and (a>=0 or high[i]<=0)}


def restrict(table,given):
    simple=[]
    for f in table:
        # Changing the center by an extremal height changes the raw normal by
        # the same linear contribution. All unaffected radii are kept.
        z=f.raw
        shifts=[]
        for i,v in zip(f.verts,f.noise):
            if i in given:
                z=add(z,tuple(given[i]*q for q in v))
                shifts.append((0,0,0))
            else:
                shifts.append(v)
        g=Face.__new__(Face)
        g.update(f.verts,f.n,f.w,f.a,z,shifts)
        simple.append(g)
    return simple


class Resolve:
    def __init__(self,table,u,disk=False,initial=5):
        self.table=table
        self.data=[Derivative(f)for f in table]
        self.u=u
        self.start=initial
        self.disk=disk
        self.accepted=[]
        self.visited=0
        self.cells=0

    def __call__(self,frame,lvl,d):
        if lvl<self.start:
            return
        self.visited+=1
        signs=forced(self.data,frame)
        if not signs:
            return
        simple=restrict(self.table,signs)
        r=check(simple,self.u,frame,depth=min(d,3),quota=58,bridge=True,level=lvl,disk=self.disk)
        self.cells+=r['cells']
        if r['status']=='covered':
            self.accepted.append((frame,signs))
            return r['lower_pm']
