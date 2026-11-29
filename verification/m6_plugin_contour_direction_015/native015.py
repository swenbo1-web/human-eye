"""Run the 014 local observation on the same read-only source in both arms."""
from __future__ import annotations

import json
import os
from pathlib import Path
import runpy
import sys
from time import perf_counter_ns
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
RECHECK = HERE.parent / "m6_plugin_local_recheck_014"
sys.path[:0] = [str(HERE), str(RECHECK)]

import bpy
from native014 import PRIOR, normal_trace, same_file, save, scene_stamp
from direction import comparison


def contour(path):
    import edge_candidate

    original = edge_candidate.deviations
    original_witnesses = edge_candidate.triangle_witnesses
    capture, native_witnesses = [], []

    def observe(reference_edges, current_edges, box):
        ranked, residual = original(reference_edges, current_edges, box)
        capture.append((ranked, reference_edges, current_edges))
        return ranked, residual

    def witness(*args):
        rows = original_witnesses(*args)
        native_witnesses.append(rows)
        return rows

    # Retain the arrays used by the original operation before its scope ends.
    with patch.object(edge_candidate, "deviations", observe), patch.object(
            edge_candidate, "triangle_witnesses", witness):
        normal_trace(path)
    body = json.loads((path.parent / "BLENDER_RESULT.json").read_bytes())
    focus = body.get("focus")
    observed_recess = body["reason"] == "single_front_view_does_not_support_recess_reconstruction"
    if not focus and not observed_recess:
        return
    started = perf_counter_ns()
    (ranked, reference_edges, current_edges), = capture
    if not focus:
        # The unmodified geometry stage already accepted these front-view
        # witnesses but declined to reconstruct depth from the recess.
        rows, = native_witnesses
        region = ranked[0]
        focus = {"side": ("image_left", "image_right")[region["edge"]], "window": region["window"],
                 "witnesses": rows}
    measured = comparison(ranked[0], focus, reference_edges, current_edges)
    save(path.parent / "DIRECTION.json", {"measurement": measured, "prepare_ns": perf_counter_ns() - started,
        "verified_outer_edge": focus, "extra_scene_reads": 0, "extra_geometry_expansions": 0, "extra_renders": 0})


def main(path):
    path = Path(path).resolve(strict=True)
    req = json.loads(path.read_bytes())
    scoped = json.loads((path.parents[3] / "NATIVE_SCOPE.json").read_bytes())
    if (scoped["mode"] != "read_only" or not same_file(bpy.data.filepath, scoped["input_blend"])
            or Path(bpy.data.filepath).resolve() != Path(req["blender_input"]).resolve()
            or bpy.context.preferences.filepaths.use_auto_save_temporary_files):
        raise ValueError("unproven_owned_read_only_scene")
    action = req["action"]
    if action not in {"inventory", "render", "capture", "contour", "local_state", "local_render"}:
        raise PermissionError("read_only_native_blend_write_denied")
    started = perf_counter_ns()
    if action == "local_state":
        save(path.parent / "BLENDER_RESULT.json", {"status": "observed", "stamp": scene_stamp(),
             "owned_blender_pid": os.getpid(), "native_command_ns": perf_counter_ns() - started})
        return
    if action == "local_render":
        from fixture_render import render_front

        prior_stamp = scene_stamp()
        render_front(path.parent / "CURRENT.png")
        if prior_stamp != scene_stamp():
            raise ValueError("live_scene_changed_while_rendering_local_before_image")
        save(path.parent / "LOCAL_STATE.json", prior_stamp)
        save(path.parent / "BLENDER_RESULT.json", {"render_invoked": True, "owned_blender_pid": os.getpid(),
             "native_command_ns": perf_counter_ns() - started})
        return
    if action == "contour":
        scene_stamp()
        contour(path)
    else:
        if action == "render":
            scene_stamp()
        runpy.run_path(str(PRIOR / "broker_native.py"), init_globals={"REQUEST": str(path)})
    if action in {"contour", "render"}:
        save(path.parent / "LOCAL_STATE.json", scene_stamp())


if "REQUEST" in globals():
    main(REQUEST)
