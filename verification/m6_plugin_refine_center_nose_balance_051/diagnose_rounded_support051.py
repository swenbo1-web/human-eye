"""Recompute the frozen lift and the precise support failure in candidate_002."""

import ast
from hashlib import file_digest
from heapq import heappop, heappush
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
from types import SimpleNamespace

import numpy as np

from human_eye_plugin.local_refine_center_nose_balance import solve, verify_candidate


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_local_profile_037"))
from native037 import load_snapshot

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051")
SLOT = ROOT / "ordinary/candidate_002"
NATIVE = "human_eye_plugin/local_refine_native.py"
SOLVER = "human_eye_plugin/local_refine_center_nose_balance.py"
COMMIT = "243a4c7e14366a09a4cfe1316ec9df236b5b347c"
ENDPOINT_FIELDS = ("world", "triangles", "polygons", "triangle_loops", "material_slots", "matrix")


def pin(path):
    with path.open("rb") as stream:
        return {"path": str(path), "sha256": file_digest(stream, "sha256").hexdigest(), "bytes": path.stat().st_size}


def read(path):
    return json.loads(path.read_bytes())


def frozen_functions():
    source = subprocess.check_output(["git", "show", COMMIT + ":" + NATIVE])
    blob = subprocess.check_output(["git", "rev-parse", COMMIT + ":" + SOLVER]).strip()
    assert blob == subprocess.check_output(["git", "hash-object", SOLVER]).strip()
    functions = {"brush", "distances", "shape_key_write_coordinates"}
    constants = {"STRENGTH_FRACTIONS", "MAX_NONZERO_VERTICES", "MAX_SLOPE"}
    body = []
    for row in ast.parse(source).body:
        if isinstance(row, ast.FunctionDef) and row.name in functions:
            body.append(row)
        elif isinstance(row, ast.Assign) and any(isinstance(target, ast.Name) and target.id in constants for target in row.targets):
            body.append(row)

    def require(pass_, message):
        if not pass_:
            raise ValueError(message)

    context = {"np": np, "heappop": heappop, "heappush": heappush, "require": require}
    exec(compile(ast.Module(body=body, type_ignores=[]), "<frozen-native>", "exec"), context)
    return context, blob.decode()


def main():
    native, solver_blob = frozen_functions()
    actual = SLOT / "BALANCE_PLAN.json"
    plan = read(actual)["body"]
    assert plan["error"].endswith("local_refine_center_nose_balance_solver_outside_support") and not plan["host_mutation_started"]
    source_paths = {stage: SLOT / f"states/{stage}/before_read/NATIVE.npz" for stage in ("base", "subtle", "light")}
    arrays = {}
    for stage, path in source_paths.items():
        with np.load(path, allow_pickle=False) as payload:
            arrays[stage] = dict(payload)
    base, subtle, light = (arrays[name] for name in ("base", "subtle", "light"))
    proof = read(SLOT / "LIVE_BALANCE_051.json")["local_refine"]["registration"]
    reference = read(SLOT / "OPPOSITE_EYE_DOSSIER.json")
    allowed = np.isin(np.arange(len(base["local"])), proof["transition_vertices"])
    protected = np.isin(np.arange(len(base["local"])), list(set().union(*proof["hard_regions"].values())))
    metres = proof["units_m"]
    radius = proof["max_radius_m"]
    weights, edges, lengths = native["brush"](SimpleNamespace(world=base["world"], faces=base["triangles"]),
                np.asarray(proof["point_world"]), allowed, proof["source_vertices"], radius, metres)
    direction = np.asarray(proof["view_direction_outward"])
    direction = direction / np.linalg.norm(direction)
    delta = weights[:, None] * direction * (native["STRENGTH_FRACTIONS"]["light"] * radius / metres)
    support = read(SLOT / "LIGHT_PLAN.json")["body"]["visible_support"]
    delta[support["fixed_vertices"]] = 0
    encode = native["shape_key_write_coordinates"]
    forecast = encode(base["local"], delta, base["matrix"])
    assert np.array_equal(forecast, light["local"])
    moving = np.any(forecast != base["local"], axis=1)
    assert int(moving.sum()) == support["retained_moved_vertex_count"]

    # The earlier complete scene capture provides the original companion surfaces.
    context = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048") / "native/base"
    endpoint = load_snapshot(context)
    assert all(np.array_equal(base[key], endpoint["subject"][key]) for key in ENDPOINT_FIELDS)
    endpoints = [dict(endpoint, subject={key: row[key] for key in ENDPOINT_FIELDS}, material_binding=reference["material_binding"])
                 for row in (base, subtle, light)]

    def solve_again(value):
        start = perf_counter_ns()
        scaled, diagnostics = solve(*endpoints, proof, reference, light_delta=value, allowed_vertices=allowed,
            protected_vertices=protected, edges=edges, lengths=lengths, max_slope=native["MAX_SLOPE"],
            deadline_ns=start + 30_000_000_000)
        return scaled, diagnostics, perf_counter_ns() - start

    old, old_receipt, old_wall = solve_again(delta)
    restricted = delta.copy()
    restricted[~moving] = 0.
    assert np.array_equal(encode(base["local"], restricted, base["matrix"]), forecast)
    new, new_receipt, new_wall = solve_again(restricted)
    assert np.any(old[~moving]) and not np.any(new[~moving])
    actual_native = encode(base["local"], new, base["matrix"])
    assert np.array_equal(actual_native[~moving], base["local"][~moving])
    predicted_world = actual_native @ base["matrix"][:3, :3].T + base["matrix"][:3, 3]
    trial = dict(endpoints[0], subject={**endpoints[0]["subject"], "world": predicted_world})
    validation = verify_candidate(*endpoints, trial, proof, reference, allowed_vertices=allowed,
                                  protected_vertices=protected, deadline_ns=perf_counter_ns() + 30_000_000_000)

    def nominal_only(value):
        return [{"native_vertex": int(i), "world_amount_mm": float(np.linalg.norm(value[i]) * metres * 1000.)}
                for i in np.flatnonzero(np.any(value != 0., axis=1) & ~moving)]

    output = ROOT / "audit/ROUNDED_SUPPORT_DIAGNOSTIC.json"
    record = {"frozen_commit": COMMIT, "solver_blob": solver_blob, "raw_refusal": pin(actual),
              "actual_plan": pin(SLOT / "LIGHT_PLAN.json"), "actual_stage_arrays": {s: pin(path) for s, path in source_paths.items()},
              "unchanged_occluders_from_earlier_complete_read": pin(context / "NATIVE.npz"),
              "ordinary_light_recomputed_exact": True, "actual_light_moved": int(moving.sum()),
              "original_nominal_outside": nominal_only(delta), "solver_retained_outside": nominal_only(old),
              "restrict_outside_does_not_change_light_forecast": True, "solver_after_restriction_outside": nominal_only(new),
              "original_sweeps": old_receipt["solver_sweeps"], "original_wall_ns": old_wall,
              "restricted_sweeps": new_receipt["solver_sweeps"], "restricted_wall_ns": new_wall,
              "restricted_forecast_checks": validation, "blender_starts": 0, "shape_or_delivery_writes": 0}
    with output.open("x", encoding="utf8", newline="\n") as out:
        json.dump(record, out, indent=2, allow_nan=False)
        out.write("\n")
    print(json.dumps({"receipt": pin(output), "actual_moved": record["actual_light_moved"],
                      "nominal_outside": record["original_nominal_outside"], "solver_outside": record["solver_retained_outside"],
                      "after_exact_restriction": validation["status"], "checks": validation["checks"]}))


if __name__ == "__main__":
    main()
