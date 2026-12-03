"""Native custody for the optional, read-only local refinement profile."""

from hashlib import file_digest, sha256
from pathlib import Path
from time import perf_counter_ns
import json
import zipfile

import bpy
import numpy as np

from .local_refine_profile import compare_profiles


_FIELDS = ("world", "triangles", "polygons", "triangle_loops", "material_slots", "matrix")
_MESH_ARRAY_LIMIT = 128 * 1024 * 1024


def unknown(reason):
    return {"status": "unknown", "reason": reason, "reference_target_depth_mm": None, "writes": 0,
            "requests_further_edit": False}


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _digest_file(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def _identity(obj):
    return [slot.material.name_full if slot.material else None for slot in obj.material_slots]


def _rows(collection, field, width, dtype):
    result = np.empty(len(collection) * width, dtype=dtype)
    collection.foreach_get(field, result)
    return result.reshape(-1, width) if width > 1 else result


def material_receipt(obj, mesh):
    slots = _rows(obj.data.polygons, "material_index", 1, np.int32)
    return {"binding": _identity(obj), "slots": slots[mesh.polygons]}


def _native_block(info):
    matrix = info["matrix"]
    return {"world": info["points"] @ matrix[:3, :3].T + matrix[:3, 3],
            "triangles": info["triangles"], "polygons": info["polygons"], "triangle_loops": info["loops"],
            "matrix": matrix}


def native_endpoint(snapshot, obj, mesh, material):
    _require(obj.visible_get(view_layer=bpy.context.view_layer)
             and not snapshot.get("issues") and "local_refine_capture_unknown" not in snapshot,
             "whole_scene_visibility_unverified")
    identity = ("object", obj.name_full)
    entries = snapshot["meshes"]
    subject = entries.get(identity)
    _require(subject is not None
             and np.array_equal(subject["points"], mesh.points)
             and np.array_equal(subject["matrix"], mesh.matrix)
             and np.array_equal(subject["triangles"], mesh.faces)
             and np.array_equal(subject["polygons"], mesh.polygons)
             and np.array_equal(subject["loops"], mesh.loops),
             "native_subject_capture_mismatch")
    foreground = {}
    for key, entry in entries.items():
        if key == identity:
            continue
        name = key[1] + "#" + (":".join(map(str, key[3:])) if key[0] == "instance" else "")
        _require(name not in foreground, "native_foreground_identity_ambiguous")
        foreground[name] = _native_block(entry)
    return {"subject": {**_native_block(subject), "material_slots": material["slots"]},
            "occluders": foreground, "material_binding": material["binding"]}


def _shape_state(obj):
    key_set = obj.data.shape_keys
    records = []
    for key in key_set.key_blocks if key_set else ():
        points = _rows(key.data, "co", 3, np.float32)
        records.append({"name": key.name, "value": key.value, "mute": key.mute, "relative": key.relative_key.name,
                        "group": key.vertex_group, "coords_sha256": sha256(points.tobytes()).hexdigest(),
                        "value_editable": not key.is_property_readonly("value")})
    return records


def _load_pinned(pin, source_sha, scene, obj, proof, *, stage=None):
    receipt, path = Path(pin["receipt_path"]), Path(pin["array_path"])
    _require(receipt.resolve(strict=True) == receipt and path.resolve(strict=True) == path
             and receipt.stat().st_size <= 128 * 1024 and path.stat().st_size <= _MESH_ARRAY_LIMIT
             and _digest_file(receipt) == pin["receipt_sha256"] and _digest_file(path) == pin["array_sha256"],
             "historical_native_endpoint_pin_changed")
    meta = json.loads(receipt.read_bytes())
    _require(meta["status"] == "captured" and meta["source"]["sha256"] == source_sha
             and meta["array_file"]["sha256"] == pin["array_sha256"] and not meta["uncaptured_surface_reasons"]
             and meta["scene"] == scene.name and meta["view_layer"] == bpy.context.view_layer.name
             and meta["object"] == obj.name_full and meta["mesh"] == obj.data.name_full
             and meta["frame"] == proof["frame"] and meta["units_m"] == proof["units_m"]
             and meta["registered_triangle"] == proof["source_triangle"]
             and meta["registered_polygon"] == proof["source_polygon"],
             "historical_native_endpoint_provenance_unverified")
    with zipfile.ZipFile(path) as payload:
        _require(len(payload.infolist()) <= 2048
                 and sum(row.file_size for row in payload.infolist()) <= _MESH_ARRAY_LIMIT,
                 "historical_native_endpoint_array_budget")
    with np.load(path, allow_pickle=False) as raw:
        subject = {name: raw[name] for name in _FIELDS}
        source_face = proof["source_triangle"]
        _require(subject["triangles"][source_face].tolist() == proof["source_vertices"]
                 and subject["triangle_loops"][source_face].tolist() == proof["source_corner_loops"]
                 and int(subject["polygons"][source_face]) == proof["source_polygon"]
                 and int(subject["material_slots"][source_face]) == meta["registered_material_slot"],
                 "historical_native_registered_face_mismatch")
        if stage is not None:
            from .local_refine_opposite_eye_registration import geometry_digest, shape_key_digest

            fields = ("local", "native_base", "triangles", "triangle_loops", "polygons", "material_slots", "matrix")
            matrix, local = subject["matrix"], raw["local"]
            _require(geometry_digest(*(local if name == "local" else raw[name] for name in fields))
                     == stage["geometry_sha256"] and np.array_equal(
                         subject["world"], local @ matrix[:3, :3].T + matrix[:3, 3])
                     and shape_key_digest(meta["shape_keys"], meta["active_shape_key_index"],
                                          meta["shape_keys_relative"]) == stage["shape_keys_sha256"],
                     "historical_paired_native_stage_identity_unverified")
        foreground = {}
        for prefix, item in meta["occluder_arrays"].items():
            name = item["source"] + "#" + item["persistent_instance_id"]
            _require(name not in foreground, "historical_foreground_identity_ambiguous")
            foreground[name] = {field: raw[prefix + "__" + field] for field in _FIELDS if field != "material_slots"}
        return {"subject": subject, "occluders": foreground, "material_binding": meta["material_binding"]}, meta, raw["native_base"]


def _same(a, b, keys):
    return all(np.array_equal(a[key], b[key]) for key in keys)


def archived_endpoints(spec, scene, obj, mesh, snapshot, material, source, before, *, stages=None):
    pins = spec["local_profile"]
    _require(set(pins) == {"before", "current"}, "historical_native_endpoint_missing")
    old_sha, new_sha = spec["review_file"]["sha256"], spec["expected_input_sha256"]
    _require(_digest_file(before) == old_sha and _digest_file(source) == new_sha, "historical_source_file_changed")
    proof = spec["registration"]
    stages = {} if stages is None else stages
    baseline, old, old_base = _load_pinned(pins["before"], old_sha, scene, obj, proof, stage=stages.get("before"))
    expected, new, new_base = _load_pinned(pins["current"], new_sha, scene, obj, proof, stage=stages.get("current"))
    actual = native_endpoint(snapshot, obj, mesh, material)
    _require(all(np.array_equal(mesh.base, candidate) for candidate in (old_base, new_base))
             and old["material_binding"] == new["material_binding"] == material["binding"]
             and _same(expected["subject"], actual["subject"], _FIELDS)
             and expected["occluders"].keys() == actual["occluders"].keys()
             and all(_same(block, actual["occluders"][name], block) for name, block in expected["occluders"].items())
             and _shape_state(obj) == new["shape_keys"]
             and obj.active_shape_key_index == new["active_shape_key_index"]
             and (obj.data.shape_keys.use_relative if obj.data.shape_keys else None) == new["shape_keys_relative"],
             "historical_live_reopen_does_not_match_pinned_draft")
    _require(_digest_file(before) == old_sha and _digest_file(source) == new_sha, "historical_source_file_changed")
    binding = {"phase": "historical_selected_draft", "before_file_sha256": old_sha, "current_file_sha256": new_sha,
               "before_native_sha256": pins["before"]["array_sha256"], "current_native_sha256": pins["current"]["array_sha256"],
               "read_only": True}
    return baseline, actual, binding


def _summary(profile):
    sections = {}
    for key, raw in profile.get("sections", {}).items():
        row = {name: raw[name] for name in ("full_width_mm", "status", "reason", "center_sag_decrease_mm",
               "center_outward_motion_mm", "lowest_relative_height_increase_mm", "shape_change") if name in raw}
        if "material_point_drift" in raw:
            row["max_material_tangent_drift_mm"] = raw["material_point_drift"]["max_mm"]
        for endpoint in ("before", "after"):
            facts = raw[endpoint]
            row[endpoint] = {name: facts[name] for name in ("status", "reason", "center_sag_mm",
                "lowest_relative_height_mm", "lowest_offset_mm", "verified_full_intervals",
                "source_triangle", "foremost_owner", "at_interval_mm", "at_mm") if name in facts}
            if "lowest_source" in facts:
                row[endpoint]["lowest_source_triangle"] = facts["lowest_source"]["source_triangle"]
        sections[key] = row
    return {**profile, "sections": sections}


def compare(spec, baseline, current, allowed, hard, binding):
    proof = spec["registration"]
    _require(baseline["material_binding"] == current["material_binding"]
             and _same(baseline["subject"], current["subject"], ("triangles", "polygons", "triangle_loops",
                                                                 "material_slots", "matrix")),
             "material_pose_or_native_face_mapping_changed")
    _require(baseline["occluders"].keys() == current["occluders"].keys()
             and all(_same(block, current["occluders"][name], block) for name, block in baseline["occluders"].items()),
             "foreground_context_changed_between_drafts")
    front = spec["visual"]["views"]["front"]
    back = np.asarray(front["back"], dtype=np.float64)
    outward = np.asarray(proof["view_direction_outward"], dtype=np.float64)
    _require(np.isfinite(back).all() and np.isfinite(outward).all()
             and np.linalg.norm(back) > 0 and np.linalg.norm(outward) > 0,
             "registered_front_axis_unverified")
    back = back / np.linalg.norm(back)
    outward = outward / np.linalg.norm(outward)
    _require(np.allclose(back, outward, atol=2e-6, rtol=0), "registered_front_axis_unverified")
    right = np.cross(front.get("up", (0, 0, 1)), back)
    _require(np.isfinite(right).all() and np.linalg.norm(right) > 0, "registered_tangent_axes_unverified")
    right = right / np.linalg.norm(right)
    up = np.cross(back, right)
    _require(perf_counter_ns() < spec["deadline_ns"], "local_profile_deadline")
    profile = compare_profiles(baseline, current, registered_triangle=proof["source_triangle"],
        barycentric=proof["barycentric"], allowed_vertices=allowed & ~hard, protected_vertices=hard,
        outward_world=outward, tangent_axes_world={"horizontal": right, "vertical": up},
        radius_m=proof["max_radius_m"], units_m=proof["units_m"], scene_identity_verified=True,
        material_drift_limit_mm=.002, depth_uncertainty_mm=.002, comparison_uncertainty_mm=.008)
    return {**_summary(profile), "binding": binding}


def opposite_eye_review(spec):
    """Review a saved subject's current geometry without opening a write scope."""
    from . import local_refine_native as native
    from .local_refine_opposite_eye import measure
    from .local_refine_opposite_eye_registration import unknown_result, validate_live

    reference = spec.get("opposite_eye")
    if (spec.get("review_file") is None or reference is None or spec.get("preview_ref") != "current"
            or spec.get("reference_ref") != spec.get("opposite_eye_ref")):
        return unknown_result("opposite_eye_reference_mismatch_or_expired")
    try:
        native.guard_deadline(spec)
        scene, obj, mesh = native.archive_subject(spec)
        original, _ = native.isolated_file(spec)
        stage = validate_live(reference, spec, scene, obj, mesh)
        geometry = mesh.geometry()
        current = native_endpoint(native.capture_contact(), obj, mesh, material_receipt(obj, mesh))
        proof = spec["registration"]
        count = len(mesh.points)
        allowed = native.mask(proof["transition_vertices"], count, "local_refine_transition_indices_invalid")
        protected = np.logical_or.reduce([
            native.mask(ids, count, "local_refine_protected_indices_invalid")
            for ids in proof["hard_regions"].values()
        ])
        identity = {"session_id": spec["session_id"], "reference_ref": spec["reference_ref"],
                    "registration_sha256": reference["dossier_sha256"], "reference_id": reference["reference_id"],
                    "file_sha256": spec["expected_input_sha256"], "evaluated_geometry_sha256": geometry,
                    "object": obj.name_full, "frame": proof["frame"], "stage": stage}
        result = measure(current, proof, reference, allowed_vertices=allowed, protected_vertices=protected,
                         deadline_ns=spec["deadline_ns"], binding=identity)
        native.guard_deadline(spec)
        _require(native.mesh_read(obj).geometry() == geometry
                 and _digest_file(original) == spec["expected_input_sha256"],
                 "opposite_eye_source_changed_during_read")
        return {"status": "unknown" if result["status"] == "unknown" else "reviewed",
                "preview_ref": "current", "read_only": True, "writes": 0, "opposite_eye_comparison": result}
    except (OSError, RuntimeError, ValueError, TypeError, IndexError, KeyError) as error:
        return unknown_result(str(error)[:160] or "opposite_eye_native_evidence_unavailable")
