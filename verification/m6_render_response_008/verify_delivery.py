"""Verify the delivered execution, isolation, quality and complete local inventory."""

import argparse
import ast
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from engine import absolute, require

CYCLE = "M6-RENDER-RESPONSE-008"


def verify():
    started, cpu = time.perf_counter(), time.process_time()
    checks = {}
    e, f, h = read("EVALUATION.json"), read("PROPOSAL_FREEZE.json"), read("HOLDOUT_BINDING.json")
    p, final, weights, solve = read("PROBES.json"), read("FINAL.json"), read("WEIGHTS.json"), read("SOLUTION.json")
    exe, opt, diff = read("EXECUTION_FREEZE.json"), read("OPTIMIZATION_FREEZE.json"), read("OPTIMIZATION_EQUIVALENCE.json")
    for label, rows in (("frozen", exe["files"]), ("archived", exe["archived_execution_sources"]),
                        ("optimization", opt["files"]), ("optimization dependency", opt["dependencies"]),
                        ("first-version snapshot", read("OPTIMIZATION_PLAN.json")["first_version"])):
        for row in rows:
            require(row)
            checks[label+" "+row["path"]] = True
    for path in HERE.glob("*.py"):
        ast.parse(path.read_bytes(),filename=path.name)
        checks["AST "+path.name] = True
    roles = {kind+"_forearm_"+view for kind in ("normal","current") for view in ("side","45")}
    for stage in (weights["actual_data_reads"], solve["direct_data_reads"]):
        actual = [str(row.get("path", row.get("file",{}).get("path",""))).casefold() for row in stage]
        checks["generation excludes held-out bytes and private truth "+str(len(actual))] = not any(
            ("forearm_front" in path and path.endswith(".png")) or any(term in path for term in ("scoring_input","p0/model.blend","raw_proposal","cat_reference.npz"))
            for path in actual)
    checks["generation reads all and only authorized original image roles"] = {row["purpose"] for row in weights["actual_data_reads"] if row["path"].endswith(".png")} == roles
    checks["holdout files bound after freeze"] = h["bound_epoch"] >= f["frozen_epoch"] and h["proposal_freeze"] == identity(HERE/"PROPOSAL_FREEZE.json")
    provenance = e["evaluation_provenance"]
    checks["independent eval reads holdout then target after independent freeze verification"] = f["frozen_epoch"] <= provenance["independently_verified_epoch"] <= provenance["holdout_read_started_epoch"] <= provenance["private_target_read_started_epoch"]
    checks["cold probe 12 PNGs and final three PNGs"] = p["images"] == 12 and final["images"] == 3
    checks["actual per-disk readback and render"] = all(
        row["steps"][phase]["disk_reopen"]["fresh_disk_reopen"] and not row["steps"][phase]["disk_reopen"]["new_process"]
        for row in p["candidates"]+final["candidates"] for phase in ("read","render"))
    checks["actual native proposal rebuilt"] = provenance["exact_frozen_native_readback"] is True
    checks["six axes and one final"] = [(row["axis"],row["sign"]) for row in p["candidates"]] == [(0,1),(0,-1),(1,1),(1,-1),(2,1),(2,-1)] and final["candidate"]["tag"] == "final"
    checks["zero residual and rank"] = solve["zero_control"]["status"] == "pass" and solve["zero_control"]["displacement_world"] == [0,0,0] and solve["rank"] == 3
    checks["technical and private geometry achieved"] = e["technical_status"] == "pass" and e["restoration_quality_pass"] is True
    checks["heldout and fitting improvements"] = e["image_metrics"]["holdout"]["improved"] and e["image_metrics"]["fitting_pooled"]["improved"]
    checks["22 retained geometry and preservation checks"] = sum(bool(x) for x in e["technical"]["checks"].values()) == 22
    checks["positive weights and activity"] = e["coverage"]["positive_weights"]["points"] == f["actual_submission_points"] == e["coverage"]["actual_saved_edit"]["points"]
    checks["optimization bytewise whole RGB proof"] = diff["status"] == "pass" and len(diff["probe_pixel_pairs"]) == 12 and all(x["exact_RGB"] for x in diff["probe_pixel_pairs"])
    checks["optimized reuse no new Bpy"] = diff["new_Blender_processes"] == read("FINAL_REUSE.json")["new_Blender_processes"] == 0
    costs = read("COSTS.json")
    checks["two total actual Blender processes"] = costs["Blender"]["process_count"] == 2
    checks["no model training paid API deployment"] = all(costs[key] == 0 for key in ("new_model_consumers","training","new_paid_API","formal_deployment"))
    checks["owned processes exited"] = read("PROCESS_CLEANUP.json")["owned_process_count"] == 0
    result = dict(cycle_id=CYCLE,status="pass" if all(checks.values()) else "fail",
        checks=checks,passed=sum(checks.values()),total=len(checks),wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu)
    write("DELIVERY_VERIFICATION.json",result)
    print(dict(status=result["status"],passed=result["passed"],total=result["total"],failed=[k for k,v in checks.items() if not v]))
    if result["status"] != "pass":
        raise SystemExit(1)


def manifest():
    files = [identity(path) for path in sorted(HERE.rglob("*"))
             if path.is_file() and path.name not in ("MANIFEST.json", "HANDOFF.json")]
    write("MANIFEST.json",dict(cycle_id=CYCLE,files=files,file_count=len(files),bytes=sum(row["bytes"] for row in files),
        scope="All batch-local evidence except this inventory and the postcommit handoff. Prior 007 evidence remains referenced by frozen identity."))
    print(dict(files=len(files),bytes=sum(row["bytes"] for row in files)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action",choices=("verify","manifest"))
    {"verify":verify,"manifest":manifest}[parser.parse_args().action]()
