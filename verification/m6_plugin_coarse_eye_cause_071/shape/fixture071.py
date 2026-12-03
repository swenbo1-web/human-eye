"""Create and separately reopen the private Face holdout for 071."""

from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_surface_reconstruction_066"))
from fixture066 import BLENDER, BLENDER_SHA, need, pin, put, read

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape")
SOURCE = ROOT.parent.parent / "M6-PLUGIN-EYE-CAUSE-018/fixtures/face"
NEUTRAL = SOURCE / "public_002/t8e17b04f25ca/current.blend"
REFERENCE = ROOT.parent.parent / "M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision/rasters/near_001/s03/RENDER.json"
SOURCE_SHA = "a301d80919911365f85a7784bd1282f22af091af7ac253457e9c7ecdd5f9968a"


def worker(folder, source, mode, **fields):
    folder.mkdir(parents=True, exist_ok=False)
    source, binary = pin(source), pin(BLENDER)
    need(binary["sha256"] == BLENDER_SHA, "Unexpected Blender binary")
    job = folder / "JOB.json"
    put(job, {"source": source, "mode": mode, **fields})
    argv = [binary["path"], "-b", "--factory-startup", "--disable-autoexec", "-t", "2", source["path"],
            "--python-exit-code", "31", "--python", str(HERE / "native071.py"), "--", str(job)]
    start = perf_counter_ns()
    with TemporaryDirectory(dir=folder, prefix="owned-") as profile:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("BLENDER_", "PYTHON"))}
        for name in ("APPDATA", "LOCALAPPDATA", "BLENDER_USER_RESOURCES", "TMP", "TEMP"):
            location = Path(profile) / name.lower()
            location.mkdir()
            env[name] = str(location)
        with (folder / "BLENDER.log").open("xb") as log:
            process = subprocess.Popen(argv, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
            forced = False
            try:
                process.wait(timeout=90)
            except subprocess.TimeoutExpired:
                forced = True
                process.kill()
                process.wait(timeout=8)
    lifecycle = put(folder / "PROCESS.json", {"pid": process.pid, "exit_code": process.returncode,
                    "forced": forced, "profile_removed": not Path(profile).exists(),
                    "wall_ns": perf_counter_ns() - start, "argv": argv, "binary": binary})
    need(not forced and process.returncode == 0, f"Factory Blender failed in {folder}")
    result = read(folder / "NATIVE.json")
    need(result["pid"] == process.pid and result["source"] == source == pin(source["path"]),
         "Source or process binding changed")
    return result, lifecycle


def build(folder):
    folder.mkdir(parents=True, exist_ok=False)
    source, frame = pin(NEUTRAL), read(REFERENCE)
    need(source["sha256"] == SOURCE_SHA == frame["input"]["sha256"], "Original provenance differs")
    roles = ("front", "oblique_a", "oblique_b")
    public = put(folder / "COARSE_FRAME.json", {"object": "Subject", "width": 1440, "height": 1440,
                 "frame": 1, "units_m": 1.0, "camera_source": pin(REFERENCE),
                 "screen_left_outer_inner_px": [[130, 578], [520, 583]],
                 "screen_right_inner_outer_px": [[933, 590], [1325, 570]],
                 "under_corner_line_mm": [0.0, 21.0],
                 "views": {role: frame["views"][role] for role in roles}})
    sealed = folder / "private_score"
    sealed.mkdir()
    design = put(sealed / "FROZEN_DESIGN.json", {"neutral_source": source, "provenance": pin(SOURCE / "SOURCE.json"),
                 "view_configuration": public, "center_px": [322.5, 782.5], "radius_mm": [4.45, 3.55],
                 "angle_deg": -22.0, "peak_mm": 1.2, "profile": "(1-r_squared)^3, with zero outside r<=1",
                 "placement": "Screen-left infraorbital skin below the visible lower lid. Manually chosen in an unmarked neutral near view before building or ranking. Different side, centre and profile from legacy 022/066 Face fixtures.",
                 "scope": "Single source mesh, front-facing native seed material and ray-verified front plus one oblique; no production or edit consent inferred."})
    ordinary = folder / "ordinary_input"
    ordinary.mkdir()
    asset = ordinary / "scene.blend"
    built, assembly = worker(sealed / "build", NEUTRAL, "build", freeze=design, output=str(asset))
    reopened, fresh = worker(sealed / "reopen_current", asset, "snapshot")
    need(built["native"] == reopened["native"] and built["pid"] != reopened["pid"],
         "Held fixture did not survive independent disk reopen")
    registry = put(folder / "SOURCE_AND_FRAME.json", {"fixture": pin(asset), "imaging": public,
                   "native_reopen_matches": True, "new_site_in_independent_face_family": True,
                   "note": "Neutral mesh and keeper provenance are separated from the ordinary candidate."})
    put(sealed / "PROVENANCE.json", {"public": registry, "private_design": design,
        "build": assembly, "readback": fresh, "alone": built, "independent": reopened})


if __name__ == "__main__":
    build(ROOT / sys.argv[1])
