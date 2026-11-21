"""Verify the fixed 015 evidence and summarize disjoint measured stages."""

import argparse
import ast
from pathlib import Path
import re
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import identity, read, write
from fixture import CYCLE, BASE, PRIVATE, TRUTH, require, load_npz
import numpy as np

CASES=("normal_A","normal_B","damage_A","damage_B")
LABELS=(*CASES,"diagnostic_B")
PREP={"clean_build","clean_reopen","clean_views","single_dent","damaged_reopen","damage_views"}


def refs(value):
    if isinstance(value,dict):
        if {"sha256","bytes","path"} <= value.keys():
            yield value
        else:
            for part in value.values():
                yield from refs(part)
    elif isinstance(value,list):
        for part in value:
            yield from refs(part)


def time_row(path):
    p=read(path)
    bad=p["label"]=="diagnostic_001"
    return dict(receipt=identity(path),label=p["label"],returncode=p["returncode"],wall_s=p["full_process_wall_s"],
        tree_CPU_s=None if bad else p["tree_cpu_s"],
        sampled_peak_tree_RSS_bytes=None if bad else p["tree_sampled_peak_working_set_bytes"],
        rejected_anomalous_raw_tree_fields=dict(tree_CPU_s=p["tree_cpu_s"],RSS_bytes=p["tree_sampled_peak_working_set_bytes"]) if bad else None)


def same_hash(a,b):
    return a["sha256"]==b["sha256"] and a["bytes"]==b["bytes"]


def verify(owned):
    started=time.perf_counter()
    for p in HERE.glob("*.py"):
        ast.parse(p.read_bytes(),filename=p.name)
    plan,prep,lock,res,dlock,diag=(read(name) for name in (
        "PLAN.json","PREPARED.json","MAIN_FREEZE.json","RESULTS.json","DIAGNOSTIC_FREEZE.json","DIAGNOSTIC_RESULTS.json"))
    latest=read("EXECUTION_RECOVERY.json")
    for doc in (plan,prep,lock,res,dlock,diag,latest,read("PREPARATION_RECOVERY.json")):
        for ref in refs(doc):
            require(ref)
    if set(lock["cells"])!=set(CASES):
        raise ValueError("four_original_cells_required")
    pre=read("FIT_PREFLIGHT.json")
    legacy=read(require(plan["legacy"]))
    records={**lock["cells"],"diagnostic_B":dlock["cell"]}
    solves={label:read(require(value["solve"])) for label,value in records.items()}
    A,B=(solves["damage_"+letter] for letter in ("A","B"))
    target=load_npz(read(require(lock["truth_descriptor"]))["target"])
    control=load_npz(prep["cases"]["normal"]["initial"]["readback"])
    damage=load_npz(prep["cases"]["damage"]["initial"]["readback"])
    changed=np.flatnonzero(np.any(control["vertices_local"].view(np.uint32)!=damage["vertices_local"].view(np.uint32),axis=1))
    expected_jobs=PREP|{f"{label}_{operation}" for label in LABELS for operation in ("edit","reopen","views")}
    actual_jobs={p.name for p in (PRIVATE/"jobs").iterdir()}
    old_cmd=subprocess.run(["git","diff","--exit-code",BASE,"--","verification/m6_repair_consumption_010"],
                            cwd=HERE.parents[1],capture_output=True)
    costs_outer=[time_row(p)for p in sorted((PRIVATE/"measured").glob("*.json"))]
    jobs=[time_row(p)for p in sorted((PRIVATE/"processes").glob("b_*.json"))]
    checks=dict(
        registered_code_and_candidate_artifacts_bound=True,
        historical_010_tracked_evidence_read_only=old_cmd.returncode==0,
        legacy_exact=legacy["status"]=="exact_numeric_reproduction" and all(legacy["checks"].values()),
        expected_actual_dent_after_native_quantization=changed.tolist()==target["support_ids"].tolist()
            and len(changed)==10 and not np.isin(lock["marker"]["edge"],changed).any(),
        one_dent_saved_and_same_initial_by_route=actual_jobs==expected_jobs
            and all(same_hash(lock["cells"][f"{c}_A"]["initial"]["blend"],lock["cells"][f"{c}_B"]["initial"]["blend"]) for c in ("normal","damage")),
        zero_weight_equivalence_and_angle_response=bool(pre.get("pass",pre.get("passed",all(pre.get("checks",{}).values())))),
        freeze_before_main_truth_then_single_diag=plan["epoch"]<lock["epoch"]<=res["private_truth_opened_epoch"]<=res["assessment_complete_epoch"]
            <dlock["epoch"]<=diag["private_truth_opened_epoch"],
        diagnostic_triggered_by_failed_public_routes=res["diagnostic_required"] is True
            and res["method_pass"]=={"A":False,"B":False} and diag["main_candidates_changed"] is False,
        method_common_inputs=all(A["fit"][key]==B["fit"][key] for key in (
            "initial_parameters","bounds","specification")) and A["localization"]["center_source_id"]==B["localization"]["center_source_id"]
            and A["planned_weight"]==0. and B["planned_weight"]==1.
            and same_hash(A["public_input"],B["public_input"]),
        distinct_condition_access_denied=all(x["guard"]["other_condition_denied"] is True and len(x["guard"]["denied_paths"])==1 for x in solves.values()),
        both_normal_reopens_bitwise_and_zero_rgb=all(res["cells"]["normal_"+letter]["contract_pass"]
            and res["cells"]["normal_"+letter]["changed_native_points"]==0
            and res["cells"]["normal_"+letter]["image"]["absolute_sum"]==0 for letter in ("A","B")),
        all_saved_reopens_technical=all(row["technical_pass"] for row in [*res["cells"].values(),diag["cell"]]),
        actual_two_view_renders_bound=all(len(row["rendered"])==2 and all(x["samples"]==1228800 for x in row["rendered"])
            and same_hash(row["candidate"]["blend"],row["render_evidence"]["blend"]) for row in records.values()),
        diagnostic_only_masked_IDs_and_no_quality_pass=diag["cell"]["diagnostic_seam"]["outside_true_support_native_bitwise"]
            and diag["diagnostic_pass"] is False,
        no_extra_blender_jobs_or_live_children=len(jobs)==21 and all(j["returncode"]==0 for j in jobs) and owned==0,
        original_two_failures_preserved_only=sum(r["returncode"]!=0 for r in costs_outer)==2
            and {r["label"] for r in costs_outer if r["returncode"]}=={"prepare_001","grid_001"},
        unsupported_diagnostic_outer_CPU_RSS_excluded=any(r["label"]=="diagnostic_001"
            and r["tree_CPU_s"] is None and r["rejected_anomalous_raw_tree_fields"]["tree_CPU_s"]>1000 for r in costs_outer))
    if not all(checks.values()):
        raise ValueError("delivery_checks_failed_"+str([k for k,v in checks.items() if not v]))
    solve_cost={}
    for label,record in records.items():
        s=solves[label]
        solve_cost[label]=dict(worker=record["solve_process"],localizer_wall_s=s["localization"]["wall_s"],
            fit_wall_s=s["fit_wall_s"],worker_wall_s=read(require(record["solve_process"]))["wall_s"],
            CPU_s=s["CPU_s"],exact_residual_calls=(s["fit"].get("optimizer") or {}).get("actual_residual_calls"))
    cost=dict(cycle_id=CYCLE,outer_phases=costs_outer,
        outer_measured_wall_s=sum(r["wall_s"]for r in costs_outer),
        outer_trusted_partial_CPU_s=sum(r["tree_CPU_s"]for r in costs_outer if r["tree_CPU_s"] is not None),
        outer_trusted_max_sampled_tree_RSS_bytes=max(r["sampled_peak_tree_RSS_bytes"]for r in costs_outer if r["sampled_peak_tree_RSS_bytes"] is not None),
        Blender=jobs,Blender_total_wall_s=sum(r["wall_s"]for r in jobs),
        Blender_total_CPU_s=sum(r["tree_CPU_s"]for r in jobs),physical_Blender_launches=len(jobs),
        physical_rendered_frames=14,solver=solve_cost,legacy=legacy["costs"],
        acquisition_shell=dict(wall_s=4.2670187,scope="official ZIP HTTP download, SHA and member listing; uninstrumented CPU/RSS"),
        marker_geometry_setup_wall_s=prep["marker_geometry_setup_wall_s"],
        caveat="Raw diagnostic_001 sampled process tree captured unrelated long-lived PIDs; its CPU/RSS are unusable. Outer wall and independent owned solver/Blender receipts are retained. Component costs are nested in outer phases, never added twice.",
        user_marking_time=None,artistic_acceptance=None,model_sessions=0,training=0,paid_API=0,deployment=0)
    write("COSTS.json",cost)
    write("DELIVERY.json",dict(cycle_id=CYCLE,base=BASE,status="pass",verified=len(checks),checks=checks,
        result=identity(HERE/"RESULTS.json"),diagnostic=identity(HERE/"DIAGNOSTIC_RESULTS.json"),
        passed_main_cells=sum(row["contract_pass"] for row in res["cells"].values()), total_main_cells=4,
        conclusion=diag["decision"], verification_wall_s=time.perf_counter()-started))
    print(dict(status="pass",checks=len(checks),outer_wall=cost["outer_measured_wall_s"],
               Blender_wall=cost["Blender_total_wall_s"],conclusion=diag["decision"]))


def manifest():
    file_paths=[p for p in sorted(HERE.rglob("*"))if p.is_file()
                and p.name not in {"MANIFEST.json","HANDOFF.json"}]
    for link in re.findall(r"\]\(([^)\n]+)\)", (HERE/"REPORT.md").read_text(encoding="utf8")):
        if not link.startswith("https://") and link!="MANIFEST.json" and not (HERE/link).is_file():
            raise ValueError("broken_report_link_"+link)
    rows=[identity(p)for p in file_paths]
    write("MANIFEST.json",dict(cycle_id=CYCLE,files=rows,file_count=len(rows),bytes=sum(r["bytes"] for r in rows)))
    print(dict(files=len(rows),bytes=sum(r["bytes"]for r in rows)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("verify","manifest"))
    p.add_argument("--owned",type=int,default=0)
    args=p.parse_args()
    if args.phase=="verify":
        verify(args.owned)
    else:
        manifest()
