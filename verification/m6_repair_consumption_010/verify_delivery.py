"""Verify frozen paired study evidence without equating integrity and outcome."""

import argparse
import ast
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import identity,read,write
from freeze import inspect_seal
from probe_jobs import require

CYCLE="M6-REPAIR-CONSUMPTION-010"
PRIOR=HERE.parent/"m6_render_transfer_009"


def bound_evidence(value):
    if isinstance(value, dict):
        if {"path", "bytes", "sha256"} <= value.keys():
            yield value
        else:
            for part in value.values():
                yield from bound_evidence(part)
    elif isinstance(value, list):
        for part in value:
            yield from bound_evidence(part)


def verify():
    start=time.perf_counter()
    checks={}
    seal=inspect_seal()
    release=read("EXECUTION_FREEZE.json")
    for label in ("files","archived"):
        for row in release[label]:
            require(row)
            checks[label+" "+row["path"]]=True
    if release.get("original_release"):
        prior_release=read(require(release["original_release"]))
        old_sources={row["path"]:row for row in prior_release["files"] if row["path"].endswith(".py")}
        new_sources={row["path"]:row for row in release["files"] if row["path"].endswith(".py")}
        checks["started cell and recovered layout use identical common source"] = old_sources==new_sources
        require(release["original_consumer_input_manifest"])
        layout=read("RECOVERY_INPUT_LAYOUT.json")
        checks["seven exact byte copies after c01 terminal failure"] = len(layout["affected"])==7 and all(
            require(row["source_packet"]).read_bytes()==require(row["bound_session_copy"]).read_bytes() for row in layout["affected"])
        require(layout["c01"])
    for p in HERE.glob("*.py"):
        ast.parse(p.read_bytes(),filename=p.name)
        checks["AST "+p.name]=True
    prior_inventory=read(PRIOR/"MANIFEST.json")
    all_prior=True
    for row in prior_inventory["files"]:
        actual=identity(PRIOR/row["path"])
        all_prior &= actual["sha256"]==row["sha256"] and actual["bytes"]==row["bytes"]
    checks["009 archived complete inventory remains fixed"]=all_prior and len(prior_inventory["files"])==1195
    results=read("COSTS.json")
    checks["eight fixed denominators and launch budget"]=len(results["cells"])==8 and results["started_model_consumers"]==8
    checks["four original paired conditions retained"]=len(results["pairs"])==4 and all(row["N"] and row["P"] for row in results["pairs"])
    checks["both routes exact same task prompt"]=len({read(require(row["consumer"]))["common_prompt"]["sha256"] for row in seal["cells"]})==1
    actual_threads=set()
    for sealed,row in zip(seal["cells"],results["cells"]):
        cell=sealed["cell_id"]
        prefix=cell+" "
        decision=read(require(sealed["decision"]))
        state=read(require(sealed["session_state"]))
        consumer=read(require(sealed["consumer"])) if sealed["consumer"] else {}
        checks[prefix+"terminal decision follows launch binding"]=decision["frozen_epoch"]>=release["frozen_epoch"] and decision["frozen_epoch"]<=seal["frozen_epoch"]
        checks[prefix+"terminal manifest matches reporting"]=row["decision"]==sealed["decision"] and row["route"]==sealed["route"]
        checks[prefix+"bounded observed model tools"]=consumer["tool_count"]<=12 and consumer["wall_s"]<=600
        if consumer.get("thread_id"):
            checks[prefix+"isolated new thread identity"]=consumer["thread_id"] not in actual_threads
            actual_threads.add(consumer["thread_id"])
        checks[prefix+"no suggestion on N"]=sealed["route"]=="P" or (row["suggestion_calls"]==0 and row["cold_algorithm_calls"]==[])
        e=row["assessment"]
        if e is None:
            checks[prefix+"missing assessment counted as failure"]=not row["success"]
            continue
        assert row["assessed"]
        require(row["assessed"])
        checks[prefix+"all decision locks before opening withheld inputs"]=release["frozen_epoch"]<=seal["frozen_epoch"]<=e["assessment_input_open_epoch"]<=e["private_target_open_epoch"]
        for name in ("actual_saved_blend","actual_readback","actual_reader_receipt","technical","actual_scene"):
            require(e[name])
            checks[prefix+name+" identity"]=True
        if state.get("current_blend_identity"):
            final_state_blend=require(state["current_blend_identity"])
            checks[prefix+"actual output bytes agree with frozen final session"] = final_state_blend==require(e["actual_saved_blend"])
        if decision.get("saved_blend"):
            checks[prefix+"final decision saved identity"] = require(decision["saved_blend"])==require(e["actual_saved_blend"])
        if decision.get("readback"):
            checks[prefix+"final decision readback identity"] = require(decision["readback"])==require(e["actual_readback"])
        reader=read(require(e["actual_reader_receipt"]))
        checks[prefix+"actual regenerated saved-only mesh"]=reader["input_blend"]["sha256"]==e["actual_saved_blend"]["sha256"] and reader["readback_npz"]["sha256"]==e["actual_readback"]["sha256"] and reader["input_unchanged"] and reader["writer_arrays_or_receipts_read"] is False
        checks[prefix+"full 3 final RGB images"]=len(e["image"]["per_view"])==3 and all(x["sample_count"]==1228800 for x in e["image"]["per_view"].values())
        for view,info in e["image"]["per_view"].items():
            require(info["actual_PNG"])
            checks[prefix+view+" actual final image identity"]=True
        checks[prefix+"eligibility matches gates"]=row["success"]==bool(e["terminal_execution_gate"] and e["technical_status"]=="pass" and e["condition_geometry_pass"])
        if not len([x for x in state["operations"]if x.get("status")=="saved_and_independently_read"]):
            checks[prefix+"unsubmitted original not mislabelled accepted"]=not row["success"]
        for cold in row["cold_algorithm_calls"]:
            r=read(require(cold["receipt"]))
            checks[prefix+"cold proposal v"+str(r["version"])+" planned-only inputs"]=r["cold"] and not r["holdout_read"] and not r["private_target_read"] and r["no_previous_solution_reads"]
            b=[require(part) for part in r["evidence"]]
            probes=read(next(q for q in b if q.name=="PROBES.json"))
            checks[prefix+"cold probe v"+str(r["version"])+" genuine 009 renders"]=probes["images"]==12 and len(probes["candidates"])==6
    checks["eight unique started provider threads"] = len(actual_threads)==8
    audit=read("MODEL_USE_AUDIT.json")
    for ref in bound_evidence(audit):
        require(ref)
        checks["tool audit "+ref["path"]]=True
    checks["audit matches frozen decisions"] = audit["source_decisions_freeze"]==identity(HERE/"ALL_DECISIONS_FREEZE.json") and [
        row["decision"] for row in audit["cells"]]==[row["decision"] for row in seal["cells"]]
    checks["all observed calls recorded"] = sum(audit["tool_counts"].values())==46 and all(
        len(a["calls"])==r["model"]["tool_count"] for a,r in zip(audit["cells"],results["cells"],strict=True))
    comparison=audit["c05_suggestion_comparison"]
    proposal_bytes=[require(comparison[k]).read_bytes() for k in (
        "historic_proposal","fresh_010_proposal","exposed_registered_010_proposal")]
    checks["009 archive and independent cold and exposed payload agree"] = proposal_bytes[0]==proposal_bytes[1]==proposal_bytes[2]
    checks["final model submission distinct from suggestion"] = require(comparison["submitted_010_payload"]).read_bytes()!=proposal_bytes[0] and not results["cells"][4]["assessment"]["tool_adoption"]["direct_acceptance"]
    checks["no model training new paid API or deployment"]=all(results[k]==0 for k in ("training","new_paid_API","new_Google_API","formal_deployment"))
    checks["no owned processes live"]=read("PROCESS_CLEANUP.json")["owned_process_count"]==0
    result=dict(cycle_id=CYCLE,status="pass"if all(checks.values())else "fail",passed=sum(bool(x)for x in checks.values()),total=len(checks),
        checks=checks,totals=results["totals"],started_model_consumers=results["started_model_consumers"],
        prior_009_members=1195,wall_s=time.perf_counter()-start)
    write("DELIVERY_VERIFICATION.json",result)
    print(dict(status=result["status"],passed=result["passed"],total=result["total"],failed=[k for k,x in checks.items()if not x]))
    if result["status"]!="pass":
        raise SystemExit(1)


def manifest():
    files=[identity(q)for q in sorted(HERE.rglob("*"))if q.is_file()and q.name not in ("MANIFEST.json","HANDOFF.json")]
    write("MANIFEST.json",dict(cycle_id=CYCLE,files=files,file_count=len(files),bytes=sum(x["bytes"]for x in files),
        scope="Entire 010 local output inventory other than this inventory and postcommit handoff. Old assets remain externally identified."))
    print(dict(files=len(files),bytes=sum(x["bytes"]for x in files)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("verify","manifest"))
    {"verify":verify,"manifest":manifest}[parser.parse_args().phase]()
