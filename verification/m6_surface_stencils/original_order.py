"""Postflight: would the unmodified source choose the same triangulation?
The interval test sees only observed positions and admitted height ranges.
The independent native comparison sees the original after the experiment.
"""
from pathlib import Path
from fractions import Fraction as F
from itertools import product
from collections import Counter
import sys,json,math,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import switch_check as sw,diagonal as d,judge as j,crosscheck as g,native_audit as na
import recheck,capsule
from crosscheck import demand,MM


def initial_interval(q,values):
    """Absolute error and range of dot in exact ticks. Not a sampling test."""
    lo,hi=zip(*values)
    box=[[(x,x),(y,y),(a,b)]for (x,y,h),(a,b)in zip(q,values)]
    def side(i):
        step=[]
        for (a,b),(x,y)in zip(box[i],box[0]):
            m=max(abs(a-y),abs(b-x))
            step.append((m,d.rounded(m,1)))
        return step
    a,b,c=map(side,(1,2,3))
    left,right=d.wedge(a,b),d.wedge(b,c)
    terms=[d.prod(i,l,4)for i,l in zip(left,right)]
    mass=sum(u for u,v in terms)
    err=sum(v for u,v in terms)
    for _ in range(2):
        err+=d.rounded(mass+err,4)
    def pts(seq):
        return [(*pt[:2],h)for pt,h in zip(q,seq)]
    if lo==hi:
        val=g.dot(*d.pair(pts(lo)))
        return val,val,err
    # Coarse enclosure of the dot using the two affine face normals.
    center=d.pair(pts(lo))
    low=[list(p)for p in center]
    high=[list(p)for p in center]
    for i,v in enumerate(hi):
        if v==lo[i]:
            continue
        change=d.pair(pts([u if k!=i else v for k,u in enumerate(lo)]))
        for k in range(2):
            for u in range(2):
                delta=change[k][u]-center[k][u]
                low[k][u]+=min(0,delta)
                high[k][u]+=max(0,delta)
    left=right=0
    for k in range(3):
        terms=[p[0][k]*z[1][k]for p,z in product((low,high),repeat=2)]
        left+=min(terms)
        right+=max(terms)
    if left>err or right< -err:
        return left,right,err
    # B and D occur in exactly one normal each. At fixed A,C the
    # extrema over the remaining bilinear rectangle occur at its corners.
    def poly(u,v):
        def at(x,y):
            p=pts([x,u,y,v])
            return g.dot(*d.pair(p))
        return extrema(at,lo[0],hi[0],lo[2],hi[2])
    exact=[poly(u,v)for u,v in product(set(values[1]),set(values[3]))]
    lower=min(x for x,y in exact)
    upper=max(y for x,y in exact)
    demand(left<=lower<=upper<=right)
    return lower,upper,err


def extrema(function,x0,x1,y0,y1):
    # f(x,y) = ax² + by² + cxy + dx + ey + f0. A singular stationary
    # segment meets the boundary, including the constant and linear cases.
    v=function(0,0)
    p,m=function(1,0),function(-1,0)
    r,s=function(0,1),function(0,-1)
    demand((p-m)%2==(r-s)%2==0)
    a,b,c=(p+m)//2-v,(r+s)//2-v,function(1,1)-p-r+v
    dx,dy=(p-m)//2,(r-s)//2
    def f(x,y):
        return a*x*x+b*y*y+c*x*y+dx*x+dy*y+v
    vals=[]
    def emit(x,y):
        if x0<=x<=x1 and y0<=y<=y1:
            seen=f(x,y)
            demand(function(x,y)==seen)
            vals.append(seen)
    for x in set((x0,x1)):
        for y in set((y0,y1)):
            emit(x,y)
        if b:
            emit(x,F(-c*x-dy,2*b))
    if a:
        for y in set((y0,y1)):
            emit(F(-c*y-dx,2*a),y)
    det=4*a*b-c*c
    if det:
        emit(F(c*dy-2*b*dx,det),F(c*dx-2*a*dy,det))
    return min(vals),max(vals)


def envelope(start,p,intervals):
    lo,hi,noise=initial_interval([start[x]for x in p],[intervals[x]for x in p])
    if lo>noise:
        return 0
    if hi< -noise:
        return 1
    return None


def reference(sheet,data):
    # Derive reference order from the original vertices alone and compare
    # the digest of the full native table, including all non-default cells.
    rows=[]
    qpts=[]
    allquads=[]
    other={}
    for i,(k,loops,ys,picks,packet,plan,truth,end)in enumerate(data):
        seq=[]
        for row in loops:
            q=[truth[j.ALL[x]]for x in row]
            verdict,which,margin=d.certify(q,q)
            demand(verdict=='constant'and margin>1)
            seq.append(which)
        if any(seq):
            other[k]=[i for i,a in enumerate(seq)if a]
        rows.append(seq)
        qpts.extend([[truth[p][0],-truth[p][2],truth[p][1]]for p in j.ALL])
        allquads.extend([[81*i+x for x in loop]for loop in loops])
    coords=(np.asarray(qpts,dtype='f8')/(MM*1000)).astype('<f4')
    raw=[(rows,'split','u1'),(coords,'mesh','<f4'),(allquads,'topology','<i4')]
    for q,k,ty in raw:
        demand(hashlib.sha256(np.asarray(q,dtype=ty).tobytes()).hexdigest()==sheet[k],k)
    demand(sheet['bd']==other and sheet['cases']==len(data))
    return rows


def normals(a,b,reference,idx,first,last,known):
    # If opposite diagonals are used, each projected triangle has positive
    # area overlap with BOTH triangles of the other split.
    def pair(k):
        order=idx[k:]+idx[:k]
        return order[:3],[order[0],order[2],order[3]]
    gain=[]
    for i,p in enumerate(pair(first)):
        u=g.normal(p,a)
        for m,t in enumerate(pair(last)):
            if first==last and m!=i:
                continue
            v=g.normal(t,b)
            for n,r in enumerate(pair(known)):
                if (first==known and n!=i)or(last==known and n!=m):
                    continue
                ref=g.normal(r,reference)
                gain.append(g.degrees_between(v,ref)-g.degrees_between(u,ref))
    return max(gain)


def group(root,name,receipt,swept):
    parts=sw.tuples(root,name)
    originals=reference(receipt,parts)
    counts=Counter()
    cases=Counter()
    failed={}
    different={}
    for (key,loops,y,picks,r,plan,truth,last),target in zip(parts,originals):
        start=r['points']
        q=[[j.ALL[i]for i in row]for row in loops]
        bounds=dict(zip(j.ALL,r['survey']['limits']))
        changed={p for p in j.ALL if start[p]!=last[p]}
        misses=[]
        off=[]
        for i,quad in enumerate(q):
            verdict=envelope(start,quad,bounds)
            if verdict is not None:
                demand(verdict==target[i])
            what='uncertain'if verdict is None else 'same'if picks[0,i]==verdict else 'different'
            counts[what]+=1
            if what!='same':
                misses.append([i,what,bool(changed.intersection(quad))])
            if target[i]!=picks[0,i]:
                off.append(dict(cell=i,moving=bool(changed.intersection(quad)),
                     change_deg=normals(start,last,truth,quad,int(picks[0,i]),int(picks[-1,i]),target[i])))
        stable=swept[key]['stable']
        if off:
            a=sw.compare((start,picks[0]),(truth,target),q)
            b=sw.compare((last,picks[-1]),(truth,target),q)
            different[key]=dict(before_mm=a,after_mm=b,gain_mm=a-b,
                   distinct=off,stable=stable,aligned_gain=swept[key]['stationary_reference']['gain_mm'])
        if misses:
            failed[key]=misses
        cases['checked']+=1
        if stable:
            cases['motion_pass']+=1
            cases['true_order_full']+=int(not off)
            cases['certified_full']+=int(not misses)
            cases['certified_moving']+=int(not any(t[2]for t in misses))
    return dict(counts=dict(counts),cases=dict(cases),different=different,not_certified=failed)


def calculate(root,receipt):
    baseline=j.load(root/'SWITCH_SCORE.json',recheck.SWITCH)
    return {k:group(root,k,v,baseline[k])for k,v in receipt['groups'].items()}


if __name__=='__main__':
    write='--create'in sys.argv
    folder=Path(__file__).resolve().parent
    file=folder/'ORIGINAL.json'
    raw=len(sys.argv)>1 and not sys.argv[1].startswith('--')
    root=Path(sys.argv[1])if raw else capsule.open_ledger(folder/'stencils.xz',recheck.CAP)
    receipt=j.load(root/'source_audit_001/SOURCE.json')if raw else j.load(file)['source']
    out=dict(source=receipt,review=calculate(root,receipt))
    for k,t in out['review'].items():
        print(k,t['counts'],t['cases'])
        print(t['different'])
    if write:
        demand(raw)
        print(j.save(file,out))
    else:
        demand(j.load(file)==out)
