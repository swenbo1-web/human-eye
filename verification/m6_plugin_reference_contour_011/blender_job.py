"""Execute one native capture/edit/readback in an owned Blender process."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from contour_blender import analyze, apply_positions
from fixture_render import configure_front, render_front
from fixture_native import capture_native


def identity(path):
    file = Path(path).resolve(strict=True)
    raw = file.read_bytes()
    return {"path": str(file), "bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def save(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def scene_readback(mesh_name, work):
    base = work / "NATIVE"
    value = capture_native(base, mesh_name)
    return {"geometry": identity(base.with_suffix(".npz")), "source_metadata": identity(base.with_suffix(".json")),
            "camera": value["camera"], "scene_name": value["scene"]}


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    config = json.loads(Path(args[0]).read_bytes())
    work = Path(args[0]).resolve().parent
    original = identity(bpy.data.filepath)
    if original["sha256"] != config["current_sha256"]:
        raise ValueError("actual_Blender_input_does_not_match_registered_capture")
    receipt = {"action": config["action"], "input": original, "blender": bpy.app.version_string,
               "background": bpy.app.background, "stage_ns": {}}
    if config["action"] == "analyze":
        if "registration_preflight" in config:
            configure_front(bpy.context.scene, config["registration_preflight"])
        reference = identity(config["reference"])
        if reference["sha256"] != config["reference_sha256"]:
            raise ValueError("registered_reference_bytes_changed")
        opened = perf_counter_ns()
        method = None
        if config["method"] == "vectorized":
            from contour_optimized import native_rows_vectorized
            method = native_rows_vectorized
        value, edit = analyze(reference["path"], method) if method else analyze(reference["path"])
        receipt["stage_ns"]["candidate_ns"] = perf_counter_ns() - opened
        save(work / "ANALYSIS.json", value)
        receipt.update(status=value["status"], reason=value["reason"], analysis=identity(work / "ANALYSIS.json"),
                       reference=reference, edit=None)
        if config.get("save_model") and value["status"] in ("no_change", "local_deviation"):
            dest = work / "result.blend"
            if edit is not None:
                save(work / "PROPOSAL.json", edit)
                receipt["proposal"] = identity(work / "PROPOSAL.json")
                receipt["edit"] = apply_positions(edit, dest)
            else:
                began = perf_counter_ns()
                bpy.ops.wm.save_as_mainfile(filepath=str(dest), copy=True)
                receipt["edit"] = {"written": True, "native_vertices_changed": 0, "save_ns": perf_counter_ns() - began}
            receipt["saved"] = identity(dest)
    elif config["action"] == "reopen":
        opened = perf_counter_ns()
        receipt.update(scene_readback(config["mesh"], work))
        receipt["stage_ns"]["geometry_readback_ns"] = perf_counter_ns() - opened
        opened = perf_counter_ns()
        front = work / "FRONT.png"
        render_front(front)
        receipt["stage_ns"]["actual_render_ns"] = perf_counter_ns() - opened
        receipt["front"] = identity(front)
        receipt["status"] = "independently_reopened"
    else:
        raise ValueError("unknown_owned_Blender_job")
    if identity(original["path"]) != original:
        raise RuntimeError("original_job_input_bytes_changed")
    save(work / "NATIVE_RESULT.json", receipt)


if __name__ == "__main__":
    main()
