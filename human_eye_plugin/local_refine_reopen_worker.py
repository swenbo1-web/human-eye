"""Read the selected key and evaluated grid in a separate factory Blender."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType, SimpleNamespace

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


def _key_state(shape_keys, skip=()):
    return [(block.name, block.value, block.mute, block.vertex_group, block.relative_key.name,
             block.slider_min, block.slider_max, _digest(_rows(block.data, "co", 3, np.float32)))
            for block in shape_keys.key_blocks if block.name not in skip] if shape_keys else []


def _fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf8")).hexdigest()


def _read_shading(req, target, source):
    spec = spec_from_file_location("local_refine_shading_delivery", Path(__file__).with_name("local_refine_shading_native.py"))
    layer = module_from_spec(spec)
    spec.loader.exec_module(layer)
    expected = req["shading"]
    mechanism = expected.get("mechanism")
    if mechanism == "authored_corner_rows":
        info = layer.stroke_info(target)
        if (not info or info["name"] != req["layer"] or not info["enabled"]
                or info["corners"] != len(expected["loops"])):
            raise ValueError("independent_persisted_corner_stroke_missing")
        handle = req["layer"]
    else:
        handle = target.modifiers.get(req["layer"])
        if handle is None or not layer.is_layer(handle):
            raise ValueError("independent_shading_control_missing")
    checked = np.asarray(expected["loops"], dtype=np.int64)

    def endpoint(enabled):
        layer.toggle(target, handle, enabled)
        return layer.signature(target), layer.snapshot(target)

    def bounded(before, after):
        if before["static_sha256"] != after["static_sha256"]:
            return False
        outside = np.ones(len(before["normals"]), dtype=bool)
        outside[checked] = False
        return (np.array_equal(before["base_raw"][outside], after["base_raw"][outside])
                and np.array_equal(before["raw"][outside], after["raw"][outside])
                and np.array_equal(before["normals"][outside], after["normals"][outside]))

    initial, on = layer.signature(target), layer.snapshot(target)
    off, restored, cross = None, None, None
    geometry_check = True
    keys = target.data.shape_keys
    key = keys.key_blocks.get("Human Eye · Local Lift") if keys else None
    try:
        off, before = endpoint(False)
        enabled, after = endpoint(True)
        if key is not None:
            weight = key.value
            if weight != 1 or key.mute:
                raise ValueError("independent_shading_geometry_key_pose_mismatch")
            try:
                key.value = 0.
                target.data.update()
                bpy.context.view_layer.update()
                key_off_shading_off, key_off_before = endpoint(False)
                key_off_shading_on, key_off_after = endpoint(True)
                geometry_check = (not np.array_equal(on["points"], key_off_after["points"])
                                  and np.array_equal(key_off_before["points"], key_off_after["points"])
                                  and bounded(key_off_before, key_off_after))
                cross = {"geometry_off_shading_on": key_off_shading_on, "geometry_off_shading_off": key_off_shading_off}
            finally:
                key.value = weight
                target.data.update()
                bpy.context.view_layer.update()
    finally:
        restored, _ = endpoint(True)
    scene = bpy.context.scene
    checks = {"independent_blender_process": os.getpid() != req["saved_host_pid"],
              "same_registered_pose": [scene.frame_current, scene.frame_subframe] == req["frame"]
                  and scene.unit_settings.scale_length == req["units_m"],
              "same_selected_shading": initial == enabled == expected["selected"],
              "only_registered_corners_changed": bounded(before, on) and bounded(before, after),
              "shading_off_exact_baseline": off == expected["baseline"],
              "shading_restored_exact": restored == initial,
              "independent_existing_geometry_key": geometry_check}
    return {"pid": os.getpid(), "blender": bpy.app.version_string, "path": str(source), "object": target.name,
            "layer": req["layer"], "checks": checks,
            "shading": {"baseline": off, "selected": initial, "restored": restored, "cross_toggle": cross,
                        "geometry_key_available": key is not None, "authorized_loops": expected["loops"],
                        "mechanism": mechanism, "amount": expected.get("amount")}}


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
    # The two newly created delivery layers are already verified. The
    # comparator uses the same original non-delivery pose as the live scope.
    last = req.get("last_stroke")
    skip = (last["accepted_layer"], last["stroke_layer"]) if last else ()
    pose = _key_state(obj.data.shape_keys, skip)
    return product.measure(req["measurement"], req["registration"], data, obj.name, obj.data.name,
                           pose, geometry_sha)


def _read_last_stroke(req, target, key_set, stroke, stroke_editable, initial):
    expected = req["last_stroke"]
    accepted = key_set.key_blocks.get(expected["accepted_layer"]) if key_set else None
    related = bool(stroke_editable and accepted and key_set.animation_data is None
                   and stroke.relative_key == accepted and accepted.relative_key == key_set.reference_key
                   and not accepted.is_property_readonly("value") and accepted.value == 1.0
                   and not accepted.mute and not accepted.vertex_group and not stroke.vertex_group
                   and accepted.slider_min <= 0.0 <= 1.0 <= accepted.slider_max
                   and stroke.slider_min == 0 and stroke.slider_max == 1)
    accepted_hash = _digest(_rows(accepted.data, "co", 3, np.float32)) if accepted else None
    other_keys = _fingerprint(_key_state(key_set, (expected["accepted_layer"], expected["stroke_layer"])))
    resource_paths = _fingerprint(sorted(os.path.normcase(os.path.normpath(path)) for path in
                                        bpy.utils.blend_paths(absolute=True, packed=False, local=False)))
    states = {}

    def read(first, second):
        accepted.value = first
        stroke.value = second
        target.data.update()
        bpy.context.view_layer.update()
        geometry, position, count = _geometry(target)
        states[(first, second)] = (geometry, position, count)

    if related:
        try:
            read(1, 0)
            read(1, 1)
            read(0, 0)
        finally:
            # The independent copy is read-only on disk. Finish at its actual
            # persisted starting weights even if a check stops the sequence.
            accepted.value = stroke.value = 1.0
            target.data.update()
            bpy.context.view_layer.update()
        states["restored"] = _geometry(target)
    labels = {(1, 0): "1/0", (1, 1): "1/1", (0, 0): "0/0", "restored": "restored_1/1"}
    by_weight = {labels[key]: record[0] for key, record in states.items()}
    positions = {labels[key]: record[1] for key, record in states.items()}
    verified = {"last_stroke_relative_to_accepted": related,
                "accepted_key_coordinates": accepted_hash == expected["accepted_shape_key_coordinate_sha256"],
                "other_shape_keys_unchanged": other_keys == expected["unchanged_shape_keys_sha256"],
                "connected_resource_paths_unchanged": resource_paths == expected["connected_resource_paths_sha256"],
                "stroke_off_exact_accepted_draft": by_weight.get("1/0") == req["selected_geometry_sha256"]}
    facts = {"accepted_layer": expected["accepted_layer"], "stroke_layer": req["layer"],
             "accepted_layer_value": accepted.value if accepted else None,
             "stroke_layer_value": stroke.value if stroke else None,
             "accepted_shape_key_coordinate_sha256": accepted_hash,
             "unchanged_shape_keys_sha256": other_keys, "connected_resource_paths_sha256": resource_paths,
             "geometry_by_weight": by_weight, "evaluated_positions_sha256_by_weight": positions}
    # A live round trip must independently match both the 1/1 intermediate
    # evaluation and the starting saved state.
    restored = by_weight.get("restored_1/1")
    if restored != by_weight.get("1/1") or restored != initial:
        restored = None
    return by_weight.get("0/0"), restored, verified, facts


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
    if "colour" in req:
        from importlib import import_module

        package = ModuleType("_local_refine_colour_delivery")
        package.__path__ = [str(Path(__file__).resolve(strict=True).parent)]
        sys.modules[package.__name__] = package
        helper = import_module(package.__name__ + ".local_refine_appearance_edit")
        facts = helper.inspect(req, target, source)
        facts["wall_ns"] = perf_counter_ns() - started
        with output.open("x", encoding="utf-8") as handle:
            json.dump(facts, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        return
    if "shading" in req:
        facts = _read_shading(req, target, source)
        facts["wall_ns"] = perf_counter_ns() - started
        with output.open("x", encoding="utf-8") as handle:
            json.dump(facts, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        return
    if target.mode != "OBJECT" or target.library or target.data.library or target.modifiers:
        raise ValueError("delivery_worker_named_editable_mesh_unavailable")
    bpy.context.view_layer.update()
    initial, position, count = _geometry(target)
    key_set = target.data.shape_keys
    key = key_set.key_blocks.get(req["layer"]) if key_set else None
    editable = bool(key and key_set.use_relative and not key.is_property_readonly("value")
                    and not key.mute and key.value == 1.0 and not target.show_only_shape_key)
    key_digest = _digest(_rows(key.data, "co", 3, np.float32)) if key else None
    disabled = restored = last_facts = None
    checks_extra = {}
    if "last_stroke" in req:
        disabled, restored, checks_extra, last_facts = _read_last_stroke(req, target, key_set, key, editable, initial)
    elif editable:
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
              "restored_weight_exact_candidate": restored == initial == req["evaluated_geometry_sha256"],
              **checks_extra}
    facts = {"pid": os.getpid(), "blender": bpy.app.version_string, "path": str(source),
             "object": target.name, "layer": req["layer"], "layer_value": key.value if key else None,
             "frame": frame, "units_m": units, "evaluated_point_count": count,
             "evaluated_positions_sha256": position, "evaluated_geometry_sha256": initial,
             "base_geometry_sha256_from_zero_weight": disabled, "restored_geometry_sha256": restored,
             "shape_key_coordinate_sha256": key_digest, "checks": checks, "wall_ns": perf_counter_ns() - started}
    if last_facts is not None:
        facts["last_stroke"] = last_facts
    if "measurement" in req and all(checks.values()):
        facts["measurement"] = _measure(req, target, restored)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(facts, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    if len(args) != 2:
        raise ValueError("delivery_worker_expected_job_and_output")
    run(Path(args[0]).resolve(strict=True), Path(args[1]).resolve())
