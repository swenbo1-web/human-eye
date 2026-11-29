"""Ordinary Blender's main-thread work for the shared eye views and optional pull."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from wind_mesh import EYES, SourceRays, context_facts, current, image_xy, live_mesh
from wind_pull import PREVIEW_NAME, STORE, activate, preview_state, revise, summarize
from native016 import display_mesh, local_layers
from render_common import render_view, studio


VIEWS = ("front", "target_angle", "reference_angle")
PULL_VIEWS = ("front", "target_angle")
ARTIFACTS = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind")


def save(path, result):
    with path.open("x", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def native_packet(path, mesh):
    with path.open("xb") as stream:
        fields = dict(points=mesh.points, base=mesh.basis, native_triangles=mesh.faces, triangle_loops=mesh.loops,
                      native_polygons=mesh.polygons, triangle_material_slots=mesh.materials,
                      evaluated_corner_normals=mesh.corner_normals, matrix_world=mesh.matrix)
        if mesh.packed_corner_normals is not None:
            fields["authored_corner_normals"] = mesh.packed_corner_normals
        np.savez_compressed(stream, **fields)


def render_material(obj, out, views):
    with studio() as (scene, cam):
        scene.collection.objects.link(obj)
        return [{**render_view(scene, cam, view, "material", out / (view + ".png")), "panel": "material"}
                for view in views]


def render_layers(obj, mesh, out, mode):
    out.mkdir()
    arrays = (mesh.points, mesh.faces)
    with studio() as (scene, cam):
        if mode == "layers":
            main, other, proof = local_layers(scene, cam, mesh.world, mesh.faces)
            displays = [] if main is None else [("principal", main)]
            if other is not None and other.any():
                displays.append(("foreground", other))
        else:
            displays, proof = [("solid", np.ones(len(mesh.faces), dtype=bool))], None
        frames = []
        for label, owned in displays:
            shape = display_mesh(scene, obj, owned, arrays, label)
            try:
                frames.extend({**render_view(scene, cam, role, "solid", out / f"{label}_{role}.png"), "panel": label}
                              for role in VIEWS)
            finally:
                data = shape.data
                bpy.data.objects.remove(shape, do_unlink=True)
                bpy.data.meshes.remove(data)
    return frames, proof


def regular_samples(rays):
    target = image_xy([EYES["target"]], "front")[0]
    locations = [(round(target[0]+x), round(target[1]+y))
                 for y in (2, 44, 64, 84) for x in (-45, 0, 45)]
    rows = []
    for pixel in locations:
        row = rays.at("front", pixel)
        rows.append(row)
    return rows


def observe(obj, mesh, job, out):
    mode = job["mode"]
    if mode not in {"material", "compare_geometry", "layers"}:
        raise ValueError("observation_mode_not_supported")
    begin = perf_counter_ns()
    rays = SourceRays(mesh)
    direct = job.get("at")
    witnesses = [rays.at(direct["view"], direct["pixel"])] if direct else regular_samples(rays)
    measure = perf_counter_ns() - begin
    frames = [] if mode == "layers" else render_material(obj, out, VIEWS)
    layers = None
    if mode != "material":
        shape, layers = render_layers(obj, mesh, out / "local_geometry", mode)
        frames.extend({**row, "file": "local_geometry/" + row["file"]} for row in shape)
    return {"status": "observed" if frames else "unknown", "mode": mode, "witnesses": witnesses, "layers": layers,
            "frames": frames, "render_count": len(frames), "witness_capture_ns": measure, "mesh": mesh}


def rollback_action(obj, old_value, old_state):
    if old_state is None:
        saved = bpy.app.driver_namespace.pop(STORE, None)
        if saved:
            key = obj.data.shape_keys.key_blocks[PREVIEW_NAME]
            obj.shape_key_remove(key)
            if saved["basis_was_added"]:
                obj.shape_key_remove(obj.data.shape_keys.key_blocks[0])
    else:
        obj.data.shape_keys.key_blocks[PREVIEW_NAME].value = old_value
        bpy.app.driver_namespace[STORE] = old_state
    obj.data.update()
    bpy.context.view_layer.update()


def pull(obj, before, job, out):
    args = job["arguments"]
    action = args["action"]
    old_value = old_state = None
    if action != "preview":
        data, key = preview_state(obj, before)
        old_value, old_state = key.value, dict(data)
    if action == "preview" and args["live_version_sha256"] != before.version:
        raise ValueError("witness_is_stale_against_actual_current_blender_shape_keys")
    if action == "preview":
        exact = SourceRays(before).at(args["at"]["view"], args["at"]["pixel"])
        if exact["status"] != "principal_transition_observed" or exact["witness"] != args["witness"]:
            raise ValueError("witness_is_ambiguous_stale_or_outside_the_skin_transition")
    before_dir, after_dir = out / "before", out / "after"
    before_dir.mkdir()
    after_dir.mkdir()
    initial = render_material(obj, before_dir, PULL_VIEWS)
    if current(obj).version != before.version:
        raise ValueError("current_evaluated_source_changed_before_the_write")
    mutated = False
    try:
        after = activate(obj, before, args) if action == "preview" else revise(obj, before, args)
        mutated = True
        report = summarize(obj, before, after)
        changed = render_material(obj, after_dir, PULL_VIEWS)
        if current(obj).version != after.version:
            raise ValueError("after_render_source_changed")
    except Exception:
        if mutated:
            rollback_action(obj, old_value, old_state)
        raise
    return {"status": "preview_adjusted", "action": action, "mesh": after, "before_version": before.version,
            "before_frames": initial, "after_frames": changed, "actual_write": report, "render_count": len(initial)+len(changed)}


def main(path):
    started, cpu = perf_counter_ns(), process_time_ns()
    job = Path(path).resolve(strict=True)
    command = json.loads(job.read_bytes())
    work = Path(command["work_root"]).resolve(strict=True)
    opened = Path(bpy.data.filepath).resolve(strict=True)
    if (os.getpid() != command["blender_pid"] or not opened.is_relative_to(work)
            or not work.is_relative_to(ARTIFACTS.parent.resolve())
            or not job.is_relative_to(ARTIFACTS.parent.resolve())
            or bpy.context.preferences.filepaths.use_auto_save_temporary_files):
        raise ValueError("private_current_blender_scope_not_proven")
    obj, problem = live_mesh()
    info = {"status": "unknown", "reason": problem, "pid": os.getpid()}
    if obj is not None:
        try:
            context = context_facts()
            start_capture = perf_counter_ns()
            source = current(obj)
            capture_ns = perf_counter_ns() - start_capture
            body = (observe if command["operation"] == "observe" else pull)(obj, source, command, job.parent)
            evaluated = body.pop("mesh")
            if context_facts() != context or current(obj).version != evaluated.version:
                raise RuntimeError("temporary_view_state_did_not_restore")
            native_packet(job.parent / "NATIVE_EVALUATED.npz", evaluated)
            info = {"pid": os.getpid(), "source_object": obj.name, "file_basename": opened.name,
                    "source_session_uid": str(obj.session_uid), "live_version_sha256": evaluated.version,
                    "evaluated_geometry_sha256": evaluated.digest, "native_capture_ns": capture_ns,
                    "view_restored": True, "asset_disk_write": False, **body}
        except ValueError as error:
            info["reason"] = str(error)
    info.update(cpu_ns=process_time_ns()-cpu, wall_ns=perf_counter_ns()-started)
    save(job.parent / "NATIVE_OBSERVED.json", info)
    print("Private evaluated surface receipt written.")


if "REQUEST" in globals():
    main(REQUEST)
