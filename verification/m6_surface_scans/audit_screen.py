"""Rebuild supports independently, without a solver.

Checks include every retained slope, equality group, a second derivation of
the ellipsoid via centered finite differences, exhaustive labels rather than
bucket elimination, and the area norm using the three edge midpoints.
"""
from fractions import Fraction as F
from collections import defaultdict
from itertools import product,combinations
import math
import numpy as np
from paths import need
from trajectory import dot
import proof_io as io
import early_verify as ev
import normal_bound as nb
import shared_reading as sr
from shared_reading import az,fb,af
import energy_window as ew
import lattice_audit
from lattice import GRID,integer

TICK=1<<20
PULSE=F(1,125)
SMALL=F(1,2000)


def widths(j,m,asked,window):
    need(j.sign in (-1,1)and set(m.initial)==set(j.free.tolist()))
    need(set(asked)<=set(window)and set(m.future)==set(window)-set(asked))
    need(set(j.support.tolist())==set(m.original_rows))
    need(set(m.base)==set(j.patch.ravel().tolist()))
    ranges={}
    for i,p in m.base.items():
        need(all(F(a,m.unit)==F(float(b))for a,b in zip(p,j.xyz[i],strict=True)))
        z0=F(float(j.target[i,2]))
        width=SMALL if i in window else PULSE
        if i in window:
            lo=z0-(PULSE-SMALL)/1000
            hi=z0+(PULSE-SMALL)/1000
            start=math.ceil(TICK*lo)
            last=math.floor(TICK*hi)
            values=list(range(start,last+1))
            need(values==az.pc.ps.alphabet(j,i))
        if i in asked:
            need(type(asked[i])is int and asked[i]in values)
            a=b=z=F(asked[i],TICK)
        elif i in window:
            z=z0
            a,b=F(start,TICK),F(last,TICK)
        else:
            z=a=b=z0
        need(F(m.nominal[0][i],m.unit)==z)
        need(F(m.pulses[i]*1000,m.unit)==(SMALL if i in asked else PULSE))
        terms=[a*m.unit,b*m.unit,width*m.unit/1000]
        need(all(t.denominator==1 for t in terms))
        ranges[i]=tuple(map(int,terms))
        if i in m.initial:
            high=max((t-F(float(j.xyz[i,2])))*j.sign*1000 for t in (a,b))-width
            need(m.vertex[i]>=min(F(3,5),high)and 0<m.vertex[i]<=F(3,5))
    return ranges


def slopes(m,ranges,steps):
    joined={int(f)for row in m.joins for f in row}
    parents={v:v for v in m.base}
    def merge(tri):
        old={parents[i]for i in tri}
        for i,r in parents.items():
            if r in old:
                parents[i]=min(old)
    def universal(tri,z):
        # A physical realization of z up to a common shift exists if the
        # three intervals of allowed mean shifts intersect. Differences are
        # worst when two distinct centers attain opposite extremes.
        lo=[ranges[i][1]-ranges[i][2]-k for i,k in zip(tri,z)]
        hi=[ranges[i][0]+ranges[i][2]-k for i,k in zip(tri,z)]
        need(all(lo[i]<=hi[l]for i in range(3)for l in range(3)if i!=l))
    for f,(tri,n,rows)in m.original_rows.items():
        need(tri==m.jobs[0].tri[f].tolist()and n==io.chart_normal(m.base,tri)and n[-1]>0)
        if f not in m.rows:
            continue
        t,a,faces=m.rows[f]
        need(t==tri and a==n)
        for normal,z in faces:
            universal(tri,z)
            need(normal==io.chart_normal({i:(*m.base[i][:2],v)for i,v in zip(tri,z)},tri))
        if f in m.parallel and f not in joined:
            universal(tri,[m.base[i][2]for i in tri])
            merge(tri)
    for batch in m.joins:
        for key,record in batch.items():
            f=int(key)
            tri,n,rows=m.rows[f]
            i=record[0]
            need(i in tri and len({parents[k]for k in tri if k!=i})==1)
            vals=[ev.vl.row(m,u,f)[i]for u,(v,z)in enumerate(rows)if dot(n,v)>0]
            need(vals and min(vals)<=0<=max(vals))
        for f in batch:
            merge(m.rows[int(f)][0])
    for step in steps:
        ev.stresses(m,step)
    groups=az.limits(m)
    result={}
    frozen=set(m.base)-set(m.initial)
    # Positive normal projections at shrunk or fixed vertices may force a
    # second group to stay still. Certify each layer from its predecessors.
    for layer in m.closure()['layers']:
        for text,(f,k)in layer.items():
            g=ev.vl.row(m,k,f)
            need(int(text)in g and frozen.intersection(g))
            need(all(i in frozen or v<=0 for i,v in g.items()))
        frozen.update(map(int,layer))
    linked=ev.paired_stress.combine([m.rows[f][0]for f in m.parallel])
    seen=set()
    for group in linked:
        seen.update(group)
        if frozen.intersection(group):
            continue
        units=math.floor(min(m.vertex[v]for v in group)*GRID/1000)
        mx=lattice_audit.scan([integer(m.jobs[0].xyz[v,2])*m.jobs[0].sign for v in group],units)[0]
        if mx>0:
            result[tuple(sorted(group))]=F(1000*mx,GRID)
    for i in set(m.initial)-seen-frozen:
        result[(i,)]=m.vertex[i]
    need({tuple(sorted(g)):w for g,w in groups}==result)
    return result


def ordinary(m,rows):
    """Check whether each proposed support belongs to the polar cone."""
    positions={i:tuple(F(1000*z,m.unit)for z in v)for i,v in m.base.items()}
    for item in rows:
        tri,n,choices=m.rows[item['face']]
        target,origin=choices[item['code']]
        target=tuple(F(v,target[2])for v in target)
        base=tuple(F(v,n[2])for v in n)
        plane=nb.support(base,target,tuple(map(F,item['w'])))
        # On the spherical cap of half-angle theta centered around target
        # the entire support is nonpositive iff -cos(plane,target) >= sin(theta).
        need(dot(base,target)>0 and dot(plane,target)<=0)
        need(dot(plane,target)**2*dot(base,base)>=
             dot(plane,plane)*(dot(base,base)*dot(target,target)-dot(base,target)**2))
        goal={i:(*positions[i][:2],F(1000*v,m.unit))for i,v in zip(tri,origin)}
        coeff,bias=nb.exact_row(m.jobs[0],positions,goal,item['face'],item['w'])
        need(bias==-dot(plane,base))
        for i in tri:
            p={v:positions[v]for v in tri}
            p[i]=(*p[i][:2],p[i][2]+m.jobs[0].sign)
            after=io.chart_normal(p,tri)
            need(coeff[i]==bias+dot(plane,after)/after[2])


def check_shape(m,tri,t,v,q):
    """Check q from the discriminant of the section of the angular cone."""
    def normal(x,y):
        p={i:(*m.base[i][:2],m.base[i][2]+m.jobs[0].sign*z)
            for i,z in zip(tri,(0,x,y))}
        return io.chart_normal(p,tri)
    n=normal(0,0)
    if dot(n,t)<=0:
        return False
    def z(x,y):
        w=normal(x,y)
        return dot(n,t)**2*dot(w,w)-dot(n,n)*dot(t,w)**2
    d=z(1,0)
    e=z(0,1)
    xx=(d+z(-1,0))//2
    yy=(e+z(0,-1))//2
    xy=(z(1,1)-d-e)//2
    u,b=(xx-d)//2,(yy-e)//2
    nd=xx*yy-xy*xy
    if xx<=0 or nd<=0:
        return False
    # Complete the square, then transform the support normal by the
    # inverse quadratic form. A nonnegative discriminant alone is not enough.
    first,second=v
    w=u*yy-xy*b
    h=b*xx-xy*u
    cp=first*w+second*h
    rv=(u*w+b*h)*(xx*second*second+yy*first*first-2*xy*first*second)
    need(rv>=0)
    d=q*nd-cp
    return d>=0 and d*d>=rv


def label_support(m,f,v,den,parts,ranges):
    tri=m.original_rows[f][0]
    subset,data,g=sr.table(m,f,v,den,parts)
    need(subset==[i for i in tri if i in m.pending])
    need([g[i]for i in tri]==[F(z,den*af.SCALE)for z in (-sum(v),*v)])
    tick=m.unit//TICK
    for bits,q in zip(product((0,1),repeat=len(subset))if parts==2 else [()],data,strict=True):
        endpoints={}
        for i in tri:
            a,b,r=ranges[i]
            if i in subset and parts==2:
                mid=a+((b-a)//tick+1)//2*tick
                need(a<mid<=b)
                if bits[subset.index(i)]:
                    a=mid
                else:
                    b=mid-tick
            endpoints[i]=sorted({a,b})
        cap=F(q*m.unit*den*af.SCALE,1000)
        for centers in product(*(endpoints[i]for i in tri)):
            # A positive scale on v is immaterial. There must be at least
            # one enclosing angular cone strong enough at every center endpoint.
            for s in product((-1,1),repeat=3):
                xyz={i:(*m.base[i][:2],z+k*ranges[i][2])for i,z,k in zip(tri,centers,s)}
                if check_shape(m,tri,io.chart_normal(xyz,tri),v,cap):
                    break
            else:
                raise ValueError('ellipse is not enclosed')
    return subset,data


def shared(m,price,ranges):
    grouped=defaultdict(lambda:[F(),F()])
    for row in price:
        for h,v in enumerate(row['v']):
            grouped[row['face']][h]+=F(row['weight'])*v
    need(len(m.future)<=16)
    chain=sorted(m.future)
    ids=np.arange(1<<len(chain),dtype=np.int64)
    costs=np.zeros(len(ids),dtype=np.int64)
    sum_max=0
    for f,(v1,v2) in grouped.items():
        den=math.lcm(v1.denominator,v2.denominator)
        subset,data=label_support(m,f,(int(v1*den),int(v2*den)),den,2,ranges)
        index=np.zeros(len(ids),dtype=np.int64)
        for x in subset:
            index=2*index+((ids>>chain.index(x))&1)
        values=[math.ceil(c*sr.PREC)for c in data]
        sum_max+=max(values)
        need(min(values)>=0 and sum_max<(1<<62))
        costs+=np.asarray(values,dtype=np.int64)[index]
    worst=int(costs.max())
    return F(worst,sr.PREC),len(ids)


def edges(v):
    return sum((x+y)**2 for x,y in combinations(v,2))


def mass_support(m,who,ranges,points,ids):
    """Use the three mid-edges for integration of a squared linear height."""
    e=ew.Energy(m,who)
    center={}
    bounds={}
    for i,(a,b,r)in ranges.items():
        z=m.base[i][2]
        s=m.jobs[0].sign
        center[i]=s*(m.nominal[0][i]-z)
        if who=='physical':
            w=m.pulses[i]
            bounds[i]=(center[i]-w,center[i]+w)
        else:
            bounds[i]=tuple(sorted(set((s*(a-z),s*(b-z)))))
    atlas=[]
    for tri,lo,hi,terms in e.rows:
        need(set(product(*(bounds[i]for i in tri)))==set(terms))
        need(0<lo<=hi)
        usual=io.chart_normal({i:(*m.base[i][:2],m.nominal[0][i])for i in tri},tri)
        for t in terms:
            q={i:(*m.base[i][:2],m.base[i][2]+m.jobs[0].sign*x)for i,x in zip(tri,t)}
            v=io.chart_normal(q,tri)
            need(dot(v,v)*az.ROOT**2<=hi**2)
            # Support plane of the norm is valid in the entire box, including interiors.
            d=dot(usual,v)
            need(v[-1]*az.ROOT>=lo or d>0 and d*d*az.ROOT**2>=lo**2*dot(usual,usual))
        atlas.append((tri,lo,hi,terms))
    need(len(atlas)==len(m.original_rows))
    need([t for t,_,_,_ in atlas]==[t for t,_,_ in m.original_rows.values()])
    for row in points:
        x={int(i):round(F(a)*m.unit/1000)for i,a in row['probe'].items()}
        b,g=e.cut(ids,x)
        multiplier=e.choose(x)
        K=ew.SIZE
        U={i:val-x.get(i,0)for i,val in center.items()}
        mu=vol=bad=0
        h={i:0 for i in ids}
        for tri,lo,hi,values in atlas:
            vec=[U[i]for i in tri]
            mu+=lo*edges(vec)
            vol+=lo
            for i in set(tri)&h.keys():
                a=sum(U[i]+U[v]for v in tri if v!=i)
                h[i]+=max(a*lo,a*hi)
            errs=[edges([z*K-multiplier*y for z,y in zip(r,vec)])for r in values]
            bad+=hi*max(errs)
        div=math.isqrt(12*vol*mu)
        need(div>0 and b==F(bad*1000,2*multiplier*K*m.unit*div))
        need(g=={i:F(y,div)for i,y in h.items()})


def check(j,answers,near,row,grade,full=False):
    m=az.chart(j,answers,near)
    r=widths(j,m,answers,near)
    groups=slopes(m,r,row['stress'])
    need(fb.compact(m)==row['model'])
    p=row['price']
    if not p:
        need(not groups and grade['minimum']==0)
        return 0
    ordinary(m,p['face'])
    block,count=shared(m,p['angular'],r)
    base,side=sr.prepared(m,p)
    need(side==grade['table'] and float(block)==side['angular'])
    ids=sorted({i for g in groups for i in g})
    need(set(ids)==set(base[1]))
    for mode,name in [('centers','shared'),('physical','actual')]:
        if full or name=='shared':
            mass_support(m,mode,r,p['objective'],ids)
        need(float(sr.cc.value(m,base,mode))==grade[name])
    plain=sr.cc.common(m,p)
    need(sr.cc.value(m,plain,'centers')==grade['unshared'])
    need(sr.cc.value(m,plain,'physical')==grade['physical'])
    need(min(grade[k]for k in ('shared','unshared','actual','physical'))==grade['minimum'])
    # The enclosing ellipse for a pair of prices need not be the ellipse
    # tightest for either original pressure. Verify BOTH upper bounds. Never
    # assume the combined supports are tighter or require monotonicity.
    for item in p['angular']:
        label_support(m,item['face'],item['v'],1,1,r)
    return count
