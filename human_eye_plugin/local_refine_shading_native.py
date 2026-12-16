"""Reversible, selective authored-corner shading on an editable Blender mesh."""

from hashlib import sha256
import json
from types import SimpleNamespace

import bpy
import numpy as np


MAX_CORNERS = 256
MAX_DIRECTION_CHANGE_DEG = 60.
ENCODING_ERROR_DEG = .02
LAYER_NAME = "Human Eye · Local Shading"
SWITCH_NAME = "Local Shading"
_BINDING = "_human_eye_scoped_corner_overlay_v1"
_STROKE = "_human_eye_local_shading_v2"


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _column(collection, field, width, dtype):
    value = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(field, value)
    return value if width == 1 else value.reshape((len(collection), width))


def _stamp(*values):
    state = sha256()
    for value in values:
        if isinstance(value, np.ndarray):
            state.update(repr((value.shape, value.dtype.str)).encode("ascii"))
            state.update(value.tobytes())
        else:
            state.update(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        state.update(b"\x00")
    return state.hexdigest()


def _raw_attr(mesh):
    attr = mesh.attributes.get("custom_normal")
    if attr is None:
        return None
    _require(attr.domain == "CORNER" and attr.data_type == "INT16_2D"
             and len(attr.data) == len(mesh.loops), "shading_corner_storage_unqualified")
    return attr.data


def _raw(mesh):
    data = _raw_attr(mesh)
    return None if data is None else _column(data, "value", 2, np.int32).astype(np.int16)


def _shape_state(mesh):
    keys = mesh.shape_keys
    if keys is None:
        return []
    return [(key.name, key.value, key.mute, key.relative_key.name, key.vertex_group,
             key.interpolation, key.slider_min, key.slider_max,
             _stamp(_column(key.data, "co", 3, np.float32))) for key in keys.key_blocks]


def _mesh_invariants(mesh):
    uv = [(layer.name, layer.active_render, _stamp(_column(layer.uv, "vector", 2, np.float32)))
          for layer in mesh.uv_layers]
    color = [(layer.name, layer.domain, layer.data_type, _stamp(_column(layer.data, "color", 4, np.float32)))
             for layer in mesh.color_attributes]
    styles = [(material.name_full, material.library.filepath if material.library else None)
              if material is not None else None for material in mesh.materials]
    return _stamp(_column(mesh.vertices, "co", 3, np.float32),
                  _column(mesh.edges, "vertices", 2, np.int32),
                  _column(mesh.edges, "use_edge_sharp", 1, np.bool_),
                  _column(mesh.loops, "vertex_index", 1, np.int32),
                  _column(mesh.loops, "edge_index", 1, np.int32),
                  _column(mesh.polygons, "loop_start", 1, np.int32),
                  _column(mesh.polygons, "loop_total", 1, np.int32),
                  _column(mesh.polygons, "use_smooth", 1, np.bool_),
                  _column(mesh.polygons, "material_index", 1, np.int32), styles, uv, color)


def is_layer(modifier):
    return (modifier.type == "NODES" and modifier.node_group is not None
            and modifier.node_group.get(_BINDING) is not None)


def _object(obj, *, allow_deform=False, allow_layer=True):
    _require(obj.type == "MESH" and obj.mode == "OBJECT" and obj.library is None
             and obj.data.library is None and obj.data.users == 1 and not obj.show_only_shape_key
             and all(slot.link == "DATA" for slot in obj.material_slots)
             and (obj.data.shape_keys is None or obj.data.shape_keys.use_relative)
             and (not obj.modifiers or allow_deform
                  or (allow_layer and len(obj.modifiers) == 1 and is_layer(obj.modifiers[0]))),
             "shading_native_custody_unqualified")


def _corner_state(mesh):
    mesh.calc_loop_triangles()
    totals = _column(mesh.polygons, "loop_total", 1, np.int32)
    starts = _column(mesh.polygons, "loop_start", 1, np.int32)
    edges = _column(mesh.loops, "edge_index", 1, np.int32)
    edge_sharp = _column(mesh.edges, "use_edge_sharp", 1, np.bool_)
    previous_edges = np.roll(edges, 1)
    previous_edges[starts] = edges[starts + totals - 1]
    return {
        "raw": _raw(mesh),
        "normals": _column(mesh.corner_normals, "vector", 3, np.float32),
        "points": _column(mesh.vertices, "co", 3, np.float32),
        "loops": _column(mesh.loops, "vertex_index", 1, np.int32),
        "triangles": _column(mesh.loop_triangles, "vertices", 3, np.int32),
        "triangle_loops": _column(mesh.loop_triangles, "loops", 3, np.int32),
        "polygon_map": _column(mesh.loop_triangles, "polygon_index", 1, np.int32),
        "corner_material": np.repeat(_column(mesh.polygons, "material_index", 1, np.int32), totals),
        "smooth_corner": np.repeat(_column(mesh.polygons, "use_smooth", 1, np.bool_), totals)
                         & ~edge_sharp[edges] & ~edge_sharp[previous_edges],
        "face_layout": _stamp(totals, starts, edges),
    }


def snapshot(obj, *, allow_deform=False):
    """Capture authored and actual evaluated fields without changing scene data."""
    _object(obj, allow_deform=allow_deform or is_stroke(obj))
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    base = obj.data
    evaluated_mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=depsgraph)
    try:
        data = _corner_state(evaluated_mesh)
        base_state = _corner_state(base)
        basis_identity = ("loops", "corner_material", "smooth_corner", "face_layout")
        _require(all(np.array_equal(base_state[key], data[key]) for key in basis_identity),
                 "shading_native_corner_mapping_changed")
        data["base_raw"] = base_state["raw"]
        data["shape_key_sha256"] = _stamp(_shape_state(base))
        data["static_sha256"] = _stamp(obj.name_full, base.name_full, _mesh_invariants(base),
                                       _mesh_invariants(evaluated_mesh), data["shape_key_sha256"],
                                       np.asarray(evaluated.matrix_world, dtype=np.float64))
        data["state_sha256"] = _stamp(data["static_sha256"], data["base_raw"], data["raw"], data["normals"])
        return data
    finally:
        evaluated.to_mesh_clear()


def signature(obj):
    """A serializable fingerprint for a same-draft view or independent cold reopen."""
    state = snapshot(obj)
    fields = ("state_sha256", "static_sha256", "shape_key_sha256")
    return {**{field: state[field] for field in fields},
            **{field + "_sha256": _stamp(state[field]) for field in ("points", "raw", "base_raw", "normals")}}


def _angles(left, right):
    left, right = left.astype(np.float64), right.astype(np.float64)
    return np.rad2deg(np.arctan2(np.linalg.norm(np.cross(left, right), axis=1),
                                np.einsum("ij,ij->i", left, right)))


def _set_rows(mesh, loops, encoded):
    attr = _raw_attr(mesh)
    _require(attr is not None, "shading_raw_storage_missing")
    for row, value in zip(loops, encoded, strict=True):
        setattr(attr[row], "value", tuple(int(x) for x in value))
    mesh.update()


def _encode(obj, baseline, selection, direction):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    # The throwaway meshes are never linked to any scene.
    check_mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
    encoded_mesh = None
    try:
        encoded_mesh = check_mesh.copy()
        target = baseline["normals"].copy()
        target[selection] = direction
        encoded_mesh.normals_split_custom_set(target.tolist())
        encoded = _raw(encoded_mesh)[selection]
        _set_rows(check_mesh, selection.tolist(), encoded)
        actual = _corner_state(check_mesh)
        outside = np.ones(len(target), dtype=np.bool_)
        outside[selection] = False
        _require(np.array_equal(actual["raw"][outside], baseline["raw"][outside])
                 and np.array_equal(actual["normals"][outside], baseline["normals"][outside])
                 and np.array_equal(actual["raw"][selection], encoded)
                 and np.array_equal(actual["smooth_corner"], baseline["smooth_corner"]),
                 "shading_trial_would_change_unapproved_corners")
        error = _angles(actual["normals"][selection], direction)
        _require(np.isfinite(error).all() and float(error.max()) <= ENCODING_ERROR_DEG,
                 "shading_target_cannot_be_encoded_locally")
        return encoded, error
    finally:
        if encoded_mesh is not None:
            bpy.data.meshes.remove(encoded_mesh)
        bpy.data.meshes.remove(check_mesh)


def plan(obj, triangle, corner_normals, allowed_vertices, protected_vertices, skin_slots, *,
         allowed_loops, baseline=None, dose=1.):
    """Use pre-authorized face-corner identities and trusted directions from the native caller."""
    _object(obj, allow_layer=False)
    _require(not is_stroke(obj), "shading_existing_editable_stroke_requires_restore")
    _require(type(dose) in (int, float) and dose in (.5, 1.), "shading_supported_dose_is_half_or_full")
    current = snapshot(obj)
    _require(baseline is None or current["state_sha256"] == baseline["state_sha256"],
             "shading_bound_state_changed")
    baseline = current
    _require(type(triangle) is int and 0 <= triangle < len(baseline["triangles"]),
             "shading_anchor_unqualified")
    _require(baseline["raw"] is not None and baseline["base_raw"] is not None,
             "shading_exact_corner_storage_unavailable")
    count = len(baseline["normals"])
    _require(isinstance(corner_normals, dict) and 0 < len(corner_normals) <= MAX_CORNERS
             and all(type(row) is int and 0 <= row < count for row in corner_normals),
             "shading_corner_targets_unqualified")
    loops = sorted(corner_normals)
    selection = np.asarray(loops, dtype=np.int64)
    safe = set(allowed_vertices) - set(protected_vertices)
    anchor_loops = baseline["triangle_loops"][triangle]
    anchor_material = int(baseline["corner_material"][anchor_loops[0]])
    _require(anchor_material in skin_slots and set(loops).issubset(allowed_loops)
             and set(baseline["triangles"][triangle].tolist()).issubset(safe)
             and set(baseline["loops"][selection].tolist()).issubset(safe)
             and np.all(baseline["corner_material"][selection] == anchor_material)
             and np.all(baseline["smooth_corner"][selection]), "shading_corner_permission_or_native_layer_mismatch")
    direction = np.asarray([corner_normals[row] for row in loops], dtype=np.float64)
    _require(direction.shape == (len(loops), 3) and np.isfinite(direction).all(),
             "shading_target_direction_invalid")
    length = np.linalg.norm(direction, axis=1)
    _require(np.isfinite(length).all() and np.all(length > 0), "shading_target_direction_invalid")
    direction /= length[:, None]
    current_directions = baseline["normals"][selection].astype(np.float64)
    current_directions /= np.linalg.norm(current_directions, axis=1)[:, None]
    reference_error = _angles(current_directions, direction)
    _require(np.isfinite(reference_error).all() and float(reference_error.max()) <= MAX_DIRECTION_CHANGE_DEG,
             "shading_requested_direction_outside_bound")
    if dose == .5:
        # The normalized sum is the geodesic midpoint for the bounded directions.
        direction = current_directions + direction
        direction /= np.linalg.norm(direction, axis=1)[:, None]
    before = _angles(current_directions, direction)
    encoded, after = _encode(obj, baseline, selection, direction)
    _require(np.any(encoded != baseline["raw"][selection]) and float(before.max()) > ENCODING_ERROR_DEG
             and float(after.max()) < float(before.max()), "shading_already_within_reference_error")
    return {"loops": loops, "encoded": encoded.tolist(), "target_normals": direction.tolist(),
            "source_triangle": triangle, "baseline_sha256": baseline["state_sha256"],
            "static_sha256": baseline["static_sha256"], "summary": {
                "selected_corners": len(loops), "dose": dose, "max_requested_degrees": float(before.max()),
                "initial_max_reference_error_degrees": float(reference_error.max()),
                "detached_encoding_max_error_degrees": float(after.max()),
                "max_allowed_degrees": MAX_DIRECTION_CHANGE_DEG, "target_source_slot": anchor_material}}


def _stroke_topology(mesh):
    return _stamp(len(mesh.vertices), _column(mesh.edges, "vertices", 2, np.int32),
                  _column(mesh.edges, "use_edge_sharp", 1, np.bool_),
                  _column(mesh.loops, "vertex_index", 1, np.int32),
                  _column(mesh.loops, "edge_index", 1, np.int32),
                  _column(mesh.polygons, "loop_start", 1, np.int32),
                  _column(mesh.polygons, "loop_total", 1, np.int32),
                  _column(mesh.polygons, "use_smooth", 1, np.bool_),
                  _column(mesh.polygons, "material_index", 1, np.int32))


def is_stroke(obj):
    return obj is not None and obj.type == "MESH" and _STROKE in obj.data


def _record(obj):
    serialized = obj.data.get(_STROKE)
    _require(type(serialized) is str and 0 < len(serialized) <= MAX_CORNERS * 72 + 256,
             "shading_editable_stroke_record_missing_or_invalid")
    row = json.loads(serialized)
    _require(type(row) is dict and set(row) == {"topology", "loops", "before", "after", "enabled"}
             and type(row["enabled"]) is bool and type(row["topology"]) is str
             and row["topology"] == _stroke_topology(obj.data), "shading_editable_stroke_topology_changed")
    loops = row["loops"]
    _require(type(loops) is list and 0 < len(loops) <= MAX_CORNERS
             and all(type(index) is int and 0 <= index < len(obj.data.loops) for index in loops)
             and loops == sorted(set(loops))
             and all(type(row[key]) is list and len(row[key]) == len(loops)
                     and all(type(pair) is list and len(pair) == 2
                             and all(type(value) is int and -32768 <= value <= 32767 for value in pair)
                             for pair in row[key]) for key in ("before", "after")),
             "shading_editable_stroke_corner_records_invalid")
    return row


def stroke_info(obj):
    """Expose the persistent editable control without relying on a modifier name."""
    row = _record(obj)
    return {"name": LAYER_NAME, "enabled": row["enabled"], "corners": len(row["loops"])}


def _write_record(obj, row):
    obj.data[_STROKE] = json.dumps(row, ensure_ascii=True, separators=(",", ":"))


def _bounded(before, after, rows, unsigned):
    outside = np.ones(len(before["normals"]), dtype=np.bool_)
    outside[rows] = False
    return (before["static_sha256"] == after["static_sha256"]
            and after["raw"] is not None and after["base_raw"] is not None
            and np.array_equal(before["raw"][outside], after["raw"][outside])
            and np.array_equal(before["base_raw"][outside], after["base_raw"][outside])
            and np.array_equal(before["normals"][outside], after["normals"][outside])
            and np.array_equal(after["base_raw"][rows], unsigned)
            and np.array_equal(after["raw"][rows], unsigned))


def _apply_rows(obj, before, loops, from_rows, to_rows):
    selection = np.asarray(loops, dtype=np.int64)
    expected, selected = (np.asarray(value, dtype=np.int16) for value in (from_rows, to_rows))
    _require(before["base_raw"] is not None and before["raw"] is not None
             and np.array_equal(before["base_raw"][selection], expected)
             and np.array_equal(before["raw"][selection], expected), "shading_editable_stroke_corner_conflict")
    _set_rows(obj.data, loops, selected)
    try:
        after = snapshot(obj, allow_deform=True)
        _require(_bounded(before, after, selection, selected), "shading_editable_stroke_outside_or_geometry_changed")
    except BaseException:
        _set_rows(obj.data, loops, expected)
        _require(snapshot(obj, allow_deform=True)["state_sha256"] == before["state_sha256"],
                 "shading_editable_stroke_rollback_unverified")
        raise


def _clean_data(group, donor, mesh):
    if group is not None:
        bpy.data.node_groups.remove(group)
    if donor is not None:
        bpy.data.objects.remove(donor)
    if mesh is not None and mesh.users == 0:
        bpy.data.meshes.remove(mesh)


def install(obj, plan):
    """Write only the registered authored rows and persist the reversible stroke."""
    _object(obj, allow_layer=False)
    _require(not is_stroke(obj), "shading_editable_stroke_already_installed")
    baseline = snapshot(obj)
    _require(plan["baseline_sha256"] == baseline["state_sha256"], "shading_bound_state_changed")
    loops = plan["loops"]
    row = {"topology": _stroke_topology(obj.data), "loops": loops,
           "before": baseline["base_raw"][loops].tolist(), "after": plan["encoded"], "enabled": True}
    _apply_rows(obj, baseline, loops, row["before"], row["after"])
    try:
        _write_record(obj, row)
        verify(obj, baseline, plan)
    except BaseException:
        _apply_rows(obj, snapshot(obj), loops, row["after"], row["before"])
        if is_stroke(obj):
            del obj.data[_STROKE]
        raise
    return SimpleNamespace(name=LAYER_NAME)


def _layer(obj, installed):
    name = installed if isinstance(installed, str) else installed.name
    modifier = obj.modifiers.get(name)
    _require(modifier is not None and is_layer(modifier) and modifier.node_group.get(_BINDING) == obj.name_full,
             "shading_layer_identity_changed")
    group = modifier.node_group
    nodes = [node for node in group.nodes if node.bl_idname == "GeometryNodeObjectInfo"]
    _require(len(nodes) == 1, "shading_layer_identity_changed")
    donor = nodes[0].inputs["Object"].default_value
    _require(donor is not None and not donor.users_collection and donor.data != obj.data,
             "shading_overlay_became_scene_source")
    return modifier, group, donor


def toggle(obj, installed, enabled):
    """Apply or undo our own corner changes without reverting any other edit."""
    _require(type(enabled) is bool, "shading_toggle_type_invalid")
    if is_stroke(obj):
        name = installed if isinstance(installed, str) else installed.name
        _require(name == LAYER_NAME and not any(is_layer(modifier) for modifier in obj.modifiers),
                 "shading_editable_stroke_identity_changed")
        _object(obj, allow_deform=True)
        row = _record(obj)
        current = row["after"] if row["enabled"] else row["before"]
        wanted = row["after"] if enabled else row["before"]
        original = snapshot(obj, allow_deform=True)
        _apply_rows(obj, original, row["loops"], current, wanted)
        try:
            _write_record(obj, {**row, "enabled": enabled})
        except BaseException:
            _apply_rows(obj, snapshot(obj, allow_deform=True), row["loops"], wanted, current)
            raise
        return
    modifier, group, _ = _layer(obj, installed)
    socket = group.interface.items_tree.get(SWITCH_NAME)
    _require(socket is not None and socket.socket_type == "NodeSocketBool", "shading_layer_switch_missing")
    switch_input = getattr(modifier.properties.inputs, socket.identifier)
    switch_input.value = enabled
    obj.update_tag()
    bpy.context.view_layer.update()


def remove(obj, installed):
    if is_stroke(obj):
        toggle(obj, installed, False)
        del obj.data[_STROKE]
        return
    modifier, group, donor = _layer(obj, installed)
    mesh = donor.data
    _require(group.users == 1 and donor.users == 1 and mesh.users == 1, "shading_overlay_shared")
    obj.modifiers.remove(modifier)
    _clean_data(group, donor, mesh)
    bpy.context.view_layer.update()


def verify(obj, baseline, plan, active=True):
    latest = snapshot(obj)
    _require(latest["static_sha256"] == baseline["static_sha256"], "shading_geometry_or_appearance_basis_changed")
    if not active:
        _require(latest["state_sha256"] == baseline["state_sha256"], "shading_rollback_not_exact")
        return {"status": "unchanged", "state_sha256": latest["state_sha256"], "selected_corners": len(plan["loops"])}
    loops = np.asarray(plan["loops"], dtype=np.int64)
    outside = np.ones(len(latest["normals"]), dtype=np.bool_)
    outside[loops] = False
    _require(latest["raw"] is not None and np.array_equal(latest["raw"][outside], baseline["raw"][outside])
             and np.array_equal(latest["normals"][outside], baseline["normals"][outside])
             and np.array_equal(latest["raw"][loops], np.asarray(plan["encoded"], dtype=np.int16))
             and (np.array_equal(latest["base_raw"], baseline["base_raw"]) if not is_stroke(obj)
                  else np.array_equal(latest["base_raw"][outside], baseline["base_raw"][outside])
                  and np.array_equal(latest["base_raw"][loops], np.asarray(plan["encoded"], dtype=np.int16))),
             "shading_evaluated_corner_protection_failed")
    angles = _angles(latest["normals"][loops], np.asarray(plan["target_normals"]))
    _require(np.isfinite(angles).all() and float(angles.max()) <= ENCODING_ERROR_DEG,
             "shading_actual_target_encoding_wrong")
    return {"status": "pass", "state_sha256": latest["state_sha256"],
            "selected_corners": len(loops), "changed_raw_inside": int(np.any(
                latest["raw"][loops] != baseline["raw"][loops], axis=1).sum()),
            "changed_evaluated_inside": int(np.any(latest["normals"][loops] != baseline["normals"][loops], axis=1).sum()),
            "unchanged_corners_outside": int(outside.sum()), "geometry_and_original_keys_exact": True,
            "protected_encoding_and_evaluation_exact": True,
            "max_target_direction_error_degrees": float(angles.max())}
