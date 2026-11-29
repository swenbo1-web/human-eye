"""Owned native capture for the same local evidence before and after an edit."""
from __future__ import annotations

import json
import os
from pathlib import Path
import runpy
import sys
from time import perf_counter_ns
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_contour_evidence_013"
EDGE = HERE.parent / "m6_plugin_contour_edge_012"
BASE = HERE.parent / "m6_plugin_reference_contour_011"
sys.path[:0] = [str(p) for p in (HERE, PRIOR, EDGE, BASE) if str(p) not in sys.path]

import bpy
import numpy as np
from broker_native import same_file, save
from contour_blender import FrontView, real_visibility, source_arrays, triangle_witnesses
from contour_optimized import native_rows_vectorized
from fixture_native import camera_facts
from recheck import SIDES

WATCH = "human_eye_014_local_scene_revision"


def scene_stamp():
    """Track the private live scene and dependency changes between the owned requests."""
    state = bpy.app.driver_namespace.get(WATCH)
    if state is None:
        from uuid import uuid4

        state = dict(epoch=uuid4().hex, revision=0)
        watched = {"Mesh", "Camera", "Collection", "Material", "Image", "World", "Light", "Armature"}

        def changed(_scene, depsgraph):
            for update in depsgraph.updates:
                typ = update.id.bl_rna.identifier
                if (typ in watched or (typ == "Object" and
                        (update.is_updated_geometry or update.is_updated_transform))):
                    state["revision"] += 1
                    break

        bpy.app.handlers.depsgraph_update_post.append(changed)
        bpy.app.driver_namespace[WATCH] = state
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    return {**state, "scene": scene.name, "view_layer": bpy.context.view_layer.name,
            "camera": camera_facts(scene), "objects": [
                [obj.name, str(obj.session_uid), obj.visible_get(), obj.hide_render, obj.hide_viewport]
                for obj in sorted(bpy.context.view_layer.objects, key=lambda item: item.name)
            ]}


def normal_trace(path):
    """Keep the rows and arrays the unmodified contour decision just used."""
    import edge_candidate

    captures, sides = [], {}

    def take_source(obj, dg):
        arrays = source_arrays(obj, dg)
        captures.append(arrays)
        return arrays

    def take_visibility(scene, dg, obj, view, edges, indexes, edge):
        hits, calls = real_visibility(scene, dg, obj, view, edges, indexes, edge)
        sides[edge] = (view, edges, indexes, hits)
        return hits, calls

    with patch.object(edge_candidate, "source_arrays", take_source), patch.object(
            edge_candidate, "real_visibility", take_visibility):
        runpy.run_path(str(PRIOR / "broker_native.py"), init_globals={"REQUEST": str(path)})
    result = json.loads((path.parent / "BLENDER_RESULT.json").read_bytes())
    if result["status"] != "no_change":
        return
    started = perf_counter_ns()
    (_, world, faces, polys, _, _), = captures
    all_hits = [hit for _, _, _, hits in sides.values() for hit in hits]
    witnesses = triangle_witnesses(sides[0][0], all_hits, world, faces, polys)
    by_pixel = {tuple(w["pixel"]): w for w in witnesses}
    rows = {}
    for edge, (_, outline, indexes, hits) in sides.items():
        verified = []
        for row, col, _, _ in hits:
            if witness := by_pixel.get((col, row + .5)):
                verified.append({"row": int(row), "outline_x": float(outline[row, edge]),
                                 "witness": witness})
        rows[SIDES[edge]] = {"requested_rows": indexes.tolist(), "rows": verified}
    save(path.parent / "LOCAL_NORMAL.json", {"sides": rows, "source_sha256": result["source_sha256"],
        "extra_witness_bvh_builds": 1, "extra_scene_rays": 0,
        "extra_source_expansions": 0, "elapsed_ns": perf_counter_ns() - started})


def recheck_live(req, stamp):
    """Compare the current host to the independently verified saved source and camera."""
    scene = bpy.context.scene
    if stamp["camera"] != req["saved_camera"] or stamp["scene"] != req["saved_scene"]:
        return {"status": "unknown", "reason": "saved_and_live_camera_or_scene_differ"}
    dg = bpy.context.evaluated_depsgraph_get()
    obj = bpy.context.view_layer.objects.get(req["mesh"])
    if (obj is None or str(obj.session_uid) != req["source_uid"] or
            not obj.visible_get() or obj.hide_render):
        return {"status": "unknown", "reason": "current_visible_source_identity_changed"}
    _, world, faces, polygons, _, digest = source_arrays(obj, dg)
    if digest != req["saved_source_sha256"]:
        return {"status": "unknown", "reason": "saved_and_live_source_geometry_differ",
                "source_expansions": 1, "expanded_vertices": len(world), "expanded_triangles": len(faces)}
    view = FrontView(scene, dg)
    edge = SIDES.index(req["side"])
    x0, y0, x1, y1 = req["window"]
    indexes = np.arange(y0, y1)
    world_pixels = view.project(world)
    if (not np.isfinite(world_pixels).all()
            or world_pixels[:, 2].min() * view.units_x < view.camera.data.clip_start):
        return {"status": "unknown", "reason": "current_mesh_crosses_camera_near_plane",
                "source_expansions": 1, "expanded_vertices": len(world), "expanded_triangles": len(faces)}
    world_pixels[:, 1] -= y0
    local = native_rows_vectorized(world_pixels, faces, y1 - y0)
    outline = np.full((view.height, 2), np.nan)
    outline[y0:y1] = local
    valid = [row for row in indexes if x0 + 1 < outline[row, edge] < x1 - 1]
    hits, calls = real_visibility(scene, dg, obj, view, outline, valid, edge)
    hits = [hit for hit in hits if x0 < hit[1] < x1]
    rows = triangle_witnesses(view, hits, world, faces, polygons)
    return {"status": "observed", "source_sha256": digest, "view": view.describe(),
            "projected_rows": len(valid), "scene_rays": calls, "source_expansions": 1,
            "expanded_vertices": len(world), "expanded_triangles": len(faces),
            "witness_bvh_builds": 1, "rows": [
                {"row": int(w["pixel"][1]), "outline_x": float(outline[int(w["pixel"][1]), edge]),
                 "witness": w} for w in rows]}


def main(path):
    path = Path(path).resolve(strict=True)
    req = json.loads(path.read_bytes())
    mode = json.loads((path.parents[3] / "NATIVE_SCOPE.json").read_bytes())
    if (mode["mode"] != "edit" or not same_file(bpy.data.filepath, mode["input_blend"])
            or Path(bpy.data.filepath).resolve() != Path(req["blender_input"]).resolve()
            or bpy.context.preferences.filepaths.use_auto_save_temporary_files):
        raise ValueError("unproven_owned_scene_or_source")
    started = perf_counter_ns()
    action = req["action"]
    if action in ("local_state", "local_recheck"):
        stamp = scene_stamp()
        if action == "local_state":
            data = {"status": "observed"}
        elif stamp != req["commit_stamp"]:
            data = {"status": "unknown", "reason": "live_scene_has_changed_since_independent_save"}
        else:
            data = recheck_live(req, stamp)
        save(path.parent / "BLENDER_RESULT.json", {**data, "stamp": stamp,
             "owned_blender_pid": os.getpid(), "native_command_ns": perf_counter_ns() - started})
        return
    if action == "local_render":
        from fixture_render import render_front

        stated = scene_stamp()
        render_front(path.parent / "CURRENT.png")
        after = scene_stamp()
        if stated != after:
            raise ValueError("live_scene_changed_while_rendering_local_before_image")
        save(path.parent / "LOCAL_STATE.json", after)
        save(path.parent / "BLENDER_RESULT.json", {"render_invoked": True, "owned_blender_pid": os.getpid(),
             "native_command_ns": perf_counter_ns() - started})
        return
    if action == "contour":
        scene_stamp()
        normal_trace(path)
    else:
        if action in ("render", "edit"):
            scene_stamp()
        runpy.run_path(str(PRIOR / "broker_native.py"), init_globals={"REQUEST": str(path)})
    if action in ("contour", "render", "edit"):
        save(path.parent / "LOCAL_STATE.json", scene_stamp())


if "REQUEST" in globals():
    main(REQUEST)
