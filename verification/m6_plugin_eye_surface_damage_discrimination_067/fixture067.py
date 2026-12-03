"""Freeze matched ordinary fixtures and one disjoint Chipow holdout patch."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PRIOR_DIR = HERE.parent / "m6_plugin_eye_surface_reconstruction_066"
sys.path.insert(0, str(PRIOR_DIR))
from fixture066 import need, pin, put, read, worker as worker066
import fixture066


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067")
PRIOR = ROOT.with_name("M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066")
CONTRACT = "a2717b1d4d189651c252465e073768999d8ac560:docs/M6_PLUGIN_EYE_SURFACE_DAMAGE_DISCRIMINATION_067_TASK.md"


def prepare(generation):
    layout = ROOT / "fixtures" / generation
    layout.mkdir(parents=True, exist_ok=False)
    development = read(PRIOR / "fixtures/frozen_002/inputs/PUBLIC.json")
    method_input = read(PRIOR / "geometry/SETTINGS_002.json")
    settings = {key: deepcopy(method_input[key]) for key in ("wind", "face")}
    lanes = deepcopy(development["lanes"])
    lanes["face_light"] = deepcopy(lanes["face_normal"])
    lanes["face_light"]["physical_lamp_control"] = True
    holdout = read(PRIOR / "learning/holdout_001/JOB.json")
    native = read(PRIOR / "learning/holdout_001/NATIVE.json")
    need(pin(holdout["only_open"]["path"])["sha256"] == holdout["source"]["sha256"]
         and holdout["group"] == "football character production"
         and all(eye["material_name"] == "Chipow_Appearance" for eye in native["conditions"]),
         "The approved unmodified holdout fixture changed")
    proposal = {"nominal_centers_px": [[288.173, 439.267], [449.173, 440.267]],
                "declared_camera": holdout["camera"], "holdout_source": holdout["source"],
                "frame": holdout["frame"], "material": "Chipow_Appearance",
                "subject": holdout["subject"], "source_family": holdout["group"],
                "placement": "29 original render pixels below the archived approved left and right eye-surface registration; native patch is disjoint from the 066 sampled band",
                "damage_support_mm": 2.75, "damage_peak_mm": .58, "allow_brush_radius_mm": 7.,
                "new_role_in_this_development": True,
                "graft_or_identity_reuse": "Same unchanged archived Chipow role and production group; different native patch. No scene substitution.",
                "controls": "Actual corrupted geometry in an independently prepared copy. No related good mesh, mask or displacement in the runtime job."}
    frozen = put(layout / "DESIGN.json", {"contract": CONTRACT, "control_healthy_lamp_pair_same_source": True,
        "chipow": proposal, "reuse_original_066_patterns": pin(PRIOR / "fixtures/frozen_002/inputs/PUBLIC.json"),
        "held_model_sha": pin(PRIOR / "learning/fit_001/MODEL.json"),
        "mode": "one geometry-only evidence gate, no learned weights changed or refitted",
        "development_patch_sources": [v["asset"] for v in lanes.values()],
        "area_method": "reuse 066 exact common-native-triangle area moments and 0.15 mm tolerance",
        "repeat_floor_mm": .003, "healthy_tolerance_mm": .001})
    # The sole holdout identity, coordinates, scale and limits above precede
    # running any candidate. The builder alone reads the approved healthy mesh.
    script = fixture066.HERE
    try:
        fixture066.HERE = HERE
        output, process = worker066(layout / "private_holdout_builder", holdout["only_open"]["path"], "build_holdout",
                                    registration=proposal, object_name=holdout["subject"])
    finally:
        fixture066.HERE = script
    public = layout / "public"
    public.mkdir()
    settings["chipow"] = output["settings"]
    reg = put(public / "CHIPOW_OWNER_REGISTRATION.json", output["registration"])
    optics = put(public / "CHIPOW_OPTICS.json", output["optics"])
    lanes["chipow"] = {"asset": output["candidate_input"], "registration": reg, "visual": optics, "strength": "moderate"}
    full = put(public / "SETTINGS.json", settings)
    contents = put(public / "PUBLIC.json", {"lanes": lanes, "settings": full, "freeze": frozen, "builder_status": process})
    print(contents)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    opt = cli.parse_args()
    prepare(opt.generation)
