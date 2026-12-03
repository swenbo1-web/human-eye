"""Independently compare actual ordinary outcomes with the exact frozen 066 domains."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

from fixture067 import PRIOR_DIR, PRIOR, need, pin, put, read
sys.path.insert(0, str(PRIOR_DIR))
from surface_score066 import face_score, wind_score, open_arrays, world_report


def score(public, ordinary, out):
    started = perf_counter_ns()
    out.mkdir(parents=True, exist_ok=False)
    inputs = read(public)
    fixed = read(inputs["settings"]["path"])
    sealed = PRIOR / "independent/score_all_002/SCORES.json"
    old = read(sealed)
    baselines = {(row["case"], row["variant"]): row for row in old["scores"]
                 if row["ordinary"].get("path", "").find("physical_002") >= 0
                 or row["case"] == "wind" and row["status"] in {"saved_verified", "previous_verified_draft"}}
    face_healthy = world_report(out/"face_private_healthy", inputs["lanes"]["face_normal"]["asset"]["path"], "Subject")
    healthy = open_arrays(face_healthy["arrays"])
    intake = Path(inputs["builder_status"]["path"]).parent/"NATIVE.json"
    holdout_info = read(intake)
    holdout_truth = open_arrays(holdout_info["private_healthy_native"])
    records = {}
    for case, lane in inputs["lanes"].items():
        result_file = ordinary/case/"RESULT.json"
        result = read(result_file)
        reg = read(lane["registration"]["path"])
        base_receipt = world_report(out/(case+"_base"), lane["asset"]["path"], reg["object_name"])
        base = open_arrays(base_receipt["arrays"])
        row = {"actual_ordinary": pin(result_file), "base_native": base_receipt, "ordinary_status": result["status"],
               "assessment": result.get("assessment"), "physical_preview_status": result.get("preview",{}).get("status"),
               "failure_or_refusal": result.get("preview",{}).get("reason"),
               "wall_ns": result["wall_ns"]}
        if result["status"] == "saved_verified":
            final = open_arrays(result["reopen"]["native"]["native"])
            need(np.array_equal(final["off_points"], base["points"]), "Toggle-off differs from independently reopened original")
        elif result["status"] == "safe_refusal":
            need(result["preview"]["status"] == "no_repair" and not result["preview"]["wrote_shape_key"]
                 and (ordinary/case/"AFTER_PREVIEW_REFUSAL.json").is_file()
                 and not list((ordinary/case/"delivery").glob("*.blend")), "No exact no-write ordinary transaction")
            final = base
        else:
            row["score"] = "unverified"
            records[case] = row
            continue
        if case == "wind":
            row["score"] = wind_score(base, final, reg)
            row["prior_052_comparator"] = baselines.get(("wind", "existing_052_presentation_reference"))
        else:
            truth = holdout_truth if case == "chipow" else healthy
            settings = fixed["chipow" if case == "chipow" else "face"]
            row["score"] = face_score(base, final, truth, reg, settings, .15)
        baseline = baselines.get((case, "geometry"))
        if baseline is not None and baseline.get("score") is not None:
            prior_roi = baseline["score"].get("area_score", {})
            current_roi = row["score"].get("area_score", {})
            for key in prior_roi:
                scope_a, scope_b = prior_roi[key]["before"], current_roi[key]["before"]
                need(scope_a == scope_b, "The ordinary archived comparator has a different frozen primary area")
        row["previous_actual_066"] = baseline
        records[case] = row
    if all(case in records and records[case]["ordinary_status"] == "safe_refusal" for case in ("face_normal","face_light")):
        plain, bright = (records[case]["assessment"] for case in ("face_normal","face_light"))
        need(plain["evaluated_geometry_sha256"] == bright["evaluated_geometry_sha256"]
             and plain["surface_estimate"] == bright["surface_estimate"], "Only-light changed geometry or evidence")
    put(out/"RESULTS.json", {"public": pin(public), "archived_matching_score": pin(sealed), "cases": records,
                            "chipow_private_fixture": pin(intake), "face_private_truth": face_healthy,
                            "wall_ns": perf_counter_ns()-started})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("public", type=Path)
    cli.add_argument("ordinary", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    score(args.public, args.ordinary, args.output)
