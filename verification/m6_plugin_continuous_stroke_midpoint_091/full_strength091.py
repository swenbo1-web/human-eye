"""Run the archived 074 Smile condition through the unmodified 091 Blender entry."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_continuous_surface_stroke_074"))
from run074 import old

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091")
ORIGINAL = ROOT.with_name("M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074") / "ordinary_geometry/live_004/smile/continuous_total"
PAST_TRIAL_SHA = "81304d2d243a6bdd1b637ba0f605a6c11fd5ce76e40b4bdec043bde9a7c7018c"
PAST_ARRAY_SHA = "6f873a4e269d4a3ad55490167b09d0205ed52416edae9e37f355f8e7d960910b"
B = "aaa07d3dc734b15d62c7b54e36535ebbd838224f"


def same_as_archived(leaf, generation, method, actual):
    past_trial, past_array = ORIGINAL / "ACTUAL_TRIAL.json", ORIGINAL / "ACTUAL_NATIVE_PREVIEW.npz"
    old.need(old.pin(past_trial)["sha256"] == PAST_TRIAL_SHA
             and old.pin(past_array)["sha256"] == PAST_ARRAY_SHA, "074 native controls changed")
    archived = old.read(past_trial)["value"]["surface_estimate"]["continuous_stroke"]
    live = old.read(leaf / "ACTUAL_TRIAL.json")["value"]["surface_estimate"]["continuous_stroke"]
    with np.load(past_array, allow_pickle=False) as one, np.load(actual, allow_pickle=False) as two:
        same = np.array_equal(one["faces"], two["faces"]) and np.array_equal(one["world_mm"], two["world_mm"])
    calls = live["attempts"]
    exact_fold_fields = bool(len(calls) == 1 and all(
        calls[0].get(key) == value for key, value in archived["attempts"][0].items()))
    passed = bool(same and exact_fold_fields and live["selected_scale"] == 1. and "midpoint" not in live)
    body = {"passed": passed, "identical_active_world_coordinates_and_triangles": same,
            "original_attempt": archived["attempts"], "live_attempt": calls,
            "live_midpoint_attempted": "midpoint" in live, "live_selected_scale": live["selected_scale"],
            "prior_actual_trial": old.pin(past_trial), "prior_actual_npz": old.pin(past_array),
            "actual_trial": old.pin(leaf / "ACTUAL_TRIAL.json"), "actual_npz": old.pin(actual)}
    record = old.put(leaf / "FULL_STRENGTH_CHECK.json", body)
    # This regression consumes one actual preview, then the inherited driver restores the base.
    return {**body, "geometry_score_can_keep": False}, record


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("product", type=Path)
    args = cli.parse_args()
    old.need(old.read(args.product)["product"]["commit"] == B, "The 091 exact product is required")
    old.ROOT, old.SESSION = ROOT, "continuous-full-strength-091"
    old.score = same_as_archived
    result = old.launch(args.generation, args.product, "smile", "continuous_total", "missing", False)
    leaf = ROOT / "ordinary_geometry" / args.generation / "smile" / "continuous_total"
    check = leaf / "FULL_STRENGTH_CHECK.json"
    holds = (check.is_file() and old.read(check)["passed"] and result.get("revert", {}).get("base_evaluated_geometry_exact")
             and result.get("source_unchanged") and result.get("closed", {}).get("process_reaped"))
    aggregate = old.put(leaf / "QUALIFICATION_091.json", {
        "pass": bool(holds), "mode": "actual_production_stdio_and_isolated_blender",
        "outcome": "actual_preview_matches_074_then_exactly_withdrawn" if holds else result["status"],
        "ordinary_result": old.pin(leaf / "RESULT.json"), "check": old.pin(check) if check.exists() else None,
    })
    print(aggregate, flush=True)
    return int(not holds)


if __name__ == "__main__":
    raise SystemExit(main())
