"""Verify shared 009 execution, zero semantics, scores, and the batch inventory."""

import argparse
import ast
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import identity,read,write
from transfer_binding import CASE_IDS,all_sealed,bound,case_directory


def verify():
    wall,cpu=time.perf_counter(),time.process_time()
    checks={}
    source=read("SOURCE_FREEZE.json");inputs=read("EXECUTION_FREEZE.json")
    sealed=all_sealed()
    for group,rows in (("frozen source",source["files"]),("archived execution source",source["archived"])):
        for row in rows:
            bound(row)
            checks[group+" "+row["path"]]=True
    for name,count in (("ALGORITHM_PREFLIGHT.json",30),("ZERO_CAT_PREFLIGHT.json",38)):
        row=read(name)
        checks[name]=row["status"]=="pass" and row["passed"]==row["total"]==count
    for q in HERE.glob("*.py"):
        ast.parse(q.read_bytes(),filename=q.name)
        checks["AST "+q.name]=True
    checks["all four cases frozen and in fixed order"]=tuple(r["case_id"]for r in inputs["cases"])==CASE_IDS and tuple(r["case_id"]for r in sealed["cases"])==CASE_IDS
    checks["preparation precedes transfer proposals"]=source["frozen_epoch"]<=inputs["frozen_epoch"]<=sealed["frozen_epoch"]
    completed=[]
    for meta,case in zip(inputs["cases"],sealed["cases"]):
        name=case["case_id"]; directory=case_directory(name); prefix=name+" "
        local=read(bound(meta["inputs"]))
        prep=read(bound(meta["preparation"]))
        private=read(bound(case["evaluation_binding"]))
        for row in prep["bound_outputs"]:
            bound(row)
        checks[prefix+"input and assessment use independent actual baseline"]=local["initial"]==private["initial"] and prep["independent_saved_role_models"] and prep["independent_rendered_roles"] and private["baseline"]["blend"]!=private["reference"]["blend"]
        checks[prefix+"fixed matched oblique inputs"]=[x["role"]for x in local["images"]["current"]]==["current_forearm_side","current_forearm_45"] and [x["role"]for x in local["images"]["normal"]]==["normal_forearm_side","normal_forearm_45"]
        checks[prefix+"fixed relative case thresholds"]=local["ell"]>0 and read(bound(local["initial"]["spec"]))["normal_editable_RMS_limit"]==.014506080599458708*local["ell"]
        freeze=read(bound(case["proposal"]))
        if case["status"]=="generation_failed":
            bound(freeze["failure"])
            checks[prefix+"failure retained in fixed denominator"]=True
            completed.append(dict(case_id=name,condition=case["condition"],technical_status=None,case_pass=False,operation_status=None,reason="generation_failed"))
            continue
        weights,probes,solve,final,score=[read(directory/(stem+".json")) for stem in ("WEIGHTS","PROBES","SOLUTION","FINAL","EVALUATION")]
        for item in probes["candidates"]+final["candidates"]:
            for role in ("payload","saved_blend","readback","scene","reader_receipt","render_receipt"):
                bound(item[role])
            for image in item["images"]:
                bound(image)
        checks[prefix+"exact six signed probes and actual fit/full images"]=[(x["axis"],x["sign"])for x in probes["candidates"]]==[(axis,sign)for axis in range(3)for sign in (1,-1)] and probes["images"]==12 and final["images"]==3
        checks[prefix+"probe and final disk reopen"]=all(
            candidate["steps"][step]["disk_reopen"]["fresh_disk_reopen"] and not candidate["steps"][step]["disk_reopen"]["new_process"]
            for candidate in probes["candidates"]+final["candidates"]for step in ("read","render"))
        checks[prefix+"zero response control and probe decoder"]=solve["zero_control"]["status"]=="pass" and solve["zero_control"]["displacement_world"]==[0,0,0] and solve["actual_probe_RGB_decoder_source"]["sha256"]==identity(HERE/"fast_png.py")["sha256"]
        checks[prefix+"frozen cutoff"] = freeze["frozen_epoch"]<=sealed["frozen_epoch"]
        provenance=score["evaluation_provenance"]
        checks[prefix+"four seals precede private and heldout reads"] = sealed["frozen_epoch"]<=provenance["independently_verified_epoch"]<=provenance["holdout_read_started_epoch"]<=provenance["private_target_read_started_epoch"]
        checks[prefix+"actual full-source verification"] = provenance["exact_frozen_native_readback"] and provenance["exact_actual_baseline_native"]
        checks[prefix+"independent gate accounting"]=score["case_pass"]==all(score["acceptance_checks"].values())
        checks[prefix+"timed exact result reuse has no Blender"]=read(directory/"FINAL_REUSE.json")["new_Blender_processes"]==0
        if case["condition"]=="normal":
            checks[prefix+"normal zero-support metrics undefined"]=score["restoration_quality_pass"] is None and score["geometry"]["metrics"]["support_0"]["RMSE_reduction_fraction"]is None
        completed.append(dict(case_id=name,condition=case["condition"],technical_status=score["technical_status"],case_pass=score["case_pass"],
            operation_status=score["operation_status"],restoration_quality_pass=score["restoration_quality_pass"],acceptance_checks=score["acceptance_checks"],
            result=identity(directory/"EVALUATION.json"),saved=final["candidate"]["saved_blend"],rank=solve["rank"]))
    tally={kind:dict(passed=sum(r["case_pass"]for r in completed if r["condition"]==kind),total=2)for kind in ("damaged","normal")}
    costs=read("COSTS.json")
    checks["zero model/Pro/training/new paid API/deployment"]=all(costs[k]==0 for k in ("new_model_consumers","new_Pro","training","new_paid_API","formal_deployment"))
    checks["no owned jobs remain"]=read("PROCESS_CLEANUP.json")["owned_process_count"]==0
    result=dict(cycle_id="M6-RENDER-TRANSFER-009",status="pass"if all(checks.values()) else "fail",passed=sum(bool(x)for x in checks.values()),
        total=len(checks),checks=checks,each_case=completed,denominators=tally,contract_pass=all(x["passed"]==x["total"]for x in tally.values()),
        distinction="Evidence verification status is separate from the four-case acceptance outcome.",
        wall_s=time.perf_counter()-wall,CPU_s=time.process_time()-cpu)
    write("DELIVERY_VERIFICATION.json",result)
    print(dict(status=result["status"],checks=result["passed"],total=result["total"],denominators=tally,failed_integrity=[k for k,x in checks.items()if not x]))
    if result["status"]!="pass":
        raise SystemExit(1)


def manifest():
    rows=[identity(p)for p in sorted(HERE.rglob("*"))if p.is_file()and p.name not in ("MANIFEST.json","HANDOFF.json")]
    write("MANIFEST.json",dict(cycle_id="M6-RENDER-TRANSFER-009",files=rows,file_count=len(rows),bytes=sum(r["bytes"]for r in rows),
        scope="All new 009 artifacts, excluding this inventory and postcommit handoff. Archived prior assets remain fixed external references."))
    print(dict(files=len(rows),bytes=sum(r["bytes"]for r in rows)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("verify","manifest"))
    {"verify":verify,"manifest":manifest}[parser.parse_args().action]()
