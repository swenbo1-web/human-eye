"""Check dependent, bounded, and infeasible joint lifts with frozen 026 regression inputs."""
from __future__ import annotations

import argparse
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from types import ModuleType

import numpy as np


REPO = Path(__file__).resolve().parents[2]
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026")
package = ModuleType("human_eye_plugin")
package.__path__ = [str(REPO / "human_eye_plugin")]
sys.modules[package.__name__] = package

from human_eye_plugin.local_refine_sparse_profile import _joint_marked_lift, propose, target_residuals


def bounded_cases():
    # Fix one corner next to an unmoving outside vertex. The unconstrained
    # weighted projection would cross the allowed edge slope.
    prior = np.array([.15, .10, .10, 0.]) / 1000
    ids = np.array([[0, 1, 2], [0, 1, 2]])
    row = np.array([.4, .3, .3])
    weights = np.array([1., .6, .3, 0.])
    edges, lengths = np.array([[0, 3]]), np.array([.0003])
    args = weights, edges, lengths, .00102, .55, .000002
    target = np.array([.3, .3])
    lift, report, reason = _joint_marked_lift(prior, ids, np.stack((row, row)), target, *args)
    assert reason is None and report["marker_rank"] == 1 and report["bounded_projection_sweeps"] > 0
    np.testing.assert_allclose(row @ lift[ids[0]] * 1000, .3, rtol=0, atol=1e-9)
    np.testing.assert_allclose(lift[0] * 1000, .161, rtol=0, atol=1e-9)
    assert lift[3] == prior[3] and report["outside_marker_vector_unchanged"]
    assert np.all(lift >= 0) and lift.max() <= .00102 and lift.sum() <= .00102 * weights.sum()
    blocked, proof, reason = _joint_marked_lift(
        prior, ids, np.stack((row, [.401, .299, .3])), np.array([.25, .5]), *args)
    assert blocked is None and reason == "sparse_joint_infeasible_shared_vertices"
    pair = proof["infeasible_shared_vertex_difference_mm"]
    assert pair["requested"] > pair["possible"][1]
    return {"dependent_rank": report["marker_rank"], "bounded_sweeps": report["bounded_projection_sweeps"],
            "common_corner_solution_mm": (lift * 1000).tolist(), "infeasible_difference": pair}


def native_wire_boolean():
    vertices = np.zeros((3, 3))
    target = {"vertices":[0, 1, 2], "barycentric":[.3, .3, .4],
              "interval_mm":[np.float64(.001), np.float64(.125)]}
    mark, = target_residuals([target], vertices, vertices, np.array([0., 0., 1.]), 1.)
    value = json.loads(json.dumps(mark))
    assert value["target_interval_within_arrival_tolerance"] is False
    return "ordinary_json_boolean"


def checked(pin):
    path = Path(pin["path"])
    with path.open("rb") as src:
        assert file_digest(src, "sha256").hexdigest() == pin["sha256"]
    assert path.stat().st_size == pin["bytes"]
    return path


def load_026():
    archive = RAW / "candidate_recovery/src/human_eye_plugin/local_refine_sparse_profile.py"
    spec = spec_from_file_location("human_eye_plugin.frozen_026_sparse_profile", archive)
    old = module_from_spec(spec)
    spec.loader.exec_module(old)
    return old.propose


def replay_026(case, fixture, baseline):
    branch = RAW / f"engineering/live_002/{case}_sparse"
    before = json.loads((RAW / fixture / f"truth_private/{case}/PRIVATE.json").read_bytes())["native_before"]
    saved = json.loads((branch / "STAGE.json").read_bytes())
    estimate = saved["preview"]["surface_estimate"]
    out = {}
    with np.load(checked(before["arrays"]), allow_pickle=False) as mesh:
        direction = np.asarray(saved["scope"]["outward_world"])
        metres = saved["scope"]["metres_per_blender_unit"]
        args = (estimate["evidence"], mesh["world"], direction, mesh["weights"], mesh["edges"],
                mesh["edge_lengths_m"], metres, estimate["strength_cap_mm"] / 1000,
                estimate["slope_limit"], estimate["coordinate_rounding_reserve_mm"] / 1000)
        original, old_report = baseline(*args)
        delta, report = propose(*args)
        assert old_report["status"] == report["status"] == "proposed", report.get("reason")
        marker_verts = report["joint"]["marker_vertices"]
        outside = np.ones(len(delta), dtype=bool)
        outside[marker_verts] = False
        assert np.array_equal(original[outside], delta[outside])
        inverse = np.linalg.inv(mesh["matrix"][:3, :3])
        before_local = mesh["local"]
        old_native = (before_local + original @ inverse.T).astype(np.float32)
        new_native = (before_local + delta @ inverse.T).astype(np.float32)
        assert np.array_equal(old_native[outside], new_native[outside])
        actual = (new_native.astype(np.float64) - before_local) @ mesh["matrix"][:3, :3].T
        actual_mm = actual * metres * 1000
        displacement = np.linalg.norm(actual_mm, axis=1)
        i, j = mesh["edges"].T
        slope = np.linalg.norm(actual_mm[i] - actual_mm[j], axis=1) / (mesh["edge_lengths_m"] * 1000)
        assert displacement.max() <= 1.02 and slope.max() <= .55
        assert displacement.sum() <= estimate["fixed_lift_budget_mm"]
        # Private simulated target depths are opened here for grading only.
        truth = json.loads((RAW / fixture / f"truth_private/{case}/PRIVATE.json").read_bytes())
        intent_mm = [point["desired_operator_step_mm"] for point in truth["valid_target_intent"]["points"]]
        marks = [weights @ actual_mm[p["vertices"]] @ direction for p in estimate["evidence"]["points"]
                 for weights in [np.asarray(p["barycentric"])]]
        np.testing.assert_allclose(marks, report["joint"]["conservative_target_mm"], atol=.002, rtol=0)
        assert all(abs(goal - actual) <= .105 for goal, actual in zip(intent_mm, marks, strict=True))
        out = {"marker_vertices": marker_verts, "unchanged_outside_count": int(outside.sum()),
               "native_marker_mm": marks, "residual_to_simulated_target_mm": (np.asarray(intent_mm) - marks).tolist(),
               "max_native_mm": float(displacement.max()), "total_native_mm": float(displacement.sum()),
               "max_native_slope": float(slope.max()), "old_marker_mm": report["joint"]["original_marker_lift_mm"]}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    baseline = load_026()
    results = {"numeric_controls": bounded_cases(), "wire_regression": native_wire_boolean(),
               "frozen_026_arithmetic_only": {
                   name: replay_026(name, fixture, baseline)
                   for name, fixture in (("face", "fixture_026_face_d"), ("holdout", "fixture_026a"))}}
    data = json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf8", newline="\n") as file:
            file.write(data)
    print(data, end="")


if __name__ == "__main__":
    main()
