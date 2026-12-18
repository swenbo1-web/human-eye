"""Refine undecided local preference questions without changing the selection.

A proof that a normal can equal the initial normal in the wider class must
be revalidated over a new class. Use a convex combination of at most three
new extremes, never the old witness without checking it.
"""
from pathlib import Path
from fractions import Fraction as F
from itertools import combinations
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,ensure_isolated,pin,loaded,save,verify_sources,read
import agreement_run as dr
import one_edge as edge
from lattice import Layout
import transition_search as tr
import cones


def cross(a,b):
    return a[0]*b[1]-a[1]*b[0]


def hull_witness(m,f):
    tri,n,vertices=m.rows[f]
    if f in m.special:
        choices=m.special[f]
    else:
        choices=[tuple(F(i,m.d)for i in c)for c in m.choices[:len(vertices)]]
    rays=[(F(t[0]-n[0]),F(t[1]-n[1]))for t,z in vertices]
    def verify(w):
        need(sum(w.values())==1 and min(w.values())>=0)
        t=[sum(choices[k][i]*a for k,a in w.items())for i in range(3)]
        z=[(m.lower[i]+u*m.delta[i])*m.d-m.base[i][2]for i,u in zip(tri,t)]
        need(min(z)==max(z)and 0<=min(t)<=max(t)<=1 and max(t)-min(t)<=m.r)
        if f in m.special:
            tight=[t[tri.index(i)]for i in m.edge if i in tri]
            need(max(tight)-min(tight)<=m.spread)
        return [str(v)for v in t]
    for i,a in enumerate(rays):
        if not any(a):
            return verify({i:F(1)})
    for i,j in combinations(range(len(rays)),2):
        a,b=rays[i],rays[j]
        if not cross(a,b):
            axis=0 if a[0] else 1
            if a[axis]*b[axis]<0:
                t=a[axis]/(a[axis]-b[axis])
                return verify({i:1-t,j:t})
    for i,j,k in combinations(range(len(rays)),3):
        a,b,c=rays[i],rays[j],rays[k]
        t=cross(b,c),cross(c,a),cross(a,b)
        if sum(t) and (min(t)>=0 or max(t)<=0):
            return verify({x:v/sum(t) for x,v in zip((i,j,k),t)})
    return None


def verified_layout(m):
    layout=Layout(m)
    fresh={}
    for f in layout.receipt["equality_faces"]:
        coefficients=hull_witness(m,int(f))
        if not coefficients:
            return None,dict(first_missing=int(f))
        fresh[f]=coefficients
    return layout,fresh


def run(root,dep,destination):
    cones.runtime(dep)
    original=pin(root/'tie01/RESULTS.json')
    need(original['sha256']=='22ceace644821cd21359239a7407374b203dc3ab63a355074d768cc82313910f')
    old=loaded(original)
    verify_sources(loaded(old['lock'])['scripts'])
    dest=root/destination
    dest.mkdir()
    reports={}
    for k,arms in old['cases'].items():
        jobs,_,_=dr.pair(root,*k.split('-'))
        reports[k]={}
        for tag,r in arms.items():
            d=loaded(r)
            if d["status"]!="unresolved":
                continue
            m=edge.Single(jobs,d["edge"],F(d["spread"]))
            layout,evidence=verified_layout(m)
            later=dict(new_flat_witness=evidence,prior=r,status="unresolved")
            if layout is not None:
                bound=tr.outer(m,layout=layout)
                later.update(dual=bound,upper_mm=bound["upper"]["upper_mm"])
                if later["upper_mm"]<=.021:
                    later.update(status="excluded")
            print(k,tag,later["status"],later.get("upper_mm"),flush=True)
            reports[k][tag]=save(dest/(k+'_'+tag+'.json'),later)
    return save(dest/'RESULTS.json',dict(original=original,procedure=pin(Path(__file__)),cases=reports))


if __name__=='__main__':
    ensure_isolated()
    print(run(*(Path(v).resolve(strict=True) for v in sys.argv[1:3]),sys.argv[3]))
