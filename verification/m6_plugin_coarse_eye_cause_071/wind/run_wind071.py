"""Pin coarse Wind input and run private read-only foreground and factor studies."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-COARSE-EYE-CAUSE-071" / "wind"
PRIOR = RUNS / "M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069" / "appearance/wind_001"
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_reference_guided_transition_068" / "appearance"))
from run_appearance068 import BLENDER, pin, put, read


def freeze():
    public = ROOT / "public"
    public.mkdir(parents=True, exist_ok=False)
    prior_pin = read(PRIOR / "PREIMAGE_PLAN.json")
    observed = read(PRIOR / "baseline/ACTUAL.json")
    asset = Path(prior_pin["source"]["path"])
    assert pin(asset) == prior_pin["source"]
    renderer = Path(prior_pin["renderer"]["path"])
    assert pin(renderer) == prior_pin["renderer"]
    views = {"front": "front", "oblique": "target_angle"}
    cameras = {name: {key: observed["images"][role]["camera"][key] for key in
                     ("world_camera", "scale", "full_resolution")} for name, role in views.items()}
    approved = {"asset": pin(asset), "object_name": prior_pin["object_name"], "skin_material_slots": [0, 4],
                "frame": [0, 0.0], "units_m": 1.0,
                "eyes": {"screen_left": [[362, 741], [573, 764]], "screen_right": [[817, 761], [1034, 741]]},
                "cameras": cameras}
    ready = public / "APPROVED.json"
    put(ready, approved)
    put(public / "FROZEN.json", {"approved": pin(ready),
        "historical_source_scope": "Actual 068 isolated saved geometry at its original frame, no 069 or 070 shading layer. No healthy target.",
        "camera_receipt": pin(PRIOR / "baseline/ACTUAL.json"),
        "pixels_for_visually_reading_only_canthi": pin(PRIOR / "baseline/front_full.png"),
        "canthi_convention": "Top left raster origin, both eye corners left-to-right within each eye. No pixel marks any damage.",
        "materials_intake": {"0": "Material 01, eyelid/visible eye surround, inspection only",
                             "4": "Material 05, other cheek skin, inspection only without write authority"},
        "frame_and_world_scale": "Native source verified again in the 071 Blender worker.",
        "not_ranker_input": "Private target windows and factor output are kept separately from APPROVED.json."})
    private = ROOT / "factor_plan_001"
    private.mkdir()
    put(private / "PLAN.json", {"approved": pin(ready), "renderer": pin(renderer),
        "optics": prior_pin["optics"], "source": pin(asset), "roles": views,
        "prior_same_camera_originals": {name: pin(PRIOR/"baseline"/f"{role}_full.png")
                                        for name,role in (views | {"portrait":"portrait"}).items()},
        "windows": {"front": {"visible_band": [819,769,1054,848],"other_eye": [358,769,574,848]},
                    "oblique": {"visible_band": [613,766,876,838],"other_eye": [253,752,435,827]}},
        "segments": {"front": [[924,778,924,826], [985,777,985,827], [1030,772,1030,826]],
                     "oblique": [[696,771,696,819], [750,764,750,834], [824,770,824,814]]},
        "secondary_layer_mm": 1.5, "visual_strong_step_dn": 4, "factor_pixel_threshold_dn": 3,
        "lighting_only": {"key_translation_world": [0.0,.62,0.0], "other_lights": "exact original studio"},
        "normals_only": "Disable authored custom normal storage on the same unchanged mesh in private memory, then restore and prove exact identity.",
        "material_factor": "Uniform opaque diffuse per-slot probe versus original materials. Used only to test combined appearance-material sensitivity, not isolate UV color or alpha.",
        "max_witness_groups": 3,
        "scope_rule": "These retrospective visual windows are for causal check and not passed into the ordinary detector."})
    return pin(ready)


def acquire(folder, plan, factor):
    folder.mkdir(parents=True, exist_ok=False)
    spec = read(plan)
    source = Path(spec["source"]["path"])
    assert pin(source) == spec["source"]
    copy = folder / "private.blend"
    shutil.copyfile(source, copy)
    copied = pin(copy)
    assert copied["sha256"] == spec["source"]["sha256"]
    job = folder / "JOB.json"
    if factor == "witness":
        spec["witness_evidence"] = pin(ROOT/"evidence_001"/"RESULTS.json")
    put(job, {"factor": factor, "frozen": pin(plan), **spec})
    profile = folder / "profile"
    profile.mkdir()
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    env["BLENDER_USER_RESOURCES"] = str(profile)
    argv = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "-t", "2", str(copy),
            "--python-exit-code", "83", "--python", str(HERE/"native_wind071.py"), "--", str(job)]
    started = perf_counter_ns()
    with (folder/"BLENDER.log").open("xb") as stdout:
        with subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=stdout,stderr=subprocess.STDOUT,
                              cwd=folder,env=env,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                code = proc.wait(timeout=115)
            except subprocess.TimeoutExpired:
                proc.kill()
                code = proc.wait(timeout=10)
    actual = folder / "ACTUAL.json"
    custody = {"wall_ns": perf_counter_ns() - started, "factor": factor, "pid":proc.pid,
               "status": code, "source_intact": pin(source) == spec["source"],
               "copy_intact": pin(copy) == copied, "capture": pin(actual) if actual.is_file() else None}
    put(folder/"CLOSED.json", custody)
    if code or not custody["source_intact"] or not custody["copy_intact"]:
        raise RuntimeError(f"Wind controlled factor {factor} interrupted; retained {folder}")
    return custody


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    sub.add_parser("freeze")
    capture = sub.add_parser("acquire")
    capture.add_argument("generation")
    capture.add_argument("factors", nargs="+",choices=("baseline","repeat","light_shift","no_custom_normal",
                                                       "uniform_material","witness"))
    args = parser.parse_args()
    if args.operation == "freeze":
        print(freeze(), flush=True)
    else:
        for factor in args.factors:
            print(acquire(ROOT/args.generation/factor, ROOT/"factor_plan_001/PLAN.json", factor), flush=True)
