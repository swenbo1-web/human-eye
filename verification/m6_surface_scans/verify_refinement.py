"""Recheck local mesh selection with no optimizer.

The optimizer prices a chain's edges. A separate test here enumerates
each permitted triangle and all extremes of the outer error set. The
proof prices contain no triangle IDs supplied by a solver.
"""
from collections import Counter
from fractions import Fraction as F
from itertools import combinations,product
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,ensure_isolated,need
import numpy as np
import mesh_grid as mg
import density_audit as da
import refine_cones as rc
import refine_prices as rp
import refine_select as rs
from refine_native import FILE
import several as ms
import trajectory as tr


def verified(x):
    for name,d in x.items():
        need('/' not in name.split('m6_surface_scans/')[-1])
        need(name.startswith('verification/m6_surface_scans/'))
        raw=(HERE/Path(name).name).read_bytes()
        need(__import__('hashlib').sha256(raw.replace(b'\r\n',b'\n')).hexdigest()==d)


def material(L,cen,r):
    original=L.j.n
    z=[F(x)for x in cen[:,2]]
    allowed={.008:F(1,125000),.0005:F(1,2000000)}
    e=[allowed[x]for x in r]
    centers=[]
    radii=[]
    radii_parent=[int(t*rc.S)for t in e]
    for i,a in enumerate(L.P.tolist()):
        m=sum(z[v]for v in a)/4
        b=sum(e[v]for v in a)/4
        if i<original:
            pad=F()
        else:
            high=abs(m)+b
            pad=F(1,1<<24)
            while pad*2**24>high:
                pad/=2
            while pad*2**25<=high:
                pad*=2
            # exact spacing for the binade of the furthest endpoint
            need(pad*2**24<=high<pad*2**25)
        t=m*rc.S
        u=pad*rc.S
        need(t.denominator==u.denominator==1)
        centers.append(int(t))
        radii.append(int(u))
    need(centers==L.mean and radii_parent==L.radius and radii==L.pad)
    return centers,radii,radii_parent


def support(L,test):
    centers,bounds,eps=test
    bad=set()
    for i,p in enumerate(L.P.tolist()):
        x=F(float(L.base[i,2]))
        v=F(float(L.y[i,2]))
        k=F(float(L.key[i]))
        need(min((k-x)*L.j.sign,(v-x)*L.j.sign)>=0)
        margin=(centers[i]-rc.S*x)*L.j.sign-bounds[i]-sum(eps[q]for q in p)//4
        if max(abs(k-x),abs(v-x))>0 and max(abs(k-x),abs(v-x))*rc.S>margin:
            bad.add(i)
    need(bad==L.unusable)


def tri_options(r,L,tri,test):
    # Extremes for each of the eight joint decisions about root errors.
    roots=L.j.tri[r].tolist()
    centers,extra,radii=test
    values=[]
    for i in tri:
        row=L.P[i].tolist()
        values.append([row.count(v)*radii[v]//4 for v in roots])
    n=tr.chord_vectors(L.x0,tri)
    m=tr.chord_vectors(L.x1,tri)
    if n[-1]<=0:
        return False
    if n==m:
        return True
    # Every support vector has form t0 + h1 c1 + ... + h6 c6.
    # The dot-product comparison is exact even in a grazing case.
    def direct(z):
        (x,y),(a,b),(c,d)=[L.x0[i][:2]for i in tri]
        A,B,C=z
        return (A*(d-b)+B*(y-d)+C*(b-y),
                A*(a-c)+B*(c-x)+C*(x-a),n[-1])
    keys=[centers[i]for i in tri]
    vec=[direct(v)[:2]for v in zip(*values)]
    vec.extend(direct([extra[h]if h==i else 0 for h in tri])[:2]for i in tri if extra[i])
    cloud=[direct(keys)[:2]]
    for dx,dy in vec:
        cloud=[(x+s*dx,y+s*dy)for x,y in cloud for s in (-1,1)]
    for x,y in cloud:
        if da.cosine(n,m,(x,y,n[-1]))>0:
            return False
    return True


def alternatives(L,p,test,examine):
    trios=[]
    used=sorted(set(int(i)for seq in L.old[p]for i in seq)-L.unusable)
    roots=L.j.tri[p].tolist()
    bary={x:[L.P[x].tolist().count(k)for k in roots]for x in used}
    for item in combinations(used,3):
        a,b,c=(bary[x]for x in item)
        det=(a[0]*b[1]*c[2]+b[0]*c[1]*a[2]+c[0]*a[1]*b[2]-
             c[0]*b[1]*a[2]-b[0]*a[1]*c[2]-a[0]*c[1]*b[2])
        if not det:
            continue
        i,j,k=item
        t=item if det>0 else (i,k,j)
        if p not in examine or tri_options(p,L,t,test):
            trios.append(t)
    return trios


def cap(L,proposal,test,check):
    tracked=proposal['active']
    alltri={p:alternatives(L,p,test,check)for p in tracked}
    table=rp.build(L,tracked,alltri)
    need(tracked==sorted(set(tracked)))
    z=proposal['prices']
    need(all(type(q)is int for q in z)and len(table['keys'])==len(z))
    y={k:F(a,1<<24) for k,a in zip(table['keys'],z)}
    # Derive the upper bound directly from oriented edge classes.
    n=L.j.n
    touch=Counter()
    acc=F()
    for p in tracked:
        boundary={i for seq in L.old[p]for i in seq if len(set(L.P[i]))<=2}
        for v in boundary:
            if v<n:
                acc+=y[p,v]
            elif v not in L.unusable:
                touch[v]+=1
        for t in alltri[p]:
            e=F(1)
            for a,b in zip(t,t[1:]+t[:1]):
                if len(set(L.P[a])|set(L.P[b]))==2:
                    e-=y[p,a]
                else:
                    e-=y[p,min(a,b),max(a,b)]*(1 if a<b else -1)
            acc+=max(e,0)
    for v,m in touch.items():
        acc+=max(2-m+sum(y[p,v]for p in tracked if (p,v)in y),0)
    upper=(acc-len(tracked))//2
    need(upper==proposal['cap']==proposal['held'])
    allpts={i for p in tracked for f in L.old[p]for i in f if i>=n}
    need(set(proposal['removed'])<=allpts and len(proposal['removed'])==len(allpts)-upper)
    return sum(map(len,alltri.values()))


def inspect(row,obs):
    L=rs.assemble(row)
    x=material(L,row[5],row[6])
    check=L.considered()
    support(L,x)
    initial=0
    for p in check:
        for t in L.old[p]:
            if not tri_options(p,L,t,x):
                initial+=1
    need(initial==obs['failed'])
    chosen=obs['selection']
    tested=cap(L,chosen,x,check)
    keep,T,parent,raw=rs.emit(L,chosen)
    need(np.all(keep[:L.j.n]))
    for tri,p in zip(raw.tolist(),parent.tolist()):
        if p in check:
            need(tri_options(p,L,tri,x))
    actual=rs.product(row,L,chosen)
    need(actual==obs['actual']and actual['fold_more']==0 and not actual['worse'])
    need(actual['kept']==int(keep.sum())-L.j.n)
    need(np.array_equal(L.y[:L.j.n],row[4]))
    need(np.all(keep[L.j.n:]==np.isin(np.arange(L.j.n,len(keep)),np.unique(raw))))
    return dict(scored=tested,added=actual['available'],kept=actual['kept'],
                whole=actual['support'],initial=initial,groups=len(chosen['active']),
                minimum_count=len(chosen['removed']),peak=actual['fold_peak_udeg'],
                gain_mm=(actual['error'][0]-actual['error'][1])*1.e-12)


def verify():
    start=time.perf_counter()
    data=ms.io.unbox(HERE/'refinement.json.gz',FILE)
    verified(data['methods'])
    out={}
    for row in ms.cases():
        k=row[0]
        out[k]=inspect(row,data['cases'][k])
        print(k,out[k]['kept'],out[k]['added'],flush=True)
    need(len(out)==29 and out.keys()==data['cases'].keys())
    total={k:sum(v[k]for v in out.values())for k in
           ('scored','added','kept','initial','groups','minimum_count')}
    print(total)
    return dict(results=out,totals=total,seconds=time.perf_counter()-start,proof=FILE)


if __name__=='__main__':
    ensure_isolated()
    obj=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),obj))
