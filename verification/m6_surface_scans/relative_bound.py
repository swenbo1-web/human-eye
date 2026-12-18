"""Necessary precision for stored relative shape-key coordinates, at slider 1.

If a translation requires a binary32-position change x, evaluation has
y=RN32(z+d) with d a *representable* binary32 number. Its difference
from x cannot exceed half the larger spacing incident to y.
"""
from fractions import Fraction as F
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,read,loaded,save,pin,verify_sources,ensure_isolated
import duality as du
import agreement_bound as ab
import agreement_run as dr
import normal_bound as nb
import cones
import transition_search as ts
from coherence import Atlas
from lattice import GRID,Layout,shift_ranges,integer,spacing


def necessary(z,limit):
    segments=shift_ranges(z,limit)
    survivors=[]
    for a,b,p in segments:
        # Any d that can round to this endpoint must be a multiple of
        # spacing(a) unless |d| slips into the preceding binade. At a
        # power-of-two boundary the boundary value itself is at least
        # as near as any preceding d, so the same distance bound holds.
        g=min(p,spacing(a))
        minimum=min(a%g,-a%g)
        # Larger adjacent ULP, including at a power of two.
        diameter=min(max(spacing(t+a),spacing(t+b))for t in z)
        if 2*minimum<=diameter:
            survivors.append((a,b,p))
    need(survivors and survivors[0][0]==0)
    return survivors[-1][1],len(segments),len(survivors)


class Relative(Layout):
    def __init__(self,m):
        super().__init__(m)
        a=m.jobs[0]
        self.report={}
        for g in self.enclosures.values():
            ids=g['ids']
            values=[a.sign*integer(a.xyz[i,2])for i in ids]
            cap,n,v=necessary(values,g['domain_cap'])
            need(g['representable_delta_cap']<=cap<=g['representable_cap'])
            self.caps[ids[0]]=cap
            self.report[str(ids[0])]=dict(max_endpoint=g['representable_cap'],necessary_limit=cap,
                                          possible_lower=g['representable_delta_cap'],bands=n,kept=v)


def strict(m,layout,price):
    ref=m.bounds(price,layout)
    ids=layout.eligible
    if not ids:
        return ref
    total=F(0)
    grad={i:F(0)for i in ids}
    for p in price['objective']:
        _,g=ab.tangent(m.jobs[p["side"]],ids,{int(i):F(v)for i,v in p["probe"].items()})
        for i in ids:
            grad[i]+=F(p["weight"])*g[i]
        total+=F(p["weight"])
    current={i:tuple(F(float(x))*1000 for x in m.jobs[0].xyz[i])for i in m.base}
    for p in price['face']:
        tri,_,data=m.rows[p['face']]
        target={i:(*current[i][:2],F(z*1000,m.unit))for i,z in zip(tri,data[p["code"]][1])}
        a,_=nb.exact_row(m.jobs[0],current,target,p["face"],p["w"])
        for i,c in a.items():
            if i in ids:
                grad[i]-=F(p['weight'])*c
    # The only change in the existing proof is the residual box support.
    gain=F(0)
    for row in layout.enclosures.values():
        g=row["ids"]
        if not set(g)<=ids:
            continue
        old=row['representable_cap']
        new=layout.caps[g[0]]
        gain+=F((old-new)*1000,GRID)*max(0,sum(grad[i]for i in g))
    bound=F(round(ref['upper_mm']*10**12),10**12)-gain/total
    need(bound>=0)
    return dict(upper_mm=du.up(bound),prior_with_same_prices=ref,
                support_correction_mm=du.down(gain/total))


def reprice(m,n=1024):
    layout=Relative(m)
    d=ts.outer(m,n=n,layout=layout)
    improved=strict(m,layout,d['price'])
    return dict(upper=improved,prices=d["price"],family_evidence=layout.report,process=d["runs"])


def main(root,dep,part):
    cones.runtime(dep)
    original=pin(root/'coherent01/RESULTS.json')
    need(original['sha256']=='abc20e2ea01a472783360199c9ce982cdb97882a0e35b5869136e394c7cfe73a')
    prior=loaded(original)
    verify_sources(loaded(prior['lock'])['scripts'])
    dest=root/part
    dest.mkdir()
    chosen={}
    for name,rows in prior["cases"].items():
        for r,p in rows.items():
            if loaded(p)["status"]=="unresolved":
                jobs,_,_=dr.pair(root,*name.split('-'))
                m=Atlas(jobs,F(r))
                fresh=reprice(m)
                fresh.update(source=p,r=r,status=("excluded" if fresh['upper']['upper_mm']<=.021
                                   else "unresolved"),geometry_edit_authorized=False)
                chosen[name]=save(dest/(name+'.json'),fresh)
                print(name,r,fresh['status'],fresh['upper'],fresh['family_evidence'],flush=True)
    return save(dest/'RESULTS.json',dict(origin=original,focus="unresolved only",code=pin(Path(__file__)),
                                       cases=chosen))


if __name__=="__main__":
    ensure_isolated()
    print(main(*[Path(v).resolve(strict=True)for v in sys.argv[1:3]],sys.argv[3]))
