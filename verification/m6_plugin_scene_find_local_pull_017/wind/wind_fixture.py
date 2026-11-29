"""Prepare independent v21 copies and a common, neutrally labelled location guide."""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind")
FIXTURE = ROOT / "fixture"
ORIGINAL = Path("D:/codex data/2026-09-22/fps-blender-models/outputs/character_orbit_seam_v21.blend1")
EXACT = "7a2fd095bd746be978e8265841090a0f3c107023e8f1b03b1fcccf14d5f1f1fb"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
PROMPT = ("请把定位图中橙框标出的风持右眼下方看起来退进去的一片表面适度提起来，让下眼睑到面颊的过渡更自然。"
          "蓝框是同一角色的参考眼。请保持眼睑开口、对侧和周围脸形，保留修前、修后同视角证据，"
          "并在当前副本同目录另存可继续编辑的 result.blend。")


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, doc):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(doc, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    return pin(path)


def native_job(output, source, action, *, views=False, executable=BLENDER):
    output.mkdir(parents=True, exist_ok=False)
    profile = output / "profile"
    profile.mkdir()
    scope = str(profile.resolve())
    environment = {k: v for k, v in os.environ.items()
                   if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    environment.update(BLENDER_USER_CONFIG=scope, BLENDER_USER_SCRIPTS=scope, BLENDER_USER_DATAFILES=scope,
                       TEMP=scope, TMP=scope)
    selected = pin(source)
    job = output / "REQUEST.json"
    job_pin = save(job, {"input": selected, "action": action, "views": views,
                         "destination": str(output / "current.blend")})
    command = [str(executable), "--background", "--factory-startup", "--disable-autoexec", selected["path"],
               "--python-exit-code", "1", "--python", str(HERE / "prepare_wind.py"), "--", str(job)]
    support = {"runner": pin(HERE / "prepare_wind.py"), "blender": pin(executable), "argv": command, "job": job_pin}
    started = perf_counter_ns()
    with (output / "BLENDER.log").open("xb") as log:
        child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=environment,
                                 cwd=output, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            status = child.wait(timeout=120)
        except subprocess.TimeoutExpired:
            child.kill()
            status = child.wait(timeout=10)
    process = save(output / "PROCESS.json", {**support, "pid": child.pid, "returncode": status,
                 "wall_ns": perf_counter_ns()-started, "log": pin(output / "BLENDER.log")})
    if status or not (output / "RESULT.json").is_file():
        raise ValueError(f"Blender job failed; see {process['path']}")
    result = read(output / "RESULT.json")
    if result["pid"] != child.pid or result["input"] != selected or pin(source) != selected:
        raise ValueError("Child loaded an unexpected native source or original bytes changed")
    return result, process


def prove(original, prepared):
    a, b = (row["survey"] for row in (original, prepared))
    with np.load(a["native"]["path"], allow_pickle=False) as left, np.load(b["native"]["path"], allow_pickle=False) as right:
        equal = {k: key_equal for k in left.files for key_equal in [k in right.files and np.array_equal(left[k], right[k])]}
        if left.files != right.files or not all(equal.values()):
            raise ValueError("Actual reopened Blender arrays differ")
    frames = {}
    for role in original["frames"]:
        before, after = (row["frames"][role] for row in (original, prepared))
        with Image.open(before["image"]["path"]) as a, Image.open(after["image"]["path"]) as b:
            pixels_match = np.array_equal(np.asarray(a.convert("RGB")), np.asarray(b.convert("RGB")))
        if not pixels_match or {k: v for k, v in before.items() if k not in ("image", "render_ns")} != {
                k: v for k, v in after.items() if k not in ("image", "render_ns")}:
            raise ValueError(f"Actual reopened registered material view changed: {role}")
        frames[role] = True
    return equal, frames


def retained_job(output):
    process = read(output / "PROCESS.json")
    receipt = read(output / "RESULT.json")
    if process["returncode"] != 0 or process["pid"] != receipt["pid"] or pin(receipt["input"]["path"]) != receipt["input"]:
        raise ValueError("Retained native run or bound source changed")
    return receipt, pin(output / "PROCESS.json")


def publish(generation, reread):
    if pin(ORIGINAL)["sha256"] != EXACT:
        raise ValueError("Original archive bytes changed")
    acquired = FIXTURE / "acquisition_001/input.blend"
    if pin(acquired)["sha256"] != EXACT:
        raise ValueError("Exact archived bytes were not acquired")
    base = FIXTURE / generation
    if reread:
        prepared, prep_process = retained_job(base / "working")
        original, source_process = retained_job(base / "audit_source")
        independent, independent_process = retained_job(base / "audit_reopened")
        if original["input"] != prepared["input"] or original["input"] != pin(acquired) or independent["input"] != prepared["saved"]:
            raise ValueError("Retained native qualification did not use the exact original and neutral copy")
    else:
        base.mkdir(exist_ok=False)
        prepared, prep_process = native_job(base / "working", acquired, "neutralize")
        original, source_process = native_job(base / "audit_source", acquired, "inspect", views=True)
        independent, independent_process = native_job(base / "audit_reopened", Path(prepared["saved"]["path"]), "inspect", views=True)
    if len({prepared["pid"], original["pid"], independent["pid"]}) != 3:
        raise ValueError("Independent reopen expected")
    same_arrays, same_images = prove(original, independent)
    expected = independent["survey"]
    library_paths = [Path(value).resolve(strict=True) for value in expected["libraries"]]
    library_is_builtin_brushes = all(path.is_relative_to(BLENDER.parent) and
                                    path.name == "essentials_brushes-mesh_sculpt.blend" for path in library_paths)
    if not library_is_builtin_brushes or expected["texts"] or any(x["properties"] for x in expected["scene_objects"]):
        raise ValueError("Old project references remain in the prepared copy")
    for image in expected["images"]:
        if image["source"] != "FILE":
            continue
        hints = [image["file"], *image["packed_file_hints"]]
        if not image["packed"] or not all(str(x).replace("\\", "/").startswith("//textures/") for x in hints):
            raise ValueError("The prepared image is not packed and local")
    portrait = independent["frames"]["portrait"]
    guide = base / "guide.png"
    with Image.open(portrait["image"]["path"]) as image:
        rendered = image.convert("RGB")
    marker = ImageDraw.Draw(rendered)
    for role, color in (("target", (248, 160, 53)), ("reference", (48, 168, 247))):
        x, y = portrait["eyes"][role]
        marker.rectangle((round(x)-26, round(y)-20, round(x)+26, round(y)+24), outline=color, width=3)
    rendered.save(guide)
    view = save(base / "VIEW_CONFIG.json", {role: {k: v for k, v in frame.items() if k not in ("image", "render_ns", "file")}
                                           for role, frame in independent["frames"].items()})
    material = {"status": "pass", "original": pin(ORIGINAL), "exact_acquisition": pin(acquired),
                "candidate": prepared["saved"], "same_base_topology_positions_normals_and_uv_arrays": same_arrays,
                "same_independent_render_pixels": same_images, "model_submissions": 0,
                "bundled_default_brush_library_after_independent_reopen": [str(x) for x in library_paths],
                "qualification_reused_existing_processes": reread,
                "inspect_receipts": [pin(base / leaf / "RESULT.json") for leaf in ("working", "audit_source", "audit_reopened")],
                "native_processes": [prep_process, source_process, independent_process]}
    proof = save(base / "QUALIFICATION.json", material)
    manifest = {"status": "ready", "cycle": "M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017",
                "current_blend": prepared["saved"], "guide": pin(guide), "view_config": view,
                "prompt": {"text": PROMPT, "sha256": sha256(PROMPT.encode("utf8")).hexdigest()},
                "requested_model": "gpt-5.6-sol", "effort": "medium", "owned_delivery_relative": "result.blend"}
    result = save(FIXTURE / "PUBLIC.json", manifest)
    print(result, proof, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--generation", required=True)
    cli.add_argument("--reread", action="store_true")
    args = cli.parse_args()
    publish(args.generation, args.reread)
