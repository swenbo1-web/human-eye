"""Read the selected key and evaluated grid in a separate factory Blender."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from time import perf_counter_ns
from types import SimpleNamespace

import bpy
import numpy as np


def _rows(collection, field, width, dtype):
    values = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(field, values)
    return values if width == 1 else values.reshape(len(collection), width)


def _digest(*arrays):
    hasher = sha256()
    for values in arrays:
        if values is None:
            hasher.update(b"<none>")
        else:
            hasher.update(repr((values.dtype.str, values.shape)).encode("ascii"))
            hasher.update(values.tobytes(order="C"))
    return hasher.hexdigest()


def _geometry(subject):
    source = subject.data
    obj = subject.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = obj.data
    mesh.calc_loop_triangles()
    authored = source.attributes.get("custom_normal")
    authored_rows = np.asarray([tuple(row.value) for row in authored.data], dtype=np.int16) if authored else None
    points = _rows(mesh.vertices, "co", 3, np.float32)
    digest = _digest(points, _rows(source.vertices, "co", 3, np.float32),
                     _rows(mesh.loop_triangles, "vertices", 3, np.int32),
                     _rows(mesh.loop_triangles, "loops", 3, np.int32),
                     _rows(mesh.loop_triangles, "polygon_index", 1, np.int32),
                     _rows(mesh.corner_normals, "vector", 3, np.float32), authored_rows,
                     np.asarray(obj.matrix_world, dtype=np.float64))
    return digest, sha256(points.tobytes(order="C")).hexdigest(), len(points)


def _measure(req, obj, geometry_sha):
    product_source = Path(__file__).with_name("local_refine_measure.py")
    loader = spec_from_file_location("local_refine_measure_delivery", product_source)
    product = module_from_spec(loader)
    loader.loader.exec_module(product)
    live = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = live.data
    mesh.calc_loop_triangles()
    points = _rows(mesh.vertices, "co", 3, np.float32)
    matrix = np.asarray(live.matrix_world, dtype=np.float64)
    data = SimpleNamespace(
        points=points,
        world=points @ matrix[:3, :3].T + matrix[:3, 3],
        faces=_rows(mesh.loop_triangles, "vertices", 3, np.int32),
        loops=_rows(mesh.loop_triangles, "loops", 3, np.int32),
        polygons=_rows(mesh.loop_triangles, "polygon_index", 1, np.int32),
        matrix=matrix,
    )
    shape_keys = obj.data.shape_keys
    pose = [(block.name, block.value, block.mute, block.vertex_group, block.relative_key.name,
             block.slider_min, block.slider_max,
             _digest(_rows(block.data, "co", 3, np.float32))) for block in shape_keys.key_blocks] if shape_keys else []
    return product.measure(req["measurement"], req["registration"], data, obj.name, obj.data.name,
                           pose, geometry_sha)


def run(job, output):
    started = perf_counter_ns()
    req = json.loads(job.read_bytes())
    source = Path(bpy.data.filepath).resolve(strict=True)
    if source != Path(req["path"]).resolve(strict=True) or job.parent != output.parent:
        raise ValueError("delivery_worker_opened_unexpected_file")
    scene = bpy.context.scene
    target = scene.objects.get(req["object"])
    if target is None or target.type != "MESH":
        raise ValueError("delivery_worker_named_mesh_missing")
    if target.mode != "OBJECT" or target.library or target.data.library or target.modifiers:
        raise ValueError("delivery_worker_named_editable_mesh_unavailable")
    bpy.context.view_layer.update()
    initial, position, count = _geometry(target)
    key_set = target.data.shape_keys
    key = key_set.key_blocks.get(req["layer"]) if key_set else None
    editable = bool(key and key_set.use_relative and not key.is_property_readonly("value")
                    and not key.mute and key.value == 1.0 and not target.show_only_shape_key)
    key_digest = _digest(_rows(key.data, "co", 3, np.float32)) if key else None
    disabled = restored = None
    if editable:
        weight = key.value
        try:
            key.value = 0.0
            target.data.update()
            bpy.context.view_layer.update()
            disabled, _, _ = _geometry(target)
        finally:
            key.value = weight
            target.data.update()
            bpy.context.view_layer.update()
        restored, _, _ = _geometry(target)
    frame = [scene.frame_current, scene.frame_subframe]
    units = scene.unit_settings.scale_length
    checks = {"independent_blender_process": os.getpid() != req["saved_host_pid"],
              "same_registered_pose": frame == req["frame"] and units == req["units_m"],
              "same_selected_evaluated_mesh": initial == req["evaluated_geometry_sha256"],
              "same_named_key_coordinates": key_digest == req["shape_key_coordinate_sha256"],
              "live_named_key_is_editable": editable,
              "zero_weight_exact_original": disabled == req["base_geometry_sha256"],
              "restored_weight_exact_candidate": restored == initial == req["evaluated_geometry_sha256"]}
    facts = {"pid": os.getpid(), "blender": bpy.app.version_string, "path": str(source),
             "object": target.name, "layer": req["layer"], "layer_value": key.value if key else None,
             "frame": frame, "units_m": units, "evaluated_point_count": count,
             "evaluated_positions_sha256": position, "evaluated_geometry_sha256": initial,
             "base_geometry_sha256_from_zero_weight": disabled, "restored_geometry_sha256": restored,
             "shape_key_coordinate_sha256": key_digest, "checks": checks, "wall_ns": perf_counter_ns() - started}
    if "measurement" in req and all(checks.values()):
        facts["measurement"] = _measure(req, target, restored)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(facts, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    if len(args) != 2:
        raise ValueError("delivery_worker_expected_job_and_output")
    run(Path(args[0]).resolve(strict=True), Path(args[1]).resolve())
