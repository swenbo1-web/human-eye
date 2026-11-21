"""Verify the sealed 014 screen, record measured cost and index evidence."""

import argparse
import ast
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
from screen import BASE, CYCLE, OLD, REF, require, packet, exact, ids
import numpy as np


def verify(owned):
    start = time.perf_counter()
    plan, seal, report, contour = (read(name) for name in (
        "PLAN.json", "NUMERIC_FREEZE.json", "RESULTS.json", "CONTOUR.json"))
    for ref in (*plan["code"], *plan["ledgers"].values(), *plan["source"].values(),
                plan["contract"], plan["public_station_ids_only"], seal["contour"],
                seal["plan"], seal["trial_native_arrays"], report["numeric_freeze"]):
        require(ref)
    for filename in HERE.glob("*.py"):
        ast.parse(filename.read_bytes(), filename=filename.name)
    archives = [p.relative_to(HERE.parents[1]).as_posix() for p in (OLD, REF)]
    subprocess.run(["git", "diff", "--exit-code", BASE, "--", *archives], check=True, cwd=HERE.parents[1])
    trials = packet(seal["trial_native_arrays"])
    init = packet(plan["source"]["initial"])
    final = packet(plan["source"]["final"])
    line, ring = ids(contour["line"]), ids(contour["ring"])
    not_line = np.setdiff1d(init["source_ids"],line)
    outside_both = np.setdiff1d(not_line,ring)
    checks = dict(
        source_and_trial_identifiers_match_bytes=True,
        no_tracked_change_to_prior_sources=True,
        numeric_variants_sealed_before_private_target=plan["epoch"] < seal["epoch"] <= report["private_target_open_epoch"],
        original_and_initial_are_native_exact=exact(init["vertices_local"],trials["unchanged"])
            and exact(final["vertices_local"],trials["original"]),
        both_constraints_exact_zero_on_line=all(exact(trials[key][line],trials["unchanged"][line])
                                                 for key in ("hard_lock","half_ring")),
        hard_lock_does_not_change_any_off_line_row=exact(trials["hard_lock"][not_line],trials["original"][not_line]),
        soft_ring_does_not_touch_other_rows=exact(trials["half_ring"][outside_both],trials["original"][outside_both]),
        soft_ring_uses_fixed_native_half_step=exact(trials["half_ring"][ring],(
            .5*trials["original"][ring].astype(np.float64)+.5*trials["unchanged"][ring].astype(np.float64)).astype(np.float32)),
        original_metrics_match_005=report["original_reproduced"],
        identical_off_line_normal_denominator=all(row["normals"]["normal_editable_outside_line"]["points"]
            == report["denominators"]["normal_editable_outside_line"] == 220 for row in report["variants"].values()),
        no_qualifier_and_required_blender_stop=report["selected"] is None
            and all(not report["variants"][flag]["selectable"] for flag in ("hard_lock","half_ring"))
            and not list((HERE/"private/processes").glob("b_*.json")) and owned==0,
        synthetic_checks_pass=read("CONTOUR_CHECKS.json")["passed"] and
            read("CONTOUR_CHECKS.json")["tests_run"]==14 and
            read("CONTOUR_CHECKS.json")["contour_sha256"]==identity(HERE/"contour.py")["sha256"])
    rows=[]
    for p in sorted((HERE/"private/measured").glob("*.json")):
        process=read(p)
        rows.append(dict(label=process["label"],returncode=process["returncode"],
                         wall_s=process["full_process_wall_s"],tree_CPU_s=process["tree_cpu_s"],
                         peak_tree_RSS_bytes=process["tree_sampled_peak_working_set_bytes"],receipt=identity(p)))
    checks["one_execute_per_fixed_phase"]=len(rows)==4 and {r["label"] for r in rows}=={
        "bind_001","compose_001","assess_001","contour_synthetic_001"} and all(r["returncode"]==0 for r in rows)
    if not all(checks.values()):
        raise ValueError("delivery_checks_failed_" + str([name for name, ok in checks.items() if not ok]))
    costs = dict(cycle_id=CYCLE, actual_phases=rows,
        numeric_study_wall_s=sum(r["wall_s"] for r in rows if r["label"]!="contour_synthetic_001"),
        total_measured_wall_s=sum(r["wall_s"] for r in rows), local_tree_CPU_s=sum(r["tree_CPU_s"] for r in rows),
        max_sampled_tree_RSS_bytes=max(r["peak_tree_RSS_bytes"] for r in rows),
        graph_wall_s=contour["world_path_wall_s"], graph_CPU_s=contour["world_path_CPU_s"],
        scope="Graph timing is included in composition; outer phase sum excludes agent work and report writing.",
        new_Blender=0, new_model_sessions=0, training=0, new_paid_API=0, deployment=0,
        real_operator_annotation_time=None, artist_acceptance=None, whole_task_CPU_RSS=None)
    write("COSTS.json",costs)
    write("DELIVERY.json",dict(cycle_id=CYCLE,base=BASE,status="pass",checks=checks,verified=len(checks),
        recorded_source_refs=len(plan["source"]), stage_decision=report["status"],selected=None,
        results=identity(HERE/"RESULTS.json"), verification_wall_s=time.perf_counter()-start))
    print(dict(status="pass",checks=len(checks),phase_wall=costs["numeric_study_wall_s"],
               graph_wall=costs["graph_wall_s"],phase_wall_with_synthetic=costs["total_measured_wall_s"]))


def manifest():
    files=[identity(path) for path in sorted(HERE.rglob("*")) if path.is_file()
           and path.name not in ("MANIFEST.json","HANDOFF.json")]
    for link in re.findall(r"\]\(([^)\n]+)\)",(HERE/"REPORT.md").read_text(encoding="utf-8")):
        if link!="MANIFEST.json" and not (HERE/link).is_file():
            raise ValueError("missing_report_link_"+link)
    write("MANIFEST.json",dict(cycle_id=CYCLE,files=files,file_count=len(files),bytes=sum(r["bytes"] for r in files)))
    print(dict(files=len(files),bytes=sum(r["bytes"] for r in files)))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("verify","manifest"))
    parser.add_argument("--owned",type=int,default=0)
    args=parser.parse_args()
    if args.phase=="verify":
        verify(args.owned)
    else:
        manifest()
