"""Check that discarding the old brush's rounded-away tail retains the exact light draft."""
import ast
import json
from heapq import heappop, heappush
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051")
HERE = Path(__file__).resolve().parent


def old_brush():
    source = HERE.parents[1] / "human_eye_plugin/local_refine_native.py"
    module = ast.parse(source.read_bytes())
    keep = {"distances", "brush", "shape_key_write_coordinates"}
    functions = [part for part in module.body if isinstance(part, ast.FunctionDef) and part.name in keep]
    g = {"np": np, "heappush": heappush, "heappop": heappop, "MAX_NONZERO_VERTICES": 2048,
         "require": lambda condition, reason: None if condition else refuse(reason)}
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), g)
    return g["brush"], g["shape_key_write_coordinates"]


def refuse(reason):
    raise ValueError(reason)


def audit(case):
    brush, forecast = old_brush()
    reg = json.loads((case / "LIVE_BALANCE_051.json").read_bytes())["local_refine"]["registration"]
    bound = json.loads((case / "ORDINARY_BIND.json").read_bytes())["body"]
    plan = json.loads((case / "LIGHT_PLAN.json").read_bytes())["body"]["visible_support"]
    with (np.load(case / "states/base/before_read/NATIVE.npz", allow_pickle=False) as base,
          np.load(case / "states/light/before_read/NATIVE.npz", allow_pickle=False) as light):
        world, faces, matrix = base["world"], base["triangles"], base["matrix"]
        eligible = np.zeros(len(world), dtype=bool)
        eligible[reg["transition_vertices"]] = True
        scale = reg["units_m"]
        weights, _, _ = brush(SimpleNamespace(world=world, faces=faces), np.asarray(bound["anchor_world"]),
                              eligible, reg["source_vertices"], reg["max_radius_m"], scale)
        delta = weights[:, None] * np.asarray(bound["outward_world"]) * (bound["strength_caps_mm"]["light"] / 1000 / scale)
        delta[plan["fixed_vertices"]] = 0
        native = np.any(base["local"] != light["local"], axis=1)
        nominal = np.any(delta != 0, axis=1)
        rounded_away = nominal & ~native
        limited = delta.copy()
        limited[~native] = 0
        exact = bool(np.array_equal(forecast(base["local"], delta, matrix), light["local"]))
        restricted = bool(np.array_equal(forecast(base["local"], limited, matrix), light["local"]))
        return {"status": "pass" if exact and restricted and rounded_away.any() else "fail",
                "native_moved_count": int(native.sum()), "nominal_nonzero_count": int(nominal.sum()),
                "rounded_away_vertices": np.flatnonzero(rounded_away).tolist(),
                "rounded_away_nominal_displacement_mm": (np.linalg.norm(delta[rounded_away], axis=1)*scale*1000).tolist(),
                "old_light_matches_native": exact, "restricted_light_matches_native": restricted}


if __name__ == "__main__":
    report = audit(ROOT / "ordinary/candidate_002")
    with (ROOT / "audit/EXACT_SUPPORT_RECOVERY.json").open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write("\n")
    print(report)
    raise SystemExit(report["status"] != "pass")
