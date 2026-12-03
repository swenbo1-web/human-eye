"""Freeze a sparse Face profile; admit it with independent Blender first-hit evidence."""
from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PREVIOUS = REPO / "verification/m6_plugin_eye_surface_reconstruction_066"
sys.path.insert(0, str(PREVIOUS))
from fixture066 import BLENDER, BLENDER_SHA, need, pin, put, read

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068/face")
OLD = RAW.parent.with_name("M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066")
CONTRACT = "d964a77e3cced5a69b11da112d210f94601dda30:docs/M6_PLUGIN_EYE_REFERENCE_GUIDED_TRANSITION_068_TASK.md"
SITES = (("center", 0.), ("inner_nasal", -1.25), ("inner_outer", 1.25),
         ("shoulder_nasal", -4.), ("shoulder_outer", 4.))


def checked(stamp):
    file = Path(stamp["path"])
    need(pin(file) == stamp, "Frozen source stamp differs")
    return file


def run_backend(path, job):
    path.mkdir(parents=True, exist_ok=False)
    saved = put(path / "JOB.json", job)
    binary = pin(BLENDER)
    need(binary["sha256"] == BLENDER_SHA, "Blender identity differs from 066")
    src = checked(job["asset"])
    script = HERE / "native_face_guides068.py"
    cmd = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "-t", "2",
           str(src), "--python-exit-code", "31", "--python", str(script), "--", str(path / "JOB.json")]
    t0 = perf_counter_ns()
    with TemporaryDirectory(dir=path, prefix="profile-") as profile:
        env = {k: v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_", "PYTHON"))}
        for name in ("APPDATA", "LOCALAPPDATA", "BLENDER_USER_RESOURCES", "TEMP", "TMP"):
            base = Path(profile) / name.lower()
            base.mkdir()
            env[name] = str(base)
        with (path / "BLENDER.log").open("xb") as trace:
            proc = subprocess.Popen(cmd, cwd=path, env=env, stdin=subprocess.DEVNULL, stdout=trace,
                                    stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            forced = False
            try:
                proc.wait(timeout=55)
            except subprocess.TimeoutExpired:
                forced = True
                proc.kill()
                proc.wait(timeout=8)
    proc_record = put(path / "PROCESS.json", {"pid": proc.pid, "closed": proc.poll() is not None,
        "returncode": proc.returncode, "forced": forced, "profile_removed": not Path(profile).exists(),
        "wall_ns": perf_counter_ns() - t0, "binary": binary, "script": pin(script),
        "job": saved, "argv": cmd, "log": pin(path / "BLENDER.log")})
    need(not forced and proc.returncode == 0, f"Face guide capture refused. {path}")
    result = read(path / "NATIVE.json")
    need(result["pid"] == proc.pid and result["asset"] == job["asset"] == pin(src), "Source or worker differs")
    return result, proc_record


def prepare(name):
    started = perf_counter_ns()
    folder = RAW / name
    folder.mkdir(parents=True, exist_ok=False)
    manifest = OLD / "fixtures/frozen_002/inputs/PUBLIC.json"
    all_lanes = read(manifest)["lanes"]
    lanes = {key: deepcopy(all_lanes[key]) for key in ("face_tight", "face_normal")}
    old_reg = {key: read(checked(lane["registration"])) for key,lane in lanes.items()}
    healthy = old_reg["face_normal"]
    tight = old_reg["face_tight"]
    comparable = ("object_name","source_triangle","source_vertices","source_corner_loops","frame",
                  "units_m","view_direction_outward","max_radius_m","transition_vertices","hard_regions")
    need(all(tight[key] == healthy[key] for key in comparable), "The two fixed ordinary registrations disagree")
    need(healthy["source_triangle"] == 14244 and healthy["view_direction_outward"] == [0., 0., 1.],
         "Unexpected native eye center or axis")
    center = healthy["point_world"][:2]
    need(center == tight["point_world"][:2], "Public camera-registered material points do not share an XY plane")
    marks = [{"role": label, "horizontal_from_public_center_mm": dp,
             "screen_plane_world_xy": [center[0] + dp/1000,center[1]]} for label,dp in SITES]
    design = {
        "contract": CONTRACT, "reference_role": "prior-approved healthy Face current-pose design example",
        "only_release": "one center, two inner levels, two shoulder levels on a single front-aligned native horizontal section",
        "slope_basis": "each inner and shoulder sample pair gives one reference secant across the outer join",
        "fixed_inputs": pin(manifest), "statuses": lanes, "anchor_triangle": healthy["source_triangle"],
        "edge_scope": {key: healthy[key] for key in ("units_m","view_direction_outward","max_radius_m")},
        "optics_check": {"outward": [0.,0.,1.],"verification_axis": [0.25881904510252074,0.,0.9659258262890683],
                         "ray_error_limit_mm": .002},
        "scoring_exclusion": "all faces incident on a vertex of a released guide triangle; also report variants of this domain under original permission without enlarging it",
        "hidden_truth": "private scorer only, unmeasured natural surfaces remain unknown",
        "sites": marks,
    }
    pre = put(folder / "FROZEN_DESIGN.json", design)
    runs = {}
    proc = {}
    for key in ("face_normal", "face_tight"):
        runs[key], proc[key] = run_backend(folder / key, {"asset": lanes[key]["asset"],
          "object_name": healthy["object_name"], "mark_design": pre, "sites": marks,
          "axis": design["optics_check"]["outward"], "oblique": design["optics_check"]["verification_axis"]})
    conform = []
    reference = []
    for label, current in zip(runs["face_normal"]["samples"], runs["face_tight"]["samples"], strict=True):
        need(label["role"]==current["role"] and label["verified"] and current["verified"],
             f"One public design sample lacks two-view native support: {label['role']}")
        need(label["triangle"] == current["triangle"] and label["corners"] == current["corners"]
             and label["loops"] == current["loops"] and label["native_slot"] == current["native_slot"] == "Material 01"
             and max(abs(a-b) for a,b in zip(label["barycentric"],current["barycentric"], strict=True)) < .00015,
             "Pair projects on different native material locations")
        actual = deepcopy(label)
        actual["tight_reference_check"] = {"triangle": current["triangle"], "phase": "measured", "closure_mm": current["closure_mm"]}
        conform.append(actual)
        reference.append({"triangle": label["triangle"], "barycentric": label["barycentric"],
                          "target_depth_mm": label["world"][2]*1000.})
    need(reference[0]["triangle"] == healthy["source_triangle"], "The public center moved off the scoped triangle")
    need(len(reference) == len(SITES), "Only the frozen sparse section can be released")
    # Only the guide packet, not any Blender normal-scoring file or damage mask, reaches the solver.
    wire = {"axis_direction": "outward", "material": "Material 01", "guide_points": reference,
            "center_index": 0, "match_total_mm": None, "fixed_vertices": []}
    public = put(folder / "GUIDE_SHARED.json", wire)
    receipt = put(folder / "PUBLIC_RECEIPT.json", {"status":"admitted", "guide": public, "layout": pre,
        "first_hit_checks": [pin(folder / key / "NATIVE.json") for key in runs],
        "isolated_backends": proc, "released_sites": conform, "allowed_two_current_inputs": lanes,
        "elapsed_ns": perf_counter_ns()-started})
    print(receipt, flush=True)


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    prepare(cli.parse_args().generation)
