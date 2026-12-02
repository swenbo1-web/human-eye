"""Validate the 041 planner against captured 040 native data without running Blender."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_occluded_face_040"))

import geometry040 as old
from human_eye_plugin import local_refine_occlusion as occ

SAMPLES = ("wind_open_subtle", "wind_open_light", "face_open_subtle", "face_behind_subtle",
           "wind_behind_subtle", "wind_still_subtle", "wind_front_subtle", "face_front_subtle")


def check_archived(key):
    location = ("baseline_front_001" if "_front_" in key else
                "baseline_still_001" if "_still_" in key else "baseline_controls_001")
    leaf = old.ROOT / "engineering" / location / key
    config = old.data(leaf/"LIVE_PROFILE_039.json")["local_refine"]["registration"]
    archive = leaf/"cold_scene/NATIVE.npz"
    description = old.data(leaf/"cold_scene/NATIVE.json")
    ray = config["visibility_ray"]
    identity = ("object", config["object_name"])
    direction = np.asarray(ray["direction_world"], dtype=np.float64)
    direction /= np.linalg.norm(direction)
    arguments = dict(origin=ray["origin_world"], direction=direction, reach=ray["max_distance_world"],
                     tolerance=2e-6/config["units_m"], metres=config["units_m"], guard=lambda: None)
    with np.load(archive, allow_pickle=False) as native, np.load(
            leaf/"NATIVE_FIXTURE_BASE.npz", allow_pickle=False) as base, np.load(
            leaf/"NATIVE_TRIAL.npz", allow_pickle=False) as trial:
        surfaces = {identity: old.native(base, native)}
        for prefix, occurrence in description["occluder_arrays"].items():
            surfaces["object", occurrence["source"]] = old.native(native, native, prefix+"__")
        snapshot = {"meshes": surfaces, "issues": []}
        forecast = trial["local"].copy()
        count = len(base["local"])
        writable = np.isin(np.arange(count), config["transition_vertices"])
        hard = {name: np.isin(np.arange(count), ids) for name, ids in config["hard_regions"].items()}
        plan, masked, allowance = occ.visible_plan(snapshot, identity, forecast,
            registered_row=config["source_triangle"], writable=writable, hard=hard, **arguments)
        repeated = None
        controls = {}
        if masked is not None:
            kept = np.any(masked != base["local"], axis=1)
            assert int(kept.sum()) == 57 and np.array_equal(masked[kept], forecast[kept]), plan
            assert len(plan["fixed_vertices"]) == 9 and plan["before"]["coverage"]["changed_faces"] == 132, plan
            repeated = occ.check(occ._forecast_snapshot(snapshot, identity, masked), identity, kept,
                                 allowance=allowance, **arguments)
            assert repeated["status"] == "clear" and repeated["work"]["cleared_faces"] == 132, repeated
            assert allowance.box_rows <= occ.MAX_BOX_ROWS and allowance.exact_pairs <= occ.MAX_EXACT_PAIRS
            assert allowance.clip_units <= occ.MAX_CLIP_WORK
            center, _, _ = occ.visible_plan(snapshot, identity, forecast, registered_row=49991,
                                             writable=writable, hard=hard, **arguments)
            assert center["status"] == "unavailable" and center["reason"] == "visible_support_registered_center_not_clear"
            deprived, _, _ = occ.visible_plan(snapshot, identity, forecast,
                registered_row=config["source_triangle"], writable=writable,
                hard={name: np.zeros_like(flag) for name, flag in hard.items()}, **arguments)
            assert deprived["status"] == "unavailable"
            assert deprived["reason"] == "visible_support_competitor_not_registered_static_protection"
            controls = {"center_would_freeze": center["reason"], "without_registered_hard_edge": deprived["reason"]}
        expected = "unavailable" if "_front_" in key else "unneeded" if key.startswith("face") else "qualified"
        assert plan["status"] == expected, plan
        return {"plan": plan, "masked_forecast_recheck": repeated, "work_total": dict(vars(allowance)),
                "configuration": old.receipt(leaf/"LIVE_PROFILE_039.json"), "additional_controls": controls}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    settings = parser.parse_args()
    settings.destination.parent.mkdir(parents=True, exist_ok=True)
    results = {key: check_archived(key) for key in SAMPLES}
    with settings.destination.open("x", encoding="utf8") as stream:
        json.dump({"scope": "pure frozen native array replay, no real host or write",
                   "old_arithmetic_regressions": old.sampled_cases(), "results": results}, stream, indent=2)
    for key, row in results.items():
        print(key, row["plan"]["status"], row["plan"].get("suppressed_vertices"), row["work_total"])


if __name__ == "__main__":
    main()
