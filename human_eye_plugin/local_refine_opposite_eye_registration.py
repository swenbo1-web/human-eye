"""Custody for a configured comparison between two registered skin regions."""

from hashlib import file_digest, sha256
import json
from math import isfinite
from pathlib import Path
import re

import numpy as np


_MAX_BYTES = 32 * 1024
_PIN = {"dossier_path", "dossier_sha256"}
_FIELDS = {"schema", "reference_id", "object_name", "mesh_name", "scene", "view_layer", "frame", "units_m",
           "target_registered_triangle", "target_registration_sha256", "reference_coarse_triangle", "reference_registered_triangle",
           "reference_coarse_pixel", "reference_material_slot", "target_material_slot", "material_binding",
           "native_skin_path", "camera", "angle_world", "anchors", "holdout_lower_rim", "stages"}
_STAGE_FIELDS = {"input_sha256", "geometry_sha256", "shape_keys_sha256"}
_SAVED_SCHEMA = 1
_LIVE_SCHEMA = 2
PAIRED_SAVED_SCHEMA = 3
_SCHEMA_STAGES = {_SAVED_SCHEMA: {"base", "subtle", "light"}, _LIVE_SCHEMA: {"base"}}
_SIDES = ("reference", "target")


def _require(condition, reason):
    if not condition:
        raise ValueError("local_refine_opposite_eye_" + reason)


def _keys(value, fields):
    return type(value) is dict and value.keys() == fields


def _digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _json_digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return sha256(data.encode("utf8")).hexdigest()


def target_registration_digest(registration):
    """Keep the exact material anchor and original protection scope bound to the dossier."""
    return _json_digest(registration)


def _number(value):
    return type(value) in (int, float) and abs(value) <= 1e9 and isfinite(value)


def _vector(value, length):
    return type(value) is list and len(value) == length and all(_number(item) for item in value)


def _index(value):
    return type(value) is int and 0 <= value < 2**31


def _name(value):
    return type(value) is str and 0 < len(value) <= 128 and "\x00" not in value


def _unique_object(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs), "registration_duplicate_field")
    return result


def _read(path, expected):
    _require(path.is_file() and path.suffix == ".json", "registration_path_invalid")
    with path.open("rb") as stream:
        data = stream.read(_MAX_BYTES + 1)
    _require(len(data) <= _MAX_BYTES and sha256(data).hexdigest() == expected, "registration_pin_changed")
    return json.loads(data, object_pairs_hook=_unique_object)


def _valid_pixels(point, resolution):
    return _vector(point, 2) and all(0 <= value < size for value, size in zip(point, resolution, strict=True))


def _valid_tolerance(point):
    return _vector(point, 2) and all(0 < value <= 16 for value in point)


def _validate_landmarks(dossier, resolution):
    anchors = dossier["anchors"]
    _require(_keys(anchors, set(_SIDES)), "registration_landmarks_invalid")
    for side in _SIDES:
        pair = anchors[side]
        _require(_keys(pair, {"nasal", "temporal"}) and all(
            _keys(mark, {"pixel", "uncertainty_px"}) and _valid_pixels(mark["pixel"], resolution)
            and _valid_tolerance(mark["uncertainty_px"]) for mark in pair.values()), "registration_landmarks_invalid")
        _require(pair["nasal"]["pixel"] != pair["temporal"]["pixel"], "registration_landmarks_degenerate")
    holdout = dossier["holdout_lower_rim"]
    _require(type(holdout) is list and len(holdout) == 3 and all(
        _keys(mark, {"role", "reference", "target", "uncertainty_px"}) and _name(mark["role"])
        and _valid_tolerance(mark["uncertainty_px"])
        and all(_valid_pixels(mark[side], resolution) for side in _SIDES) for mark in holdout),
        "registration_rim_holdout_invalid")
    _require(len({mark["role"] for mark in holdout}) == len(holdout), "registration_rim_holdout_invalid")


def _validate_camera(dossier, registration):
    camera = dossier["camera"]
    _require(_keys(camera, {"world_camera", "scale", "resolution"}), "registration_camera_invalid")
    rows, scale, resolution = (camera[key] for key in ("world_camera", "scale", "resolution"))
    _require(type(rows) is list and len(rows) == 4 and all(_vector(row, 4) for row in rows)
             and rows[3] == [0, 0, 0, 1] and _number(scale) and scale > 0
             and type(resolution) is list and len(resolution) == 2
             and all(type(pixel) is int and 16 <= pixel <= 8192 for pixel in resolution), "registration_camera_invalid")
    axes = np.asarray(rows, dtype=np.float64)[:3, :3]
    angles = dossier["angle_world"]
    outward = registration.get("view_direction_outward")
    _require(_vector(outward, 3) and np.allclose(axes.T @ axes, np.eye(3), atol=2e-6, rtol=0)
             and np.linalg.det(axes) > 0 and np.allclose(axes[:, 2], outward, atol=2e-6, rtol=0)
             and _keys(angles, set(_SIDES)) and all(_vector(angle, 3) and abs(np.linalg.norm(angle) - 1) <= 2e-6
                                                   for angle in angles.values()), "registration_camera_invalid")
    _require(_valid_pixels(dossier["reference_coarse_pixel"], resolution), "registration_coarse_pixel_invalid")
    _validate_landmarks(dossier, resolution)


def _validate_dossier(dossier, registration, input_sha, schema):
    _require(_keys(dossier, _FIELDS) and type(dossier["schema"]) is int and dossier["schema"] == schema,
             "registration_schema_invalid")
    _require(type(dossier["reference_id"]) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", dossier["reference_id"])
             and all(_name(dossier[key]) for key in ("object_name", "mesh_name", "scene", "view_layer")),
             "registration_identity_invalid")
    frame = dossier["frame"]
    _require(dossier["object_name"] == registration["object_name"] and type(frame) is list and len(frame) == 2
             and type(frame[0]) is int and _number(frame[1]) and 0 <= frame[1] < 1 and frame == registration["frame"]
             and _number(dossier["units_m"]) and dossier["units_m"] > 0 and dossier["units_m"] == registration["units_m"],
             "registration_subject_or_pose_mismatch")
    _require(dossier["target_registration_sha256"] == target_registration_digest(registration),
             "registration_target_scope_mismatch")
    target, coarse, reference = (dossier[key] for key in ("target_registered_triangle", "reference_coarse_triangle",
                                                          "reference_registered_triangle"))
    path = dossier["native_skin_path"]
    slots = dossier["material_binding"]
    _require(all(_index(face) for face in (target, coarse, reference)) and target == registration["source_triangle"]
             and target not in (coarse, reference) and type(path) is list and 2 <= len(path) <= 512
             and all(_index(face) for face in path) and len(set(path)) == len(path) and path[0] == coarse and path[-1] == target,
             "registration_native_skin_path_invalid")
    _require(type(slots) is list and 0 < len(slots) <= 64 and all(name is None or _name(name) for name in slots)
             and all(_index(dossier[key]) and dossier[key] < len(slots) and slots[dossier[key]] is not None
                     for key in ("reference_material_slot", "target_material_slot")), "registration_materials_invalid")
    _validate_camera(dossier, registration)
    stages = dossier["stages"]
    known_stages = (_keys(stages, _SCHEMA_STAGES[schema]) if schema != PAIRED_SAVED_SCHEMA else
                    type(stages) is dict and 1 <= len(stages) <= 8 and all(
                        re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name) for name in stages))
    _require(known_stages and all(_keys(stage, _STAGE_FIELDS)
             and all(_digest(value) for value in stage.values()) for stage in stages.values()), "registration_stage_identity_invalid")
    _require(len({stage["input_sha256"] for stage in stages.values()}) == len(stages), "registration_stage_identity_invalid")
    matches = [name for name, stage in stages.items() if stage["input_sha256"] == input_sha]
    _require(len(matches) == 1, "registration_input_not_supported")
    return matches[0]


def _settings(config, workspace, source, output, registration, input_sha, schema):
    _require(_keys(config, _PIN) and _digest(config["dossier_sha256"])
             and type(config["dossier_path"]) is str and Path(config["dossier_path"]).is_absolute(),
             "registration_pin_required")
    path = Path(config["dossier_path"]).resolve(strict=True)
    _require(path != source and path.is_relative_to(workspace) and not path.is_relative_to(output),
             "registration_outside_owned_input_scope")
    digest = config["dossier_sha256"]
    dossier = _read(path, digest)
    accepted = (PAIRED_SAVED_SCHEMA if schema == _SAVED_SCHEMA and type(dossier) is dict
                and dossier.get("schema") == PAIRED_SAVED_SCHEMA else schema)
    stage = _validate_dossier(dossier, registration, input_sha, accepted)
    return {**dossier, "dossier_path": str(path), "dossier_sha256": digest, "stage": stage}


def settings(config, workspace, source, output, registration, input_sha):
    """Load an explicit SHA-pinned dossier for an owned saved-stage review."""
    return _settings(config, workspace, source, output, registration, input_sha, _SAVED_SCHEMA)


def live_settings(config, workspace, source, output, registration, input_sha):
    """Register only the original file used to start a live comparison scope."""
    return _settings(config, workspace, source, output, registration, input_sha, _LIVE_SCHEMA)


def paired_stage(reference, file_sha):
    """Look up a configured saved endpoint without using a caller-supplied stage."""
    _require(reference["schema"] == PAIRED_SAVED_SCHEMA, "paired_saved_registration_required")
    stages = [(name, entry) for name, entry in reference["stages"].items() if entry["input_sha256"] == file_sha]
    _require(len(stages) == 1, "paired_saved_source_not_registered")
    return stages[0]


def unknown_result(reason):
    """Preserve both unknowns and the read-only boundary on an inadmissible comparison."""
    return {"status": "unknown", "preview_ref": "current", "read_only": True, "writes": 0,
            "opposite_eye_comparison": {"status": "unknown", "reason": reason,
                                        "section": {"status": "unknown"}, "patch": {"status": "unknown"}, "writes": 0}}


def geometry_digest(local, native_base, triangles, triangle_loops, polygons, material_slots, matrix):
    """Hash source geometry using identical encodings for native captures and Blender reads."""
    state = sha256()
    arrays = ((local, "<f4"), (native_base, "<f4"), (triangles, "<i4"), (triangle_loops, "<i4"),
              (polygons, "<i4"), (material_slots, "<i4"), (matrix, "<f8"))
    for values, dtype in arrays:
        native = np.asarray(values, dtype=dtype, order="C")
        state.update(repr((native.dtype.str, native.shape)).encode("ascii"))
        state.update(native.tobytes())
    return state.hexdigest()


def shape_key_digest(shape_keys, active_shape_key_index, shape_keys_relative):
    return _json_digest([shape_keys, active_shape_key_index, shape_keys_relative])


def _validate_native(reference, spec, scene, obj, mesh, schema, *, scope=None):
    import bpy

    from .local_refine_native import guard_deadline
    from .local_refine_profile_context import _shape_state, material_receipt

    guard_deadline(spec)
    path = Path(reference["dossier_path"])
    _require(path.resolve(strict=True) == path, "registration_pin_changed")
    pinned = _read(path, reference["dossier_sha256"])
    stage = _validate_dossier(pinned, spec["registration"], spec["expected_input_sha256"], schema)
    _require(stage == reference["stage"] and all(reference[key] == value for key, value in pinned.items()),
             "registration_context_changed")
    expected = pinned["stages"][stage]
    with Path(spec["armed_input"]).open("rb") as stream:
        _require(file_digest(stream, "sha256").hexdigest() == expected["input_sha256"], "stage_file_changed")
    _require(scene.name == pinned["scene"] and bpy.context.view_layer.name == pinned["view_layer"]
             and [scene.frame_current, scene.frame_subframe] == pinned["frame"]
             and float(scene.unit_settings.scale_length) == pinned["units_m"]
             and obj.name_full == pinned["object_name"] and obj.data.name_full == pinned["mesh_name"],
             "stage_native_subject_or_pose_changed")
    actual = material_receipt(obj, mesh)
    geometry = geometry_digest(mesh.points, mesh.base, mesh.faces, mesh.loops, mesh.polygons, actual["slots"], mesh.matrix)
    keys = obj.data.shape_keys
    records = _shape_state(obj)
    index = obj.active_shape_key_index
    relative = keys.use_relative if keys else None
    if scope is not None:
        own_names = {scope["key"].name} if scope["key"] is not None else set()
        if scope["basis_owned"]:
            own_names.add(scope["basis_name"])
        records = [row for row in records if row["name"] not in own_names]
        _require(index == scope["active_index_before"], "stage_native_geometry_or_keys_changed")
        if not records and scope["basis_owned"]:
            relative = None
    shape = shape_key_digest(records, index, relative)
    _require(actual["binding"] == pinned["material_binding"] and geometry == expected["geometry_sha256"]
             and shape == expected["shape_keys_sha256"], "stage_native_geometry_or_keys_changed")
    guard_deadline(spec)
    return stage


def validate_live(reference, spec, scene, obj, mesh):
    """Check the current saved stage before using any of its native evidence."""
    schema = reference["schema"]
    _require(schema in (_SAVED_SCHEMA, PAIRED_SAVED_SCHEMA), "saved_stage_registration_required")
    return _validate_native(reference, spec, scene, obj, mesh, schema)


def validate_live_base(reference, spec, scene, obj, mesh):
    """Verify the unchanged original, before any owned trial exists."""
    return _validate_native(reference, spec, scene, obj, mesh, _LIVE_SCHEMA)


def validate_live_scope(reference, spec, scene, obj, scope):
    """Bind the original of an already verified live scope back to the reference dossier."""
    _require(scope["session"] == spec["session_id"] and scope["object_uid"] == str(obj.session_uid)
             and scope["goal"] == "lift_dent", "live_scope_mismatch")
    return _validate_native(reference, spec, scene, obj, scope["original"], _LIVE_SCHEMA, scope=scope)
