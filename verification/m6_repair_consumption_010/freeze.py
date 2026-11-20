"""Freeze launch inputs and all terminal cell decisions before private evaluation."""

import argparse
import ast
from pathlib import Path
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import BLENDER,PYTHON,identity,read,write
from probe_jobs import require

CYCLE="M6-REPAIR-CONSUMPTION-010"


def release(preflight_files):
    path=HERE/"EXECUTION_FREEZE.json"
    if path.exists():
        for row in read(path)["files"]:
            require(row)
        return
    plan=read("PLAN.json")
    actual=subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE,text=True).strip()
    if actual!=plan["baseline_commit"] or list((HERE/"private/consumers").rglob("CLAIM.json")):
        raise ValueError("launch_freeze_must_precede_any_model_consumer")
    checks=[]
    for name in preflight_files:
        q=(HERE/name).resolve()
        if not q.is_relative_to(HERE):
            raise ValueError("preflight_must_be_owned")
        record=read(q)
        if record["status"] not in ("pass","ready"):
            raise ValueError("preflight_gate_unmet_"+q.name)
        checks.append(identity(q))
    files=checks+[identity(HERE/name)for name in ("PLAN.json","CONTRACT.md","PRIOR_REVIEW.md","CONSUMER_INPUT_FREEZE.json")]
    inputs=read("CONSUMER_INPUT_FREEZE.json")
    for item in inputs["files"]:
        require(item)
    files.extend(inputs["files"])
    archived=[]
    for script in sorted(HERE.glob("*.py")):
        raw=script.read_bytes();ast.parse(raw,filename=script.name)
        archive=HERE/"private/frozen_sources"/script.name
        archive.parent.mkdir(parents=True,exist_ok=True);archive.write_bytes(raw)
        archived.append(identity(archive));files.append(identity(script))
    dep=HERE.parent
    dependencies=[dep/"m6_shape_train_001/process_runner.py",dep/"m6_refine_001/quality.py",
        dep/"m6_calibration_transfer_007/correspondence.py", dep/"m6_calibration_transfer_007/localized_support.py",
        dep/"m6_calibration_transfer_007/image_inputs.py",dep/"plugin_version_llm_ab_001/run_consumers.py"]
    pil=Path("C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages/PIL")
    dependencies.extend(pil/name for name in ("__init__.py","Image.py","PngImagePlugin.py","_imaging.cp312-win_amd64.pyd"))
    files.extend(identity(item)for item in dependencies)
    write(path,dict(cycle_id=CYCLE,status="ready",base_commit=actual,frozen_epoch=time.time(),
        files=files,archived=archived,sequence=plan["sequence"],consumer=plan["consumer"],
        tool_preflights=checks,Blender=identity(BLENDER),numerical_Python=identity(PYTHON),new_model_consumers_at_freeze=0,
        scope="Execution and neutral inputs. No private evaluation assets or prior proposal bytes are exposed to consumer."))
    print(dict(status="ready",bindings=len(files),sources=len(archived)))


def all_decisions():
    q=HERE/"ALL_DECISIONS_FREEZE.json"
    if q.exists():
        return inspect_seal()
    plan=read("PLAN.json")
    release=read("EXECUTION_FREEZE.json")
    if release["status"]!="ready" or release["sequence"]!=plan["sequence"]:
        raise ValueError("model_execution_plan_changed")
    assignments=[]
    for item in plan["sequence"]:
        cell=item["cell_id"]
        folder=HERE/"private/consumers"/cell
        decision=folder/"FINAL_DECISION.json"
        value=read(decision)
        if value["cell_id"]!=cell:
            raise ValueError("terminal_decision_bound_to_other_cell")
        claim=folder/"CLAIM.json"
        receipt=folder/"CONSUMER.json"
        state=HERE/"private/sessions"/cell/"session.json"
        assignments.append(dict(item,decision=identity(decision),session_state=identity(state),
            claim=identity(claim)if claim.exists()else None,consumer=identity(receipt)if receipt.exists()else None))
    if len(assignments)!=8:
        raise ValueError("exactly_eight_terminal_records_required")
    write(q,dict(cycle_id=CYCLE,status="eight_decisions_frozen",frozen_epoch=time.time(),cells=assignments,
        source_freeze=identity(HERE/"EXECUTION_FREEZE.json"),scope="No target/held-out PNG bytes read during freeze. Case assessment may now proceed."))
    return inspect_seal()


def inspect_seal():
    sealed=read("ALL_DECISIONS_FREEZE.json")
    if sealed["status"]!="eight_decisions_frozen" or [x["cell_id"]for x in sealed["cells"]]!=[f"c{i:02d}" for i in range(1,9)]:
        raise ValueError("all_eight_decisions_not_frozen")
    require(sealed["source_freeze"])
    for row in sealed["cells"]:
        for key in ("decision","session_state","claim","consumer"):
            if row[key] is not None:
                require(row[key])
    return sealed


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("release","decisions"))
    parser.add_argument("--preflight",action="append",default=[])
    args=parser.parse_args()
    if args.phase=="release":
        if len(args.preflight)<2:
            parser.error("Specify all completed bridge and CLI preflight files")
        release(args.preflight)
    else:
        result=all_decisions()
        print(dict(status=result["status"],cells=len(result["cells"])))
