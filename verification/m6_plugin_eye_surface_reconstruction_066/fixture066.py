"""Freeze common edit scope and launch independent Blender processes for 066."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from hashlib import file_digest


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066")
PAST = ROOT.with_name("M6-PLUGIN-DENT-REPAIR-022")
BASE = ROOT.with_name("M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
CONTRACT = "5ea84e0806dcc7e0f722cc553b0bb25148428752:docs/M6_PLUGIN_EYE_SURFACE_RECONSTRUCTION_066_TASK.md"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
BLENDER_SHA = "284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb"


def need(value, message):
    if not value:
        raise ValueError(message)


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        sha = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": sha, "bytes": path.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def put(path, body):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(body, stream, allow_nan=False, ensure_ascii=False, indent=2)
        stream.write("\n")
    return pin(path)


def worker(folder, source, action, **fields):
    """Open the exact pinned file in a factory process and verify terminal ownership."""
    source = pin(source)
    binary = pin(BLENDER)
    need(binary["sha256"] == BLENDER_SHA, "Unexpected Blender binary")
    folder.mkdir(parents=True, exist_ok=False)
    job = folder / "JOB.json"
    put(job, {"source": source, "action": action, **fields})
    cmd = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "-t", "2", source["path"],
           "--python-exit-code", "31", "--python", str(HERE / "native066.py"), "--", str(job)]
    started = perf_counter_ns()
    with TemporaryDirectory(dir=folder, prefix="blender-owned-") as profile:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("BLENDER_", "PYTHON"))}
        for name in ("APPDATA", "LOCALAPPDATA", "BLENDER_USER_RESOURCES", "TMP", "TEMP"):
            base = Path(profile) / name.lower()
            base.mkdir()
            env[name] = str(base)
        with (folder / "BLENDER.log").open("xb") as log:
            proc = subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                    stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            forced = False
            try:
                proc.wait(timeout=170)
            except subprocess.TimeoutExpired:
                forced = True
                proc.kill()
                proc.wait(timeout=8)
    proc_record = put(folder / "PROCESS.json", {"child_pid": proc.pid, "exit_code": proc.returncode,
                      "forced": forced, "profile_removed": not Path(profile).exists(),
                      "wall_ns": perf_counter_ns() - started, "argv": cmd, "binary": binary})
    need(not forced and proc.returncode == 0, f"Independent Blender failed. {folder}")
    output = read(folder / "NATIVE.json")
    need(output["pid"] == proc.pid and output["source"] == source == pin(source["path"]),
         "Independent original bytes or process identity changed")
    return output, proc_record


def visual_config(path, registration, case):
    view = deepcopy(read(path))
    ratio = 1440 / view["size"]
    view["size"] = 1440
    for role in ("front", "target_angle"):
        pose = view["views"][role]
        rect = [round(v * ratio) for v in pose["crop"]]
        if role == "target_angle":
            left = max(0, min(1440 - 896, (rect[0] + rect[2] - 896) // 2))
            top = max(0, min(1440 - 784, (rect[1] + rect[3] - 784) // 2))
            rect = [left, top, left + 896, top + 784]
        pose["crop"] = rect
    marker = {k: registration[v] for k, v in (("triangle", "source_triangle"), ("polygon", "source_polygon"),
              ("vertices", "source_vertices"), ("corner_loops", "source_corner_loops"), ("barycentric", "barycentric"))}
    view["closeup"] = {"center_triangle": registration["source_triangle"], "target": registration["point_world"],
                       "scale": .022 if case == "wind" else .028, "markers": [marker],
                       "outward": registration["view_direction_outward"]}
    return view


def freeze(generation):
    directory = ROOT / "fixtures" / generation
    directory.mkdir(parents=True, exist_ok=False)
    face = PAST / "fixture_face"
    healthy = face / "normal/input.blend"
    old_face_reg = face / "normal/REGISTRATION.json"
    face_marks = read(face / "MARKS.json")
    study_slots = read(ROOT.with_name("M6-PLUGIN-EYE-CAUSE-018") / "fixtures/face/public_002/PUBLIC.json")["slots"]
    course = next(row["camera"] for row in study_slots if row["id"] == "t8e17b04f25ca")
    official_052 = BASE / "ordinary/candidate_001/delivery/lift-bounded-visibility-052.blend"
    authorization = put(directory / "FROZEN_DESIGN.json", {
        "contract": CONTRACT, "normal_compared_separately": True,
        "wind_scope": "Operator starts from the known-public under-eye, registered native face and existing consented aperture.",
        "face_scope": "Operator starts from the same public 018/022 marked under-eye and unchanged protection.",
        "tight_fixture_designed_before_candidate": {"profile": "wendland_c2_axial", "radius_mm": 3.25, "center_mm": .65,
            "purpose": "Contained damage with unchanged support beyond its radius."},
        "wide_fixture": "Existing authored 022 controlled depression, known from independent previous archive to include part of the fitting support. No withheld healthy geometry in fitting.",
        "optional_existing_repair_only_for_presentation_and_independent_measurement": pin(official_052),
        "engine_room": "Approach and fixture families kept separate from the four blind model slots.",
        "same_edit_budget": "Single moderate draft, per control point and absolute summed area dose, original tool guards for both target solvers.",
        "score": {"tolerance_mm": .15, "resolution_mm": .003, "projected_cutoff": .001,
                  "geometry": "All actual changed triangles and their same-radius scored skin. Area integral at a fixed barycentric quadrature, point extrema, real seam and outer guard.",
                  "wind": "No trusted health answer. Report original-to-effect, nose and bilateral sensitivity separately. Preserve accepted 052."}})
    built, proc = worker(directory / "tight_private_builder", healthy, "build_tight",
                         object_name="Subject", registration=read(old_face_reg), camera=course, mark=face_marks,
                         radius_mm=3.25, peak_mm=.65)
    pub = directory / "inputs"
    pub.mkdir()
    new_reg = put(pub / "TIGHT_REGISTRATION.json", built["registration"])
    lanes = {
        "wind": {"asset": pin(PAST / "fixture_wind/before.blend"),
                 "registration": pin(PAST / "fixture_wind/REGISTRATION.json"),
                 "base_visual": PAST / "fixture_wind/VISUAL.json"},
        "face_wide": {"asset": pin(face / "damaged/input.blend"),
                      "registration": pin(face / "damaged/REGISTRATION.json"), "base_visual": face / "VISUAL.json"},
        "face_tight": {"asset": built["output"], "registration": new_reg, "base_visual": face / "VISUAL.json"},
        "face_normal": {"asset": pin(healthy), "registration": pin(old_face_reg), "base_visual": face / "VISUAL.json"},
    }
    for name, lane in lanes.items():
        reg = read(Path(lane["registration"]["path"]))
        view = lane.pop("base_visual")
        lane["visual"] = put(pub / f"{name.upper()}_OPTICS.json", visual_config(view, reg, name))
        lane["visual_base"] = pin(view)
        lane["strength"] = "moderate"
    result = put(pub / "PUBLIC.json", {"frozen": authorization, "tight_builder_process": proc, "lanes": lanes})
    print(result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    options = cli.parse_args()
    freeze(options.generation)
