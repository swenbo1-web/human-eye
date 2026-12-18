"""Recheck portable witnesses and upper bounds, without an optimizer or a DCC host."""
from collections import Counter
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
import sys
import time
import math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,save,ensure_isolated
import proof_io as io
import agreement as ag
import agreement_bound as ab
import normal_bound
import contact
from stroke import admissible
import trajectory
import duality
from face_progress import progress
from coherence import Atlas
from lattice import Layout,integer,GRID
from lattice_audit import check as audit
from mixture import inspect as check_box,assignments
from mixture_bound import closure,upper
from question_cuts import Together,union,cut
from tie_certificate import verified_layout
from question_finish import relevant_only
from relative_bound import Relative,strict
from precision_probe import ExactMotion,virtual_feasible,rounded


TAU=.021
CORE='70e69c2fb8adffa6e8fad2183e0360997249e7fb44697e298d1f5aeffcbb8683'


def clean(a):
    need(not any(a[k] for k in ("key_reversal","key_overshoot","reversal","overshoot","protected_motion")))
    need(a["total_mm"]<=16. and a["peak_mm"]<=.6)


def validate(j,v,normals=True):
    """Compare two independent calculations on the same binary values."""
    z=io.independent(j,v)
    clean(z)
    s=j.statistics(v)
    need(admissible(s)and trajectory.proof(j,v)['ok'])
    need(abs(z["gain"]-s["improved_mm"])<1.e-12)
    need(abs(z["prior"]-j.initial)<1.e-12)
    need(z['faces_worse']==progress(j,ag.zero(j),v)['worse_faces'])
    if normals:
        need(not z['faces_worse'])
    return dict(gain_mm=z['gain'],moved=z['changed'],residual_mm=z['after'],
                total_mm=z['total_mm'],peak_mm=z['peak_mm'],worse=len(z['faces_worse']),
                added_deg=s['max_added_deg'],mean_deg=s["mean_angle_to_target_deg"])


def one(j,rec,full):
    d=io.key(j.xyz,rec['key'])
    row=rec['evidence']
    proof=normal_bound.exact(j,ag.zero(j),d,row['money'])
    need(proof==row["proof"]and row['visibility']["ok"])
    can=('constructive' if proof['proved_gain_mm']>TAU else
         'excluded'if proof['max_gain_mm']<=TAU else 'unknown')
    need(can==row['can_reach'])
    steps=dict(D=validate(j,d))
    if full:
        need(contact.check(j)['ok'])
        if 'compare' in rec:
            keys={}
            for label in 'ABE':
                s=rec['compare'][label]
                v=io.key(j.xyz,s["motion"])
                keys[label]=v
                need((s.get("fallback") and np.array_equal(v,keys['A']))or s['endpoint']['ok'])
                steps[label]=validate(j,v,False)
            lim=trajectory.uniform_limit(j,rec["size"])
            need(duality.bounds(j,keys["B"],rec['dual'],lim.get('rational','1'))==rec['lower'])
    return dict(status=can,initial_mm=j.initial,upper=proof['max_gain_mm'],verified=proof['proved_gain_mm'],
                faces=len(j.patch),vertices=j.n,free=len(j.free),steps=steps)


def check_pair(jobs,row):
    y=io.key(jobs[0].xyz,row['motion'])
    low=[ab.gain(j,y)for j in jobs]
    high=ab.upper(jobs,row['charges'])
    need(low==row["per_target"]and high==row["upper"])
    minimum=min(r['verified_mm']for r in low)
    need(minimum==row['verified_mm']<=high['upper_mm'])
    status="common" if minimum>TAU else ("excluded" if high['upper_mm']<=TAU else "unknown")
    need(status==row["classification"])
    sides=[validate(j,y)for j in jobs]
    if status=="common":
        need(all(p["ok"]for p in row["visibility"])and len(row["visibility"])==2)
        need(ab.continuum(jobs,y)==row['mixture'])
    return y,dict(status=status,lower=minimum,upper=high['upper_mm'],sides=sides)


def control(jobs,keys):
    result=ag.controls(jobs,keys)
    checked={}
    for label in ('minimum','mean'):
        row=result[label]
        a=jobs[0].xyz[:,2]
        z=[io.endpoint(j,y)for j,y in zip(jobs,keys)]
        if label=='mean':
            dest=(z[0]+z[1])*.5
        else:
            sign=jobs[0].sign
            dest=np.minimum(sign*z[0],sign*z[1])*sign
        v=dest.astype('<f4')
        was_same=(row['key_sha']==ag.state(jobs,v)['key_sha'])
        if not was_same:
            vol=[(g-a)*1000. for g in z]
            v=(a+((vol[0]+vol[1])*.5)*.001).astype('<f4')
            need(label=="mean"and row['key_sha']==ag.state(jobs,v)['key_sha'])
        for side,j in zip(row['sides'],jobs):
            r=io.independent(j,v)
            need(r['faces_worse']==side['wrong']and abs(r['gain']-side['stats']['improved_mm'])<1.e-12)
        tested=min(j.initial-io.quadrature(j,dest)for j in jobs)
        checked[label]=dict(worse=any(s['worse'] for s in row["sides"]),gain=row['minimum_gain_mm'],
          safe=row['verified'],ideal_gain_mm=tested,ideal_worse=any(bool(io.adverse(j,dest))for j in jobs),
          same_encoded=was_same)
    checked['scalar']=result['scalar']['measured_mm']
    return checked


def shape_grid(jobs,r,row):
    state=row['status']
    need(str(r)==row['variation'])
    if state=='unresolved':
        return dict(status=state)
    model=Atlas(jobs,r)
    if state=='constructed':
        v=io.key(jobs[0].xyz,row['key'])
        need(not model.violations(v) and all(q['ok']for q in row['visibility']))
        proof=model.verify_energy(v,row['support'])
        need(proof["verified"])
        sides=[validate(j,v) for j in jobs]
        return dict(status=state,energy=proof['margin_mm4'],lower=min(q["gain_mm"]for q in sides))
    need(state=='excluded')
    how='relative' if 'relative' in row else 'dual'
    a=row[how]
    layout=Relative(model)if how=="relative"else Layout(model)
    for g in layout.enclosures.values():
        nums=[jobs[0].sign*integer(jobs[0].xyz[i,2]) for i in g['ids']]
        audit(nums,g['domain_cap'],g['representable_cap'],g['representable_delta_cap'])
    b=(strict(model,layout,a["prices"])if how=='relative'else model.bounds(a["price"],layout))
    need(b==a['upper']and b["upper_mm"]<=TAU)
    return dict(status=state,upper=b["upper_mm"])


def virtual(jobs,v):
    m=ExactMotion(jobs,F(v['r']))
    d=v['unencoded']
    b=m.bounds(d['price'])
    need(d['upper']==b and b['upper_mm']==v["real_upper"])
    if 'z_m'not in v:
        need(b['upper_mm']<=TAU)
        return dict(status=v['status'],upper=b['upper_mm'])
    z=jobs[0].xyz[:,2].copy()
    for i,u in v['z_m'].items():
        z[int(i)]=u
    score=virtual_feasible(m,z)
    loss=rounded(m,z)
    need(loss['failed_faces']==v['rounded']['failed_faces']>0)
    q=m.verify_energy(z,v["price"])
    need(q==v['proof']and q['verified'])
    return dict(status=v['status'],upper=b["upper_mm"],lower=min(s['gain_mm']for s in score['sides']),
                rounded_loss=loss['max_observed_loss_degrees_face_and_combination'][0])


def check_query(wide,row):
    """Reconstruct the valid exclusion support independently of the search order."""
    jobs=wide.jobs
    ids=tuple(row['edge'])
    m=Together(jobs,ids)
    if 'alternate' in row:
        d=row['alternate']
        layout,_=relevant_only(m)
        need(m.bounds(d["price"],layout)==d['upper'] and d['upper']['upper_mm']<=TAU)
        return 'excluded',{ids}
    if row['status']=='constructed':
        v=io.key(jobs[0].xyz,row['key'])
        need(not m.violations(v)and wide.violations(v))
        need(all(b['ok']for b in row['visibility']))
        need(wide.verify_energy(v,row['support'])['verified'])
        need(min(validate(j,v)['gain_mm']for j in jobs)>TAU)
        return 'constructed',set()
    if row['status']=='unknown':
        return 'unknown',set()
    need(row['status']=='excluded')
    d=row['certificate']
    layout,flat=verified_layout(m)
    need((layout is not None)==d['uses_layout'])
    need((flat if layout else {})==d['flat'])
    b=m.bounds(d["price"],layout)
    need(b["upper_mm"]==d["upper"]<=TAU and m.closure()==d["guard"])
    remain=cut(m,d['guard'],d['price'],d['flat'])
    need([list(p)for p in sorted(remain)]==d['support'])
    excluded=union(m)-remain
    need(len(ids)==3 or ids in excluded)
    return 'excluded',excluded


def questions(jobs,group):
    m=Atlas(jobs,F(1,16))
    layout=Layout(m)
    all_pairs=union(m)
    d=group['grid']['1/16']['dual']
    b=m.bounds(d["price"],layout)
    need(d["upper"]==b and b["upper_mm"]<=TAU)
    support=cut(m,m.closure(),d["price"],layout.receipt["equality_faces"])
    initial=len(support)
    yes=set()
    census=group['census']
    for entry in census['log']:
        verdict,excluded=check_query(m,entry)
        if verdict=='constructed':
            yes.add(tuple(entry['edge']))
        else:
            need(verdict=='excluded')
            support.difference_update(excluded)
    need(yes==support and census['feasible']==[list(e)for e in sorted(yes)]and len(all_pairs)==census['edges'])
    if 'triangle'in census:
        need(check_query(m,census['triangle'])[0]=='excluded')
    return dict(edges=len(all_pairs),after_first=initial,possible=census['feasible'],probes=len(census['log']))


def mixed(jobs,y,row):
    measured=check_box(jobs,y)
    need(measured["normals"]["failed"]==row["at_prior"]["normals"]["failed"])
    views=assignments(jobs)
    fixed=closure(jobs,views)
    b=upper(jobs,views,fixed,row['charges'])
    need(b==row['upper']and b['upper_mm']<=TAU)
    return dict(upper=b['upper_mm'],faces=measured['faces'],worse=measured['normals']['failed'],
                fixed=fixed['forced'],total=fixed['eligible'])


def bundle(primary,label,rec,full=True):
    if rec["status"]=='source_unavailable':
        return dict(status=rec['status'])
    site=label.split('-')[0]
    world=primary['worlds'][site]
    jobs=tuple(io.parse(world,u)for u in rec['targets'])
    keys=tuple(io.key(j.xyz,world['targets'][u]["key"]) for j,u in zip(jobs,rec['targets']))
    y,result=check_pair(jobs,rec['agreement'])
    need(rec['status']==result['status'])
    if 'original'in rec:
        result["prior"]=check_pair(jobs,rec['original'])[1]
    if full:
        result['controls']=control(jobs,keys)
    if 'box'in rec:
        result['box']=mixed(jobs,y,rec['box'])
        selected=set(rec["limits"][q] for q in ('included','excluded'))
        selected.add("1/16")
        result["grid"]={r:shape_grid(jobs,F(r),q) for r,q in rec["grid"].items()if full or r in selected}
        ok=max(F(r)for r,q in result['grid'].items()if q['status']=='constructed')
        no=min(F(r)for r,q in result['grid'].items()if q['status']=='excluded')
        need(ok<no and str(ok)==rec["limits"]["included"]and str(no)==rec["limits"]["excluded"])
        result['band']=[str(ok),str(no)]
        if 'extended'in rec:
            result["extended"]=virtual(jobs,rec["extended"])
        if full and "census"in rec:
            result["edges"]=questions(jobs,rec)
    return result


def run(primary,full,only=None):
    solo,duos={},{}
    for k,s in primary['worlds'].items():
        if only and k!=only:
            continue
        solo[k]={tag:one(io.parse(s,tag),rec,full)for tag,rec in s['targets'].items()}
        print('one',k,len(solo[k]),flush=True)
    for k,row in primary['pairs'].items():
        if only and k.split('-')[0]!=only:
            continue
        duos[k]=bundle(primary,k,row,full)
        print('common',k,duos[k]['status'],flush=True)
    counts=dict(single=Counter(s['status']for g in solo.values()for s in g.values()),
                common=Counter(s['status']for s in duos.values()))
    if not only:
        need(counts['single']=={'constructive':112,'excluded':36} and
             counts['common']=={'common':25,'excluded':32,'source_unavailable':2})
    return dict(counts=counts,single=solo,pairs=duos)


if __name__=='__main__':
    ensure_isolated()
    start=time.perf_counter()
    datafile=Path(sys.argv[1])
    primary=io.unbox(datafile,CORE)
    result=run(primary,'--short' not in sys.argv,sys.argv[4]if len(sys.argv)>4 else None)
    if sys.argv[2]!='-':
        print(save(Path(sys.argv[2]),result))
    print(result['counts'],round(time.perf_counter()-start,2),'s')
