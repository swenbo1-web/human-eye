"""Check the half-stroke proposal on frozen inputs without loading Blender."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import file_digest
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_guided_refine_actions_028"))
from check_feasibility028 import ARCHIVE, arrays_digest, checked, read
from human_eye_plugin.local_refine_native import sparse_strength_feasibility
from human_eye_plugin.local_refine_sparse_profile import half_stroke_progress, propose


def test_case(name):
    score = read(ARCHIVE / "scoring" / name / "native/INDEPENDENT_SCORE.json")
    before = read(checked(score["before_input"]))
    old = Path("D:/HumanEye/runs/M6-PLUGIN-GUIDED-REFINE-ACTIONS-028")
    folder = old / "engineering/guided_b_002" / name
    evidence = read(folder / "MEASURE_1.json")["body"]["target_evidence"]
    bound = read(folder / "STAGE.json")["scope"]
    src = checked(before["native_before"]["arrays"])
    pristine = deepcopy(evidence)
    with np.load(src, allow_pickle=False) as grid:
        original = SimpleNamespace(points=grid["local"], base=grid["local"],
                                   matrix=grid["matrix"], world=grid["world"])
        scope = {"original": original, "metres": bound["metres_per_blender_unit"],
                 "weights": grid["weights"], "edges": grid["edges"],
                 "lengths": grid["edge_lengths_m"], "direction": np.array(bound["outward_world"]),
                 "radius": bound["radius_mm"]/1000, "key": None, "active": None}
        trusted = {"trial_limits": {"strengths": ["light", "moderate"], "attempts": 2},
                   "partial_light": True, "allowed_strengths": ["light"],
                   "deadline_ns": perf_counter_ns() + 3_000_000_000}
        subject = SimpleNamespace(data=SimpleNamespace(shape_keys=None))
        original_digest = arrays_digest(original.points)
        approve = sparse_strength_feasibility({**trusted, "target_completion": "allow_half"}, scope, subject, evidence)
        implicit = sparse_strength_feasibility(trusted, scope, subject, evidence)
        strict = sparse_strength_feasibility({**trusted, "target_completion": "full_only"}, scope, subject, evidence)
        disabled = sparse_strength_feasibility({**trusted, "partial_light": False}, scope, subject, evidence)
        assert all("half_light" not in x for x in (implicit, strict, disabled))
        assert implicit["can_assess_half_light"] and "can_assess_half_light" not in strict
        assert approve["considered_strengths"] == ["light"] and approve["trial_attempts_remaining"] == 2
        assert approve["solver_calls"] == strict["solver_calls"] + 1
        assert approve["extra_scene_captures"] == approve["extra_renders"] == 0
        full = approve["options"][0]
        assert full["status"] == strict["options"][0]["status"]
        assert full["status"] == ("budget_insufficient" if name == "holdout" else "insufficient_evidence")
        half = approve["half_light"]
        assert half["status"] == "calculable" and half["stroke_mode"] == "half"
        assert half["maximum_displacement_mm"] <= half["peak_displacement_cap_mm"]
        assert half["total_displacement_mm"] <= half["total_displacement_cap_mm"]
        limits = np.array([point["interval_mm"] for point in evidence["points"]])
        targets = np.maximum(0., limits[:, 0] / 1000 - .000002) * 500
        actual = np.array([marker["axial_change_mm"] for marker in half["markers"]])
        assert np.all(actual > .002) and np.all(actual < targets * 2)
        np.testing.assert_allclose(targets, actual, atol=.002, rtol=0)
        np.testing.assert_allclose([marker["remaining_target_interval_mm"] for marker in half["markers"]],
                                   limits-actual[:, None], atol=1e-12, rtol=0)

        # A legacy caller's full-moderate forecast still matches the saved independent reopen.
        reopened = checked(score["independent_reopen"]["arrays"])
        with np.load(reopened, allow_pickle=False) as after:
            moderate = sparse_strength_feasibility({**trusted, "allowed_strengths": ["moderate"]}, scope, subject, evidence)
            assert moderate["options"][0]["projected_evaluated_coordinates_sha256"] == arrays_digest(after["local"])

        for reason, row in (
            ("sparse_target_required", {"status": "insufficient_evidence", "reason": "sparse_target_required"}),
            ("target_direction_conflict", {"status": "insufficient_evidence", "reason": "target_direction_conflict"}),
        ):
            negative = sparse_strength_feasibility({**trusted, "target_completion": "allow_half"}, scope, subject, row)
            assert negative["reason"] == reason and negative["solver_calls"] == 0 and "half_light" not in negative
        tiny = deepcopy(evidence)
        for point in tiny["points"]:
            # Drive the numeric guard directly, below the real registration's outward threshold.
            point["interval_mm"] = [.005, .006]
        none, report = propose(tiny, original.world, scope["direction"], scope["weights"], scope["edges"],
                               scope["lengths"], scope["metres"], .00068, .55, .000002, half_step=True)
        assert none is None and report["reason"] == "sparse_half_at_or_below_coordinate_resolution"
        fake_zero = [{"axial_change_mm": 0., "lateral_change_mm": 0.}] * 2
        assert not half_stroke_progress(half["half_stroke"], fake_zero, .002)
        exhausted = sparse_strength_feasibility({**trusted, "target_completion": "allow_half"},
                                               {**scope, "bounded_trial_attempts": 2}, subject, evidence)
        assert exhausted["trial_attempts_remaining"] == 0 and exhausted["solver_calls"] == 0
        assert "half_light" not in exhausted
        assert pristine == evidence and original_digest == arrays_digest(original.points)
        assert "bounded_trial_attempts" not in scope and scope["active"] is None
        return {"half_light": half, "full_light_status": full["status"], "source_sha256": file_digest_for(src),
                "solver_calls": approve["solver_calls"], "coordinates_and_trial_counter_unchanged": True,
                "original_target_intervals_unchanged": True, "moderate_saved_regression_exact": True,
                "negative": ["no_target", "conflict", "below_resolution", "zero_progress", "exhausted"]}


def file_digest_for(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = {case: test_case(case) for case in ("holdout", "new_config")}
    with args.out.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
