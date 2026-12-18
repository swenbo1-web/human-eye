"""Prospective numerical pass and one stored selection per rule. No alternate picks."""
from pathlib import Path
from fractions import Fraction as F
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import pin,read,save,loaded,verify,ensure_isolated,verify_sources,HERE,need,sources_lock
import cones
import intake
import ledger
import partial_ledger
import contact
import stroke_run
import normal_run
import agreement as ag
import energy_support
import coherence_run as pilot
from coherence import Atlas
from lattice import Layout
from one_edge import R
import recommend
import relative_bound
import questions_run
import validation_inputs


def location(raw):
    return verify(raw).parent/'base'


def reopen(pointer):
    from human_eye_plugin.reference_snapshot import open_snapshot
    raw=loaded(pointer)
    info,snap=intake.inspect(location(pointer),raw['receipts']['base'])
    need(snap is not None)
    current,_=open_snapshot(**snap)
    at=read(location(pointer)/'workspace/PROFILE.json')['profile']['stations'][2]['point']
    return current,snap,at


def get_job(row,at):
    return stroke_run.load_problem(loaded(row['request']),loaded(row['pair']),at)


def fixed_refs(p,workspace,label):
    raw=loaded(p)
    if raw['stage']!='closed':
        return dict(status="before_session",failure=raw['stage'],origin=p)
    folder=location(p)
    dev=folder/'workspace'
    if not (dev/'REGION.json').exists():
        return dict(status="before_profile",origin=p)
    slot=raw['receipts']['base']
    reader=partial_ledger.partial if read(dev/'PROFILE.json').get('reason')=='m6_read_refused' else ledger.inspect
    wire=reader(folder,slot)
    if not (dev/'STUDY.json').exists():
        return dict(status="no_profile",origin=p,wire=wire)
    current,snap,at=reopen(p)
    registry=loaded(raw["plans"])
    mapped={}
    for tag in ('base','split','smooth'):
        ref=registry['pairs'][tag]
        study,duration=intake.estimate(snap,loaded(ref))
        if tag=='base':
            measure=pin(dev/'STUDY.json')
            need(loaded(measure)==study)
        else:
            measure=save(workspace/(label+'_'+tag+'_scope.json'),study)
        note=mapped[tag]=dict(request=measure,pair=ref,assessment_s=duration)
        if study['status']!="bounded_estimate":
            need(study['status']=='unknown')
            note.update(status='scope_unknown',reason=study.get('reason'))
            continue
        try:
            j=get_job(note,at)
        except ValueError as exc:
            note.update(status="unsupported_geometry",reason=str(exc))
            continue
        need(np.array_equal(j.xyz,current.world) and np.array_equal(j.tri,current.faces))
        note["collision"]=contact.check(j)
        if not note["collision"]["ok"]:
            note["status"]="collision_unknown"
        elif not len(j.free):
            note["status"]="no_free_vertices"
        else:
            note["status"]="candidate"
    return dict(status="issued",origin=p,wire=wire,inputs=mapped)


def estimate(jobs,view,out,name):
    start=time.perf_counter()
    need(np.array_equal(jobs[0].support,jobs[1].support))
    k=ag.SIDES
    try:
        ag.SIDES=128
        y,proof=ag.evaluate_pair(jobs,None,False)
    finally:
        ag.SIDES=k
    prep=dict(status=proof['classification'],paired=proof,geometry_edit_authorized=False)
    prep["keys"]=normal_run.save_keys(out/(name+"_initial.npz"),jobs[0],{"D":y})
    if proof["classification"]!="common":
        return prep
    prep["views"]=[stroke_run.endpoint(j,view,y)for j in jobs]
    if not all(d['ok'] for d in prep["views"]):
        return dict(prep,status="unproved_current_visibility")
    if proof["mixture"]["status"]!="uniform_gain":
        return dict(prep,status="unproven_global_mix")
    model=Atlas(jobs,R)
    bad=model.violations(y)
    prep['prior_violations']=bad
    if not bad:
        prep['prior_energy']=energy_support.certify(model,y)
        if prep['prior_energy']['proof']['verified']:
            return dict(prep,status="already_sufficient")
    q=pilot.one(jobs,R,out,name,view,128)
    prep["local"]=q
    price=q["dual"]["price"]
    if q["status"]=="unresolved" and q["native_layout"]["families"]:
        try:
            result=relative_bound.reprice(model)
            prep["extra"]=result
            if result["upper"]["upper_mm"]<=.021:
                q=dict(q,status="excluded")
                price=result["prices"]
        except (ValueError,ArithmeticError) as e:
            prep['extra_failed']=str(e)
    if q['status']=='excluded':
        layout=Layout(model)
        need(q['native_layout']==layout.receipt)
        prep['choice']=recommend.policy(model,layout,price)
    prep.update(elapsed_s=time.perf_counter()-start,status='robust_'+q['status'])
    return prep


def run(root,dep,part):
    trial=root/'validation/trial01'
    stamp=pin(trial/"MEASURED.json")
    data=loaded(stamp)
    acquisition=loaded(data['lock'])
    verify_sources(acquisition["files"])
    rules=loaded(loaded(acquisition['assignment'])["lock"])
    verify_sources(rules['files'])
    cones.runtime(dep)
    intake.install(loaded(rules['runtime']))
    out=root/'validation'/part
    out.mkdir()
    files=validation_inputs.code()
    lock=save(out/'LOCK.json',dict(frozen=files,raw=stamp,time_ns=time.time_ns(),
             sides=128,radius='1/16',claims='conditional geometry only'))
    panels={}
    for k in loaded(acquisition["assignment"])["order"]:
        cases={}
        work=time.perf_counter()
        block=fixed_refs(data["cases"][k],out,k)
        if block['status']=='issued':
            view,_,at=reopen(block["origin"])
        for arm in ('split','smooth'):
            name=k+'-'+arm
            if block["status"]!='issued':
                item=dict(status=block["status"])
            elif any(block['inputs'][a]["status"]!='candidate'for a in ('base',arm)):
                item=dict(status='source_unavailable')
            else:
                jobs=[get_job(block["inputs"][a],at)for a in ('base',arm)]
                try:
                    item=estimate(jobs,view,out,name)
                except (ValueError,ArithmeticError)as problem:
                    import traceback
                    item=dict(status='unverified',exception=str(problem),stack=traceback.format_exc())
            cases[arm]=save(out/(name+".json"),item)
        print(k,block["status"],[loaded(p)["status"]for p in cases.values()],
              round(time.perf_counter()-work,2),flush=True)
        panels[k]=save(out/(k+'.json'),dict(registration=block,cases=cases))
    verify_sources(files)
    need(len(panels)==33)
    return save(out/"DECISIONS.json",dict(lock=lock,sites=panels))


def score(root,dep,part,expected,output):
    out=root/'validation'/output
    token=pin(root/'validation'/part/'DECISIONS.json')
    need(token['sha256']==expected)
    decision=loaded(token)
    verify_sources(loaded(decision['lock'])['frozen'])
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    out.mkdir()
    answers={}
    for k,p in decision["sites"].items():
        block=loaded(p)
        for arm,evidence in block['cases'].items():
            row=loaded(evidence)
            if row["status"]!="robust_excluded":
                continue
            service=block["registration"]
            view,_,at=reopen(service["origin"])
            jobs=[get_job(service["inputs"][a],at)for a in ('base',arm)]
            model=Atlas(jobs,R)
            choice=row["choice"]
            name=k+'-'+arm
            cache={}
            scores={}
            for which in ('A','B','control'):
                edge=choice[which]
                if edge is None:
                    scores[which]=dict(status="abstained")
                    continue
                if tuple(edge)not in cache:
                    v,_=questions_run.evaluate(root,out,name,jobs,tuple(edge),model,view)
                    cache[tuple(edge)]=save(out/(name+'_'+which+'.json'),v)
                value=cache[tuple(edge)]
                scores[which]=dict(status=loaded(value)["status"],evidence=value)
            print(name,[q["status"]for q in scores.values()],flush=True)
            answers[name]=dict(source=evidence,conditions=scores)
    verify_sources(loaded(decision['lock'])["frozen"])
    return save(out/'RESULTS.json',dict(answers=answers,choices=token))


if __name__=='__main__':
    ensure_isolated()
    print({"run":run,"score":score}[sys.argv[1]](*(Path(v).resolve(strict=True)for v in sys.argv[2:4]),*sys.argv[4:]))
