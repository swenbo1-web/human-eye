"""Run the 012 candidate inside the owned Blender, retaining 011 common jobs."""
from __future__ import annotations

import json
import os
from pathlib import Path
import runpy
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
OLD_BACKEND = HERE.parent / "m6_plugin_reference_contour_011/native_backend.py"


def run(request):
    path = Path(request).resolve(strict=True)
    payload = json.loads(path.read_bytes())
    if payload["action"] != "contour":
        runpy.run_path(str(OLD_BACKEND), init_globals={"REQUEST": str(path)})
        return

    import bpy

    if Path(bpy.data.filepath).resolve() != Path(payload["blender_input"]).resolve():
        raise ValueError("owned_current_file_mismatch")
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    from edge_candidate import analyze

    began = perf_counter_ns()
    result, proposal = analyze(payload["reference"], path.parent)
    if proposal is not None:
        save(path.parent / "PROPOSAL.json", proposal)
    result.update(owned_blender_pid=os.getpid(), native_command_ns=perf_counter_ns() - began)
    save(path.parent / "BLENDER_RESULT.json", result)
    print("m6-012 native reference contour read finished")


def save(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


if "REQUEST" in globals():
    run(REQUEST)
