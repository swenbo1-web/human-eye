"""Independently reopen the fixed three Blender files without writing scenes."""
import argparse
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_local_profile_037"))
from native037 import BLENDER, LIMITS, _run_blender, load, receipt, write

RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048"
REG = RUNS / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021/fixture/REGISTRATION.json"
REG_EVIDENCE = REG.with_name("REGISTRATION_EVIDENCE.json")
DELIVERIES = RUNS / "M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041/deliverables/DELIVERABLES.json"
PLAN = "d4b812ca64e5d8aeb1ef80b446931f5ba54d952f"
BASE_SHA = "0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"


def freeze():
    evidence = load(REG_EVIDENCE)
    registration = load(REG)
    delivery = load(DELIVERIES)
    assert evidence["current_blend"]["sha256"] == BASE_SHA
    assert registration["source_triangle"] == 50570 and registration["view_direction_outward"] == [1, 0, 0]
    assert len(registration["hard_regions"]["contralateral_eye"]) == 483
    assert len(registration["hard_regions"]["lower_lid"]) == 518
    sources = {"base": evidence["current_blend"],
               **{k: v["blend"] for k, v in delivery["samples"].items()}}
    assert set(sources) == {"base", "subtle", "light"}
    for source in sources.values():
        assert receipt(source["path"]) == source
    camera = evidence["registered_camera"]
    assert camera["scale"] == .112 and camera["resolution"] == [720, 720]
    # The screen midpoint between the two old eye landmarks is used only for
    # conservative whole-side motion counting, not to register the skin.
    eye_x = np.mean([location[0] for location in camera["eyes"].values()])
    split = (eye_x-camera["resolution"][0]/2)*camera["scale"]/camera["resolution"][0] + camera["world_camera"][1][3]
    RAW.mkdir(exist_ok=True)
    write(RAW / "INPUTS.json", {
        "contract": PLAN, "inputs": sources, "registration": registration,
        "registration_source": receipt(REG), "original_camera_source": receipt(REG_EVIDENCE),
        "delivery_source": receipt(DELIVERIES), "registered_front_camera": camera,
        "coarse_search_pixels": {"target": [458, 419], "reference": [223, 419]},
        "coarse_faces": {"target": 50570, "reference": 16730},
        "axes": {"outward": [1, 0, 0], "screen_right": [0, 1, 0], "up": [0, 0, 1]},
        "reference_side_motion_only_world_y_cut": float(split),
        "single_profile_guards_mm": LIMITS, "contains_no_comparative_scores": True,
    })


def reopen(state):
    cfg = load(RAW / "INPUTS.json")
    leaf = RAW / "native" / state
    leaf.mkdir(parents=True, exist_ok=False)
    _run_blender(BLENDER, {"source": cfg["inputs"][state], "registration": cfg["registration"], "stage": state},
                 leaf, 60)


def protection():
    root = RAW / "native"
    cfg = load(RAW / "INPUTS.json")
    reg = cfg["registration"]
    base_record = load(root/"base"/"NATIVE.json")
    base = np.load(root/"base"/"NATIVE.npz", allow_pickle=False)
    source = base["world"]
    hard = {k: np.asarray(v, dtype=int) for k, v in reg["hard_regions"].items()}
    reference_side = np.flatnonzero(source[:, 1] <= cfg["reference_side_motion_only_world_y_cut"])
    # The registered protection mask is exact. This radius is an additional,
    # conservative check on scene edits, not a transfer or writing permission.
    outside = np.flatnonzero(np.linalg.norm(source - reg["point_world"], axis=1) > reg["max_radius_m"])
    outside_transition = np.setdiff1d(np.arange(len(source)), reg["transition_vertices"])
    subsets = {**hard, "entire_reference_half": reference_side, "outside_registered_radius": outside,
               "outside_registered_transition_vertices": outside_transition}
    notes = {}
    for name in ("subtle", "light"):
        rec = load(root/name/"NATIVE.json")
        assert rec["status"] == base_record["status"] == "captured"
        for field in ("scene", "view_layer", "object", "frame", "units_m", "registered_triangle", "material_binding",
                      "occluder_arrays", "observed_scene_objects"):
            assert rec[field] == base_record[field], (name, field)
        with np.load(root/name/"NATIVE.npz", allow_pickle=False) as actual:
            for key in base.files:
                if key in {"local", "world"} or key.startswith("shape_key_"):
                    continue
                assert np.array_equal(base[key], actual[key]), (name, key)
            move_mm = np.linalg.norm(actual["world"]-source, axis=1)*reg["units_m"]*1000
            affected = np.flatnonzero(move_mm)
            metrics = {k: {"count": int(len(rows)), "moved": int(np.count_nonzero(move_mm[rows])),
                           "maximum_mm": float(move_mm[rows].max(initial=0))} for k, rows in subsets.items()}
            assert all(row["moved"] == 0 for row in metrics.values()), (name, metrics)
            notes[name] = {"counts": metrics, "total_moved": int(len(affected)), "native_moved_ids": affected.tolist(),
                           "max_mm": float(move_mm.max()), "topology_and_other_surfaces_exact": True,
                           "native_reopen": receipt(root/name/"NATIVE.json"), "shape_keys": rec["shape_keys"]}
    base.close()
    write(root/"PROTECTION.json", {
        "base": receipt(root/"base"/"NATIVE.json"), "subject_points": int(len(source)),
        "status": "exact_coordinate_protection_pass", "normal_reference_use": "comparison only", "drafts": notes,
    })


if __name__ == "__main__":
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("stage", choices=("base", "drafts"))
    if command.parse_args().stage == "base":
        freeze()
        reopen("base")
    else:
        if not (RAW/"registration"/"FROZEN.json").is_file():
            raise FileNotFoundError("Baseline-only anatomical registration must be sealed before reading draft geometry.")
        for draft in ("subtle", "light"):
            reopen(draft)
        protection()
