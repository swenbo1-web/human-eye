"""A controlled ablation of the normal rule, with the axial objective and all non-normal checks fixed.

This is a pure diagnostic. The constructed vector is deliberately ineligible
for the original target. Never expose it as an action, key, or preview.
"""
from pathlib import Path
import time
import sys
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,save,loaded,sources_lock,HERE,verify_sources,ensure_isolated,read
import paired_inputs as inputs
import agreement as ag
import agreement_bound as bounds
import cones
import face_progress as fp
import normal_barrier as barrier
import trajectory
from stroke import admissible
import stroke_run
import intake


def seek(jobs,normal_side):
    metric=jobs[0]
    owner=jobs[normal_side]
    initial=ag.zero(owner)
    free=set(bounds.models(jobs))
    unlock=free.intersection(barrier.propagate(owner,initial)['unresolved'])
    steps=[]
    margins={}
    for _ in range(8):
        ids=np.array(sorted(unlock),dtype=int)
        if not len(ids):
            break
        try:
            a,b,top=ag.inner([owner],ids,[margins])
            cap=np.minimum(top,np.minimum(*[j.demand[ids] for j in jobs]))
            v=np.zeros(len(ids))
            probes=[v]
            for i in range(8):
                x,target,_,_=ag.optimize([metric],ids,(a,b,cap),probes)
                g,z=ag.scoring(metric,ids,x)
                if g@x+z>=target-1.e-7:
                    break
                probes.append(x)
            y=ag.from_vector(owner,ids,x)
        except (ValueError,ArithmeticError,TypeError) as error:
            steps.append(dict(reason=str(error)))
            if not margins:
                break
            for f in margins:
                unlock.difference_update(owner.tri[f].tolist())
            margins.clear()
            continue
        rows=[j.statistics(y)for j in jobs]
        guard=all(admissible(r)for r in rows)
        selected=fp.progress(owner,initial,y)
        steps.append(dict(failed_faces=selected['worse_faces'],guarded=guard))
        if guard and not selected["worse"] and all(trajectory.proof(j,y)["ok"] for j in jobs):
            return y,steps
        for f in selected["worse_faces"]:
            if f in margins:
                unlock.difference_update(owner.tri[f].tolist())
                margins.pop(f)
            else:
                margins[f]=2.e-7
        if not selected["worse"]:
            break
    return initial,steps


def evaluate(root,site,code,access):
    if any(r not in access for r in code):
        return dict(status='unregistered')
    jobs,keys,proofs=zip(*(inputs.retrieve(root,site,access[m])for m in code))
    need(all(p['visibility']['ok']for p in proofs))
    # A candidate that is impossible even with all primary-side freedoms
    # remains impossible on the smaller common box.
    lift=[row['can_reach'] for row in proofs]
    main,other=jobs
    result=dict(original=lift,original_limit=proofs[0]['proof']['max_gain_mm'],shape=code,
       equal_mask=bool(np.array_equal(main.moving,other.moving)),
       equal_free=bool(np.array_equal(main.free,other.free)),common_free=len(bounds.models(jobs)),
       eligible_counts=[len(j.free) for j in jobs])
    if lift!=['excluded','constructive']:
        return dict(result,status="no_failure_to_success_transition")
    # Both comparisons evaluate the very same byte vector. All checks except
    # the indicated target-normal rule apply against both actual hypotheses.
    y,attempts=seek(jobs,1)
    report=ag.state(jobs,y)
    checks=[dict(gain=bounds.gain(j,y),stats=state['stats'],bends=trajectory.proof(j,y),
                 normals=fp.progress(j,ag.zero(j),y)) for j,state in zip(jobs,report['sides'])]
    result.update(record=report['key_sha'],compared=checks,attempts=attempts)
    ok=all(admissible(q['stats']) and q['bends']['ok'] for q in checks)
    if not ok or checks[0]['gain']['verified_mm']<=ag.TAU:
        return dict(result,status='inconclusive')
    cur=inputs.current(root,site)
    result['visibility']=[stroke_run.endpoint(j,cur,y) for j in jobs]
    if not all(q['ok'] for q in result['visibility']):
        return dict(result,status='endpoint_unverified')
    need(checks[0]['normals']['worse']>0 and checks[1]['normals']['worse']==0
        and result['original_limit']<=ag.TAU)
    # Record the displacements for certificate replay, never a shape key or Blender file.
    movement={str(int(n)):float(d)for n,d in enumerate(main.motion(y)) if d>0}
    return dict(result,status='isolated_normal_constraint',counterexample_mm=movement,authorization=False)


def run(root,dep):
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    out=root/'isolation01'
    out.mkdir()
    descriptor=save(out/'LOCK.json',dict(indices=inputs.indices(root),
        eligibility='all registered excluded_to_constructive transitions among Q→W and E→T',
        algorithm='exploratory',files=sources_lock([HERE/'mechanism.py',HERE/'agreement.py'])))
    verdicts={}
    for key in inputs.index(root):
        todo=inputs.targets(root,key)
        for code in ('QW','ET'):
            start=time.perf_counter()
            ans=evaluate(root,key,code,todo)
            verdicts[key+'-'+code]=save(out/(key+'-'+code+'.json'),dict(ans,elapsed_s=time.perf_counter()-start))
            if 'compared' in ans:
                print(key,code,ans['status'],ans['compared'][0]['gain']['verified_mm'],flush=True)
    verify_sources(loaded(descriptor)['files'])
    return save(out/'RESULTS.json',dict(input=descriptor,entries=verdicts))


if __name__=='__main__':
    ensure_isolated()
    print(run(*[Path(p).resolve(strict=True) for p in sys.argv[1:]]))
