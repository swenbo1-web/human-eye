"""Read-only feasibility evidence on the frozen 027 original and saved native arrays."""
from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import file_digest
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType, SimpleNamespace

import numpy as np

# The two pure numerical paths exercised here never need a scene or bpy data.
REPO = Path(__file__).resolve().parents[2]
package = ModuleType("human_eye_plugin")
package.__path__ = [str(REPO/"human_eye_plugin")]
sys.modules[package.__name__] = package
sys.modules["bpy"] = ModuleType("bpy")
sys.modules["mathutils"] = ModuleType("mathutils")
sys.modules["mathutils"].Vector = object
sys.modules["mathutils"].Matrix = object
from human_eye_plugin.local_refine_native import arrays_digest, sparse_strength_feasibility

ARCHIVE = Path("D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027")


def read(path):
    return json.loads(path.read_bytes())


def checked(entry):
    path = Path(entry["path"])
    with path.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == entry["sha256"]
    assert path.stat().st_size == entry["bytes"]
    return path


def test_case(name):
    score = read(ARCHIVE/"scoring"/name/"native/INDEPENDENT_SCORE.json")
    before = read(checked(score["before_input"]))
    stage = read(ARCHIVE/"engineering/live_002"/name/"STAGE.json")
    bound = stage["scope"]
    evidence = stage["before"]["target_evidence"]
    prior_path = checked(before["native_before"]["arrays"])
    after_path = checked(score["independent_reopen"]["arrays"])
    with np.load(prior_path, allow_pickle=False) as original, np.load(after_path, allow_pickle=False) as after:
        state = SimpleNamespace(points=original["local"], base=original["local"],
            matrix=original["matrix"], world=original["world"])
        scope = {"original":state, "metres":bound["metres_per_blender_unit"],
                 "weights":original["weights"], "edges":original["edges"],
                 "lengths":original["edge_lengths_m"], "direction":np.array(bound["outward_world"]),
                 "radius":bound["radius_mm"]/1000, "key":None, "active":None}
        trusted = {"trial_limits":{"strengths":["light","moderate"], "attempts":2},
                   "deadline_ns":perf_counter_ns()+2_000_000_000}
        obj = SimpleNamespace(data=SimpleNamespace(shape_keys=None))
        original_calls = set(scope), arrays_digest(state.points), scope["active"]
        outcomes = sparse_strength_feasibility(trusted,scope,obj,evidence)
        examined = {row["strength"]:row for row in outcomes["options"]}
        assert examined["moderate"]["status"] == "calculable"
        assert examined["moderate"]["projected_evaluated_coordinates_sha256"] == arrays_digest(after["local"])
        assert examined["moderate"]["projected_shape_key_coordinate_sha256"] == stage["preview"]["shape_key_coordinate_sha256"]
        assert examined["moderate"]["predicted_moved_vertices"] == score["movement"]["active_vertices"]
        assert abs(examined["moderate"]["maximum_displacement_mm"] - score["movement"]["maximum_mm"]) < 1e-9
        assert abs(examined["moderate"]["total_displacement_mm"] - score["movement"]["total_mm"]) < 1e-9

        # Audit the exact rational witness separately using archived marker rows.
        proof = outcomes["dose_lower_bound"]
        factors = [Fraction(*pair) for pair in proof["nonnegative_marker_multipliers"]]
        coefficients = {}
        for point, factor in zip(evidence["points"],factors,strict=True):
            for vertex, weight in zip(point["vertices"],point["barycentric"],strict=True):
                coefficients[vertex] = coefficients.get(vertex,Fraction(0)) + factor*Fraction(weight)
        assert all(0 <= weight <= 1 for weight in coefficients.values())
        slack = Fraction(proof["native_marker_slack_mm"])
        bound = sum(a*(Fraction(target)-slack) for a,target in zip(factors,proof["conservative_target_mm"],strict=True))
        assert Fraction(proof["required_native_total_at_least_mm"]) <= bound
        narrowed = sparse_strength_feasibility({**trusted,"allowed_strengths":["light"]},scope,obj,evidence)
        assert narrowed["authorized_strengths"] == ["light","moderate"]
        assert narrowed["considered_strengths"] == ["light"] and len(narrowed["options"]) == 1
        assert narrowed["options"][0]["status"] == examined["light"]["status"]
        if name=="holdout":
            assert narrowed["options"][0]["status"] == "budget_insufficient"
            assert outcomes["solver_calls"] == 1 and narrowed["solver_calls"] == 0
            assert float(bound) > narrowed["options"][0]["total_displacement_cap_mm"]
        stopped = sparse_strength_feasibility(trusted,scope,obj,{"status":"insufficient_evidence","reason":"sparse_target_required"})
        assert stopped["solver_calls"] == 0 and stopped["reason"] == "sparse_target_required"
        assert original_calls == (set(scope),arrays_digest(state.points),scope["active"])
        exhausted = sparse_strength_feasibility(trusted,{**scope,"bounded_trial_attempts":2},obj,evidence)
        assert exhausted["trial_attempts_remaining"] == 0 and exhausted["solver_calls"] == 0
        assert not exhausted["options"]
        json.dumps(outcomes,allow_nan=False)
        return {"prediction":outcomes,"light_only":narrowed,"missing_target":stopped,
                "exhausted":exhausted,"reference_saved_point_count":len(after["local"]),
                "saved_reference_coordinate_match":True,"no_scene_or_write_used":True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    result = {name:test_case(name) for name in ("holdout","new_config")}
    data = json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
    if args.out:
        with args.out.open("x",encoding="utf8",newline="\n") as file:
            file.write(data)
    print(data,end="")


if __name__=="__main__":
    main()
