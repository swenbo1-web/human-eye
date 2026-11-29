"""Trusted command adapter loaded by the owned ordinary Blender add-on."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from contour_blender import FrontView, analyze, apply_positions, source_arrays
from contour_optimized import native_rows_vectorized
from fixture_render import render_front


def save(path, value):
    with path.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(value, handle, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def inspect(scene, dg):
    items = []
    for obj in bpy.context.view_layer.objects:
        if obj.type != "MESH" or not obj.visible_get() or obj.hide_render:
            continue
        evaluated = obj.evaluated_get(dg)
        box = np.asarray(evaluated.bound_box)
        world = np.asarray(evaluated.matrix_world)
        box = box @ world[:3, :3].T + world[:3, 3]
        items.append({"name": obj.name, "type": obj.type, "vertices": len(evaluated.data.vertices),
                      "bounds_world": [box.min(axis=0).tolist(), box.max(axis=0).tolist()]})
    return items


def main(request_path):
    path = Path(request_path).resolve(strict=True)
    req = json.loads(path.read_bytes())
    work = path.parent
    if Path(bpy.data.filepath).resolve() != Path(req["blender_input"]).resolve():
        raise ValueError("owned_current_file_mismatch")
    scene = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    action = req["action"]
    start = perf_counter_ns()
    if action == "inventory":
        view = FrontView(scene, dg)
        items = inspect(scene, dg)
        value = {"camera": view.describe(), "current_meshes": items,
                 "scene_objects": len(scene.objects), "expanded_vertices": 8 * len(items), "expanded_triangles": 0}
    elif action == "render":
        render_front(work / "CURRENT.png")
        value = {"render_invoked": True}
    elif action == "capture":
        obj = scene.objects.get(req["mesh"])
        if obj is None or not obj.visible_get() or obj.hide_render:
            raise ValueError("select_a_current_visible_mesh")
        local, world, faces, polygons, matrix, digest = source_arrays(obj, dg)
        ids = np.arange(len(world), dtype=np.int32)
        with (work / "MESH.npz").open("xb") as stream:
            np.savez(stream, vertices=world, initial_vertices=world, faces=faces,
                     source_ids=ids, I_ids=ids, F_ids=ids, protected_ids=ids[:0],
                     positions_local=local, matrix=matrix, native_polygon_ids=polygons)
        value = {"mesh": obj.name, "source_sha256": digest, "source_uid": str(obj.session_uid),
                 "expanded_vertices": len(world), "expanded_triangles": len(faces), "expanded_objects": 1}
    elif action == "contour":
        value, proposal = analyze(req["reference"], native_rows_vectorized)
        if proposal:
            save(work / "PROPOSAL.json", proposal)
    elif action == "edit":
        payload = json.loads(Path(req["proposal"]).read_bytes())
        value = apply_positions(payload, work / "result.blend")
    elif action == "preserve":
        mesh = max(inspect(scene, dg), key=lambda row: row["vertices"])["name"]
        start_write = perf_counter_ns()
        bpy.ops.wm.save_as_mainfile(filepath=str(work / "result.blend"), copy=True)
        value = {"mesh": mesh, "saved_copy": True, "native_vertices_changed": 0,
                 "save_ns": perf_counter_ns() - start_write}
    else:
        raise ValueError("unknown_trusted_native_operation")
    value["owned_blender_pid"] = os.getpid()
    value["native_command_ns"] = perf_counter_ns() - start
    save(work / "BLENDER_RESULT.json", value)
    print("m6-011 native command complete")


if "REQUEST" in globals():
    main(REQUEST)
