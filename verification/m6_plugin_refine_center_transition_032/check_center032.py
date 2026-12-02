"""Replay the fixed product arithmetic and strict stop with native archived arrays."""
from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.local_refine_center import extend_transition

from score032 import CASES, PRIOR, case_data, checked, need, pin, put, read


def mesh(data, local):
    return SimpleNamespace(points=local, base=data["local"], authored=None, faces=data["triangles"],
        loops=data["loops"], polygons=data["polygons"], matrix=data["matrix"],
        world=local @ data["matrix"][:3, :3].T + data["matrix"][:3, 3])


def check(case):
    data = case_data(case)
    inputs = read(PRIOR / "intake" / (case + ".json"))
    proof = read(checked(inputs["registration"]))
    config = read(checked(inputs["measurement"]))
    reference = read(Path(config["reference"]["path"]))
    original = mesh(data["original"], data["original"]["local"])
    selected = mesh(data["original"], data["selected"]["local"])
    edges = data["edges"]
    lengths = np.linalg.norm(original.world[edges[:, 0]]-original.world[edges[:, 1]], axis=1) * proof["units_m"]
    identity = read(PRIOR / "intake/ACCEPTED_BASELINES.json")[case]["preview"]["evaluated_geometry_sha256"]
    common = (proof, original, selected, reference["object_name"], reference["mesh_name"], reference["pose_keys"],
              identity, data["support"].astype(float), edges, lengths)
    options = {"permission": {"vertices": proof["transition_vertices"], "extra_total_mm": data["extra_budget_mm"]},
               "target_fraction": .5, "completion": "center_and_transition",
               "visible": lambda ids: np.ones(ids.shape, dtype=bool)}
    delta, accepted = extend_transition(config, *common, **options)
    need(delta is not None and accepted["status"] == "proposed", accepted.get("reason", "No proposal"))
    no_motion, strict = extend_transition(config, *common, **{**options, "completion": "every_inner_half"})
    no_ref_delta, no_ref = extend_transition(None, *common, **options)
    invisible, hidden = extend_transition(config, *common, **{**options,
        "visible": lambda ids: np.zeros(ids.shape, dtype=bool)})
    locked = set(proof["source_vertices"])
    permission = {"vertices": [i for i in proof["transition_vertices"] if i not in locked],
                  "extra_total_mm": data["extra_budget_mm"]}
    no_permit_delta, no_permit = extend_transition(config, *common, **{**options, "permission": permission})
    no_budget_delta, no_budget = extend_transition(config, *common, **{**options,
        "permission": {**options["permission"], "extra_total_mm": 0.}})
    need(all(v is None for v in (no_motion, no_ref_delta, invisible, no_permit_delta, no_budget_delta)),
        "A stop condition produced writable motion")
    if case == "face":
        stop = strict["inner_limiting_witness"]
        (edge,) = stop["native_edges"]
        need(strict["status"] == "infeasible" and strict["region_counts"]["inner_points"] == 49
             and stop["source_vertex"] == 8356 and stop["end_is_fixed"] is True and edge["edge"] == [8356,8509]
             and stop["geometric_additional_axial_upper_mm"] < .0041 < stop["requested_additional_axial_mm"],
             "Face strict stop lacks the expected independent original edge witness")
    return {"positive": accepted, "strict": strict, "missing_reference": no_ref, "unwitnessed": hidden,
            "locked_center": no_permit, "zero_additional_budget": no_budget}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[2] / "human_eye_plugin/local_refine_center.py"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    put(args.out, {"scope": "Archived true native inputs with a simulated visibility mask; no Blender, save or model",
                  "product_solver": pin(source), "cases": {case: check(case) for case in CASES}})
    print(pin(args.out))
