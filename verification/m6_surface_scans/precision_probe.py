"""Counterfactual: a real, fixed-XY translation need not fit binary32 absolute positions.

Use a common dyadic shift with more than 24 bits of precision. Never pass
these coordinates to Blender. Compare the rounded binary32 key separately.
"""
from pathlib import Path
import sys
import time
import numpy as np
from fractions import Fraction as F
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,loaded,save,pin,ensure_isolated,HERE,read,verify_sources,sources_lock
import coherence as co
import lattice
import transition_search as tr
import trajectory as arc
import agreement_run as dr
import paired_inputs as pi
import agreement as ag
import stroke
import intake
import cones
import energy_support

R=F(1,16)
GRID=1<<47


class ExactMotion(co.Atlas):
    def moved(self,key):
        j=self.jobs[0]
        need(key.dtype==np.float64)
        scale,_,end=arc.integer_vertices(j.xyz,key,self.base)
        return scale,end


def virtual_feasible(m,z):
    """Return certified cap, hinge and no-flip results using integer endpoints."""
    a,b=m.jobs
    need(not np.any(z[a.locked]!=a.xyz[a.locked,2]) and not m.violations(z))
    moved=[a.sign*(F(float(z[i]))-F(float(a.xyz[i,2])))*1000 for i in a.free]
    need(min(moved)>=0 and max(moved)<=F(3,5) and sum(moved)<=16)
    for j in a,b:
        need((j.sign*(z[j.free]-j.target[j.free,2])<=0.).all())
    used=np.unique(a.patch).tolist()
    scale,start,end=arc.integer_vertices(a.xyz,z,used)
    slopes={}
    for f,ids in zip(a.support.tolist(),a.patch.tolist()):
        n0,n1=arc.chord_vectors(start,ids),arc.chord_vectors(end,ids)
        need(n0[2]==n1[2]>0 and arc.dot(n0,n1)>0)
        slopes[f]=(n0,n1)
    for f,g,*_ in a.edges.tolist():
        need(arc.check_edge(slopes[f],slopes[g],0))
    new=a.mm.copy()
    new[:,2]=z*1000
    normal=stroke.normals(new,a.tri)
    stats=[]
    x=(z-a.xyz[:,2])*a.sign*1000
    for j in (a,b):
        after=stroke.mass_error(j.demand-x,j.patch,j.areas)
        stats.append(dict(before_mm=j.initial,gain_mm=j.initial-after,after_mm=after))
    return dict(max_added_deg=float((a.bends(normal)-a.old_bend).max()),total_mm=float(sum(moved)),
                peak_mm=float(max(moved)),hinges_checked=len(a.edges),sides=stats)


def rounded(m,z):
    native=co.Atlas(m.jobs,m.r)
    a=m.jobs[0]
    key=z.astype('f')
    end=stroke.evaluate(a.xyz[:,2],key)
    violation=native.violations(key)
    scale,after=native.moved(key)
    nscale,prev,_=arc.integer_vertices(a.xyz,a.xyz[:,2],m.base)
    def angle(n,t):
        x=np.array(n,float)
        y=np.array(t,float)
        x=x/np.linalg.norm(x)
        y=y/np.linalg.norm(y)
        return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(x,y)),np.dot(x,y))))
    cases=[]
    for f,k in violation:
        tri,n,targets=m.rows[f]
        t=targets[k][0]
        s,e=arc.chord_vectors(prev,tri),arc.chord_vectors(after,tri)
        cases.append((angle(e,t)-angle(s,t),f,k))
    return dict(failed_faces=len(set(f for f,_ in violation)),
                failed_face_corners=len(violation),
                max_observed_loss_degrees_face_and_combination=max(cases,default=None),
                max_rounding_mm=float(np.max(abs(z-end)))*1000,
                two_original_gains_mm=[j.statistics(key)['improved_mm']for j in m.jobs])


def proposal(atlas,layout,ids,margin):
    cuts=tr.Cuts(atlas,ids,256,margin)
    P,_=layout.columns(ids,False)
    top=np.array([min(.6-2.5e-7,*[min(j.demand[cols])for j in atlas.jobs])
                  for cols in layout.groups(ids)])
    probes=[np.zeros(len(ids))]
    for step in range(54):
        base=cuts.problem()
        x,value,duals,prices=tr.constrained(atlas.jobs,ids,base,probes,P,top)
        truth=min(g@x+b for j in atlas.jobs for g,b in [ag.scoring(j,ids,x)])
        if not cuts.separate(x) and truth>=value-1.e-9:
            break
        probes.append(x)
    first=atlas.jobs[0]
    z=first.xyz[:,2].copy()
    for i,r in zip(ids,x):
        cap=min(j.demand[i] for j in atlas.jobs)
        steps=max(0,int(min(r,cap)*GRID/1000))
        zz=F(float(z[i]))+F(first.sign*steps,GRID)
        z[i]=float(zz)
        need(zz==F(float(z[i])),"beyond_study_precision")
    return z,step+1


def trial(jobs,r,physical,current,estimate_only=False):
    m=ExactMotion(jobs,r)
    layout=lattice.Layout(m)
    need(physical["native_layout"]==layout.receipt)
    early=tr.outer(m,n=512)
    result=dict(encoded_upper=physical["dual"]["upper"]["upper_mm"],native=physical["status"],
                real_upper=early['upper']['upper_mm'],dual=early,r=str(r),status="unknown",
                geometry_edit_authorized=False)
    if result['real_upper']<=.021:
        result["status"]="excluded_even_for_continuous"
        return result
    allow=set(m.closure()["remaining"])
    for row in layout.enclosures.values():
        if not set(row['ids'])<=allow:
            allow.difference_update(row['ids'])
    ids=np.array(sorted(allow),dtype=int)
    if not len(ids):
        return result
    margin={}
    result["attempts"]=[]
    for i in range(6):
        try:
            z,it=proposal(m,layout,ids,margin)
        except (ArithmeticError,ValueError) as e:
            result["attempts"].append(dict(error=str(e)))
            return result
        bad=m.violations(z)
        result['attempts'].append(dict(iterations=it,worse=bad))
        if not bad:
            break
        for f,k in bad:
            t=m.rows[f][2][k][0]
            slot=next((f,s) for s in range(len(m.choices))if m.rows[f][2][s][0]==t)
            margin[slot]=2.e-8
    if bad:
        return result
    score=virtual_feasible(m,z)
    result["score"]=score
    result["rounded"]=rounded(m,z)
    result["z_m"]={str(i):float(z[i]) for i in ids if z[i]!=jobs[0].xyz[i,2]}
    if min(q["gain_mm"] for q in score['sides'])<=.021:
        return result
    a,b=score['sides']
    for v in [(a['after_mm']+b['after_mm'])/2,a['after_mm'],b['after_mm']]:
        k=F(round(v*10**6),10**6)
        cost=m.terms(z,k)
        price=dict(k=str(k))
        if sum(min(row)for row in cost.values())<=0:
            price.update(compensation=energy_support.prices(m,cost))
        test=m.verify_energy(z,price)
        result.update(price=price,proof=test)
        if test['verified']:
            break
    if test['verified'] and not estimate_only:
        from human_eye_plugin.reference_snapshot import Surface
        from human_eye_plugin.reference_footprint import visible_faces
        xyz=jobs[0].xyz.copy()
        need(np.array_equal(current.world,xyz))
        xyz[:,2]=z
        surface=Surface(dict(current.mesh,world=xyz),current.source,current.cameras)
        need(np.array_equal(surface.world[:,2],z))
        result["computed_visibility"]=visible_faces(surface,jobs[0].support.tolist(),time.perf_counter()+30.)
        result["status"]="virtual_constructed"
    return result


def run(root,dep,destination):
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    raw=root/"coherent01"
    lock=pin(raw/"LOCK.json")
    verify_sources(loaded(lock)["scripts"])
    dest=root/destination
    dest.mkdir()
    pre={k:pin(raw/(k+'_16.json'))for k in loaded(lock)["sites"]}
    targets=[k for k,p in pre.items() if loaded(p)["status"]=="excluded"]
    start=save(dest/"LOCK.json",dict(pre=pre,sites=targets,prior=lock,
                scope="after observing which encoded cases cleared 1/16",code=pin(Path(__file__))))
    results={}
    for k in targets:
        t=time.perf_counter()
        jobs,_,_=dr.pair(root,*k.split('-'))
        current=pi.current(root,k.split('-')[0])
        result=trial(jobs,R,loaded(pre[k]),current)
        result.update(time_s=time.perf_counter()-t)
        results[k]=save(dest/(k+'.json'),result)
        print(k,result["status"],result["real_upper"],result["encoded_upper"],result.get("rounded"),
              round(result["time_s"],3),flush=True)
    return save(dest/"RESULTS.json",dict(lock=start,cases=results))


if __name__=="__main__":
    ensure_isolated()
    print(run(*[Path(s).resolve(strict=True) for s in sys.argv[1:3]],sys.argv[3]))
