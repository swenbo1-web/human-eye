"""Census of all edges plus one prespecified face for otherwise blocked cases."""
from pathlib import Path
from fractions import Fraction as F
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,read,pin,loaded,save,verify_sources,ensure_isolated,sources_lock,HERE
from coherence import Atlas
import question_cuts as qc
import agreement_run as dr
import paired_inputs as pi
import transition_search as tr
import cones
import intake
import normal_run
import energy_support as energy
import stroke_run


def evaluate(root,workspace,name,jobs,ids,wide,snap):
    label=name+'-'+('-'.join(map(str,ids)))
    m=qc.Together(jobs,ids)
    outcome=dict(edge=list(ids),status="unknown",geometry_edit_authorized=False)
    fallback=None
    try:
        upper,support,layout=qc.bound(m)
        if support is not None:
            outcome.update(status="excluded",certificate=upper)
            return outcome,support
    except (ValueError,ArithmeticError)as exc:
        outcome.update(error=str(exc))
        return outcome,None
    outcome.update(upper=upper["upper"])
    test,y=tr.inner(m,upper["guard"],256,layout)
    outcome["generation"]=test
    if y is None or test['state']['minimum_gain_mm']<=.021:
        return outcome,None
    need(not m.violations(y) and test["state"]["minimum_gain_mm"]<=upper['upper']+2.e-12)
    token=energy.certify(wide,y)
    outcome.update(wider_energy=token,outside=wide.violations(y))
    if token["proof"]["verified"]:
        need(outcome["outside"])
        views=[stroke_run.endpoint(j,snap,y)for j in jobs]
        outcome.update(visibility=views)
        if all(v["ok"]for v in views):
            outcome.update(status="constructed")
    outcome["key"]=normal_run.save_keys(workspace/(label+'.npz'),jobs[0],{"D":y})
    return outcome,None


def study(root,where,name,basecase):
    t=time.perf_counter()
    record=loaded(basecase["input"])
    old=record["dual"]
    site,kind=name.split('-')
    jobs,_,_=dr.pair(root,site,kind)
    wide=Atlas(jobs,qc.R)
    snap=pi.current(root,site)
    all_edges=qc.union(wide)
    available=qc.cut(wide,old["guard"],old["price"],record['native_layout']['equality_faces'])
    need(available<=all_edges)
    start=len(available)
    # The first preselected single and matched control have separate,
    # completed tests. They do not change this ordering or the denominator.
    positive=set()
    pending=set()
    log=[]
    face=basecase["choice"]["focus_face"]
    tri=wide.rows[face][0]
    while available-positive-pending:
        ids=min(available-positive-pending,key=lambda e:(-len(set(e)&set(tri)),e))
        entry,subset=evaluate(root,where,name,jobs,ids,wide,snap)
        if subset is not None:
            next_set=available&subset
            need(ids not in next_set and positive<=next_set)
            entry["new_exclusions"]=len(available)-len(next_set)
            available=next_set
            pending.intersection_update(available)
        elif entry['status']=='constructed':
            positive.add(ids)
        else:
            pending.add(ids)
        log.append(entry)
    need(positive|pending==available)
    output=dict(edges=len(all_edges),after_original_bound=start,probes=log,
                feasible=sorted(positive),excluded=len(all_edges)-len(available),unknown=sorted(pending))
    if not available:
        entry,_=evaluate(root,where,name,jobs,sorted(tri),wide,snap)
        output["triangle"]=entry
    output["elapsed_s"]=time.perf_counter()-t
    return output


def main(root,dep,part):
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    original=pin(root/'tie02/RESULTS.json')
    need(original['sha256']=='b7fef2221abedb475e8efff283567cddf332a7bb40960e73289e3255912aa549')
    seed=loaded(loaded(loaded(original)["original"])["lock"])
    verify_sources(seed['scripts'])
    files=sources_lock(HERE/s for s in ["QUESTIONS.md","tie_certificate.py","questions_run.py","question_cuts.py"])
    out=root/part
    out.mkdir()
    lock=save(out/"LOCK.json",dict(prior=original,code=files,start_ns=time.time_ns(),mode="post hoc"))
    outputs={}
    for k,ref in seed["cases"].items():
        result=study(root,out,k,ref)
        outputs[k]=save(out/(k+".json"),result)
        print(k,result["edges"],result["after_original_bound"],len(result["probes"]),result["feasible"],
              result["unknown"],result.get("triangle",{}).get("status"),round(result["elapsed_s"],1),flush=True)
    verify_sources(files)
    return save(out/"RESULTS.json",dict(lock=lock,cases=outputs))


if __name__=='__main__':
    ensure_isolated()
    print(main(*(Path(v).resolve(strict=True)for v in sys.argv[1:3]),sys.argv[3]))
