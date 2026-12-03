"""Recompute the fixed 7 mm target-only profile and check true Blender rays."""
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

from native048 import BLENDER, LIMITS, RAW, _run_blender, load, receipt, write
from native037 import load_snapshot
from section037 import _mat_drift, measure_registered_anchor, profile

WORKER = Path(sys.path[0]) / "../m6_plugin_refine_local_profile_037/rays037.py"


def run():
    began = perf_counter_ns()
    cfg = load(RAW / "INPUTS.json")
    reg = cfg["registration"]
    case = {"registration": reg, "right": cfg["axes"]["screen_right"], "up": cfg["axes"]["up"],
            "outward": cfg["axes"]["outward"], "limits": LIMITS,
            "ray_front_coordinate": cfg["registered_front_camera"]["world_camera"][0][3],
            "ray_range_world": reg["visibility_ray"]["max_distance_world"]}
    assert reg["max_radius_m"] == .007 and reg["units_m"] == 1
    opens = RAW / "native"
    dst = RAW / "registered_profile"
    dst.mkdir(exist_ok=False)
    base = load_snapshot(opens/"base")
    anchor = measure_registered_anchor(base["subject"], reg)
    baseline, reference_detail = profile(base, case, anchor, "horizontal", .5)
    repeat, _ = profile(load_snapshot(opens/"base"), case, anchor, "horizontal", .5)
    assert baseline == repeat and baseline["status"] == "measured"
    records = {}
    for state in ("base", "subtle", "light"):
        state_start = perf_counter_ns()
        sample = base if state == "base" else load_snapshot(opens/state)
        reading = profile(sample, case, anchor, "horizontal", .5)
        if isinstance(reading, dict):
            record = reading
        else:
            record, detail = reading
            record["material_drift_mm"] = _mat_drift(base["subject"], sample["subject"], reference_detail, detail)
            assert record["material_drift_mm"] <= LIMITS["material_drift_limit_mm"]
            checks = [
                {"name": key, "world": row["world"], "native_polygons": row["native_polygons"]}
                for key, row in record["landmarks"].items()
            ]
            checks.extend({"name": f"span_{i}", "world": row["midpoint_world"],
                           "native_polygons": [row["native_polygon"]]}
                          for i, row in enumerate(record["span_witnesses"]))
            leaf = dst/state
            leaf.mkdir()
            _run_blender(BLENDER, {"source": cfg["inputs"][state], "case": case, "queries": checks},
                         leaf, 45, worker=WORKER, required_result="RAYS.json")
            rays = load(leaf/"RAYS.json")
            assert rays["status"] == "pass", state
            center = np.asarray(record["landmarks"]["center"]["world"])
            prior = np.asarray(baseline["landmarks"]["center"]["world"])
            signed = float((center-prior)@np.asarray(case["outward"])) * reg["units_m"] * 1000
            root_control_mm = float(np.dot(
                np.asarray(reg["barycentric"]),
                (sample["subject"]["world"]-base["subject"]["world"])[reg["source_vertices"], 0]
            )) * reg["units_m"] * 1000
            assert abs(signed-root_control_mm) <= LIMITS["position_uncertainty_mm"]
            record.update(outward_motion_mm=signed, source_coordinate_control_mm=root_control_mm,
                          sag_decrease_from_before_mm=baseline["distance_centre_to_own_chord_mm"]
                          - record["distance_centre_to_own_chord_mm"],
                          native_ray_count=len(checks),
                          native_ray_max_difference_mm=max(row["delta_position_mm"] for row in rays["rays"]),
                          native_rays=receipt(leaf/"RAYS.json"))
        records[state] = {"profile": record, "elapsed_ns": perf_counter_ns()-state_start}
    write(dst/"RESULT.json", {
        "semantics": "original_registered_target_profile_only_not_a_healthy_depth",
        "axis_world": case["right"], "span_mm": 7, "same_face_zero_repeat_exact": True,
        "source_reads": {key: receipt(opens/key/"NATIVE.json") for key in records},
        "states": records, "wall_ns": perf_counter_ns()-began,
    })


if __name__ == "__main__":
    run()
