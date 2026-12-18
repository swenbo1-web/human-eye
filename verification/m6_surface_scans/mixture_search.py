"""Use the vertex box only to constrain normals. Test achievable RMS separately.

Auxiliary surfaces supply a cover of per-triangle extreme normals, never an
approximation to the continuum of area weights. All dual prices are rechecked.
"""
from pathlib import Path
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,verify,read,pin,save,loaded,ensure_isolated,HERE,sources_lock,verify_sources
import agreement as ag
import agreement_run as dr
import mixture as mx
import mixture_bound as mb
import scope_shift as ss
import face_progress as fp
import normal_run
import paired_inputs as pi
import stroke_run
import intake
import cones


def upper_prices(jobs,views,ids,n_sides=8):
    if not len(ids):
        return dict(objective=[],face=[])
    v=np.zeros(len(ids))
    original=ag.SIDES
    try:
        ag.SIDES=n_sides
        base,rows=ag.outer(views,ids,v)
    finally:
        ag.SIDES=original
    probes=[v]
    for i in range(12):
        x,value,prices,c=ag.optimize(jobs,ids,base,probes)
        actual=min(g@x+b for j in jobs for g,b in [ag.scoring(j,ids,x)])
        if actual>=value-1.e-7 or i==11:
            break
        probes.append(x)
    need(c.sum()>.5)
    obj=[dict(side=int(i%2),probe=ag.compress(probes[i//2],ids),weight=float(x))
         for i,x in enumerate(c) if x>1.e-10]
    contrib=[]
    pos=0
    for r in rows:
        q=r['keep']
        for row in np.flatnonzero(prices[pos:pos+len(q)]>1.e-9):
            index=q[row]
            f,w=divmod(index,n_sides+1)
            contrib.append(dict(side=r['side'],face=int(r['faces'][f]),
                   weight=float(prices[pos+row]/r['scale'][index]),w=r['directions'][f,w].tolist()))
        pos+=len(q)
    need(pos==len(prices))
    return dict(face=contrib,objective=obj,prediction=float(value),sides=n_sides)


def limits(jobs,views,ids,sides,reserve):
    # All angle guards for the current mesh are identical. Include them only once.
    first=fp.problem(jobs[0],ag.zero(jobs[0]),ids,sides,{})
    need(first is not None)
    aa=[first[0]]
    bb=[first[1]]
    seen=set()
    indices=jobs[0].support[np.isin(jobs[0].patch,ids).any(axis=1)]
    for side,j in enumerate(views):
        u,J,t,tris=fp.slopes(j,ids,ag.zero(j))
        chosen=[]
        for pos,f in enumerate(indices.tolist()):
            tag=(f,tuple(j.target[tris[pos],2]))
            if tag not in seen:
                chosen.append(pos)
                seen.add(tag)
        if not chosen:
            continue
        key=tris[chosen]
        guard=np.array([reserve.get((side,int(f)),0.)for f in indices[chosen]])
        poly=fp.poly(u[chosen],J[chosen],t[chosen],sides,guard)
        need(poly is not None,"flat_face")
        a,b=poly
        scale=np.max(abs(a),axis=1)
        n=scale>0.
        need(not any(b[~n]<-1.e-10))
        aa.append(a[n]/scale[n,None])
        bb.append(b[n]/scale[n])
    top=np.minimum(first[2],jobs[1].demand[ids])
    return np.vstack(aa),np.concatenate(bb),top


def solve(jobs,views,guard,sides):
    start=np.array(guard["remaining"],dtype=int)
    fixed=set()
    reserve={}
    steps=[]
    for attempt in range(6):
        ids=np.array(sorted(set(start.tolist())-fixed),dtype=int)
        if not len(ids):
            break
        record=dict(n=len(ids),reserve=len(reserve),sides=sides)
        steps.append(record)
        try:
            base=limits(jobs,views,ids,sides,reserve)
            probes=[np.zeros(len(ids))]
            for i in range(10):
                x,target,_,_=ag.optimize(jobs,ids,base,probes)
                truth=min(g@x+b for j in jobs for g,b in [ag.scoring(j,ids,x)])
                if truth>=target-1.e-7:
                    break
                probes.append(x)
        except (ValueError,ArithmeticError) as fault:
            record['reject']=str(fault)
            if not reserve:
                break
            for s,f in reserve:
                fixed.update(jobs[0].tri[f].tolist())
            reserve={}
            continue
        # Quantize only as a candidate. Entire constraints checked below.
        y=ag.from_vector(jobs[0],ids,x)
        report=ag.state(jobs,y)
        wrong=[(side,f)for side,j in enumerate(views)
               for f in fp.progress(j,ag.zero(j),y)["worse_faces"]]
        record.update(less_than=report["minimum_gain_mm"],worse=wrong,
                      bounds_checked=report["verified"])
        if not wrong:
            if not report["verified"]:
                break
            test=mx.inspect(jobs,y)
            need(test['normals']['failed']==0)
            return dict(steps=steps,state=report,test=test),y
        for side,f in wrong:
            if (side,f) in reserve:
                fixed.update(jobs[0].tri[f].tolist())
                del reserve[side,f]
            else:
                # Reserve all binary representations of this same target face.
                for k,j in enumerate(views):
                    if np.array_equal(views[side].target[j.tri[f]],j.target[j.tri[f]]):
                        reserve[k,f]=2.e-7
    return dict(steps=steps),None


def locked(root):
    base=pin(root/'common01/DECISIONS.json')
    need(base["sha256"]=="119093d1298f84660d9e9d3a0a8245633fee225f11a3720bc8428f63f2797bcf")
    trial=loaded(base)
    verify_sources(loaded(trial["lock"])["files"])
    extra=pin(root/"inner128/RESOLUTION.json")
    cases={}
    for name,original in sorted(trial["cases"].items()):
        record=loaded(original)
        if record["status"]=='unknown':
            original=loaded(extra)['cases'][name]
            record=loaded(original)
        if record.get("classification")=="common" and record["mixture"]["status"]=="uniform_gain":
            cases[name]=original
    need(len(cases)==11)
    return dict(base=base,resolution=extra,cases=cases)


def study(root,where,name,ref):
    t=time.perf_counter()
    k,other=name.split('-')
    jobs,_,_=dr.pair(root,k,other)
    prior=loaded(ref)
    y=ss.read_keys({'keys':prior['motion'],'D':prior['state']},jobs[0])
    current=mx.inspect(jobs,y)
    views=mx.assignments(jobs)
    guard=mb.closure(jobs,views)
    ids=np.array(guard['remaining'],dtype=int)
    costs=upper_prices(jobs,views,ids)
    high=mb.upper(jobs,views,guard,costs)
    res=dict(prior=ref,at_prior=current,guard=guard,upper=high,charges=costs,
             status="unknown",elapsed_bound_s=time.perf_counter()-t)
    if high['upper_mm']<=ag.TAU:
        res['status']="excluded"
    else:
        attempt,key=solve(jobs,views,guard,32)
        res.update(attempt=attempt)
        if key is not None:
            need(attempt['state']['minimum_gain_mm']<=high['upper_mm'])
            res["motion"]=normal_run.save_keys(where/(name+".npz"),jobs[0],{'D':key})
            if attempt['test']['geometric_tests_pass']:
                snap=pi.current(root,k)
                res["visibility"]=[stroke_run.endpoint(j,snap,key)for j in jobs]
                if all(r["ok"]for r in res["visibility"]):
                    res["status"]="possible"
    res.update(elapsed_s=time.perf_counter()-t,geometry_edit_authorized=False)
    return res


def run(root,dep,part):
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    where=root/part
    where.mkdir()
    base=locked(root)
    scripts=dr.method()
    scripts.update(sources_lock([HERE/s for s in ("MIX.md","mixture.py","mixture_bound.py",
             "mixture_search.py","refine_unknown.py")]))
    stamp=save(where/'LOCK.json',dict(files=scripts,prior=base,started_ns=time.time_ns()))
    rows={}
    for label,ref in base['cases'].items():
        entry=study(root,where,label,ref)
        rows[label]=save(where/(label+'.json'),entry)
        print(label,entry['status'],entry['at_prior']['normals']['lower'],len(entry['guard']['remaining']),
              entry['upper']['upper_mm'],round(entry["elapsed_s"],2),flush=True)
    verify_sources(scripts)
    need(locked(root)==base)
    return save(where/'RESULTS.json',dict(lock=stamp,cases=rows))


if __name__=="__main__":
    ensure_isolated()
    print(run(*(Path(s).resolve(strict=True)for s in sys.argv[1:3]),sys.argv[3]))
