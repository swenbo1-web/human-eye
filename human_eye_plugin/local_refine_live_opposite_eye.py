"""Read a bound original or an actual, unsaved visible-only lift."""

from math import isfinite
from time import perf_counter_ns
from types import SimpleNamespace

import bpy
import numpy as np

from .local_refine_opposite_eye import measure
from .local_refine_opposite_eye_registration import unknown_result, validate_live_scope
from .local_refine_profile_context import material_receipt, native_endpoint

_RESOLUTION_MM = .008


def _endpoint(kind, preview_ref, digest):
    return {"kind": kind, "preview_ref": preview_ref, "evaluated_geometry_sha256": digest}


def _same_context(first, second):
    subject = ("triangles", "polygons", "triangle_loops", "matrix", "material_slots")
    near = ("world", "triangles", "polygons", "triangle_loops", "matrix")
    return (first["material_binding"] == second["material_binding"]
            and all(np.array_equal(first["subject"][name], second["subject"][name]) for name in subject)
            and first["occluders"].keys() == second["occluders"].keys()
            and all(np.array_equal(block[name], second["occluders"][key][name])
                    for key, block in first["occluders"].items() for name in near))


def _comparison(first, second, endpoint):
    result = {"status": "unknown", "from": endpoint, "numeric_resolution_mm": _RESOLUTION_MM}
    a, b = (first or {}).get("section", {}), second.get("section", {})
    if a.get("status") != "measured" or b.get("status") != "measured":
        return {**result, "reason": "bilateral_endpoint_unverified"}
    before, now = a["target_excess_sag_mm"], b["target_excess_sag_mm"]
    if not isfinite(before) or not isfinite(now):
        return {**result, "reason": "bilateral_endpoint_unverified"}
    decrease = before - now
    result.update(status="measured", before_excess_sag_mm=before, current_excess_sag_mm=now,
                  excess_sag_decrease_mm=decrease,
                  excess_change="within_error" if abs(decrease) <= _RESOLUTION_MM else
                  "less_excess_sag" if decrease > 0 else "more_excess_sag")
    older, newer = a["target"]["nasal_crest"], b["target"]["nasal_crest"]
    if older["status"] != "measured" or newer["status"] != "measured":
        return {**result, "nasal_crest_status": "unknown"}
    change = newer["outward_above_own_chord_mm"] - older["outward_above_own_chord_mm"]
    return {**result, "nasal_crest_status": "measured", "nasal_crest_change_mm": change,
            "nasal_crest_change": "within_error" if abs(change) <= _RESOLUTION_MM else
            "higher" if change > 0 else "lower"}


def _previous_endpoint(scope, support, obj, live, material, base_id):
    from . import local_refine_native as native

    reference, geometry = support["basis_preview_ref"], support["before_geometry_sha256"]
    if "visible_lift_previous" not in scope:
        native.require(reference is None and geometry == base_id["evaluated_geometry_sha256"],
                       "opposite_eye_original_predecessor_unverified")
        return base_id, None
    previous, coordinates = scope["visible_lift_previous"]
    visibility = previous["deformation_visibility"]
    native.require(reference == previous["active"] == visibility["preview_ref"]
                   and geometry == previous["evaluated"] == visibility["evaluated_geometry_sha256"]
                   and visibility["status"] == "clear" and native.arrays_digest(coordinates) == previous["write_digest"],
                   "opposite_eye_previous_native_endpoint_unverified")
    # This snapshot was taken after the actual accepted earlier stroke. The
    # retired, plugin-held key coordinates independently bind its points.
    prior = SimpleNamespace(points=coordinates, matrix=live.matrix, faces=live.faces,
                            polygons=live.polygons, loops=live.loops)
    snapshot = native_endpoint(previous["deformation_contact_snapshot"], obj, prior, material)
    return _endpoint("previous_active", reference, geometry), snapshot


def _evaluate(spec, scope, obj, live, reference, original_path):
    from . import local_refine_native as native

    started = perf_counter_ns()
    proof = spec["registration"]
    original = scope["original"]
    base_id = _endpoint("original", None, original.geometry())
    active = scope["active"]
    current_id = base_id if active is None else _endpoint("current_active", active, live.geometry())
    material = material_receipt(obj, live)
    now_capture = native.capture_contact()
    current = native_endpoint(now_capture, obj, live, material)
    base = native_endpoint(scope["before_contact"], obj, original, material)
    native.require(_same_context(base, current), "opposite_eye_current_scene_visibility_or_native_mapping_changed")
    allowed = scope["eligible"]
    protected = np.logical_or.reduce(list(scope["hard"].values()))
    previous_id, previous_scene = base_id, None
    if active is not None:
        support, visibility = scope["visible_lift_support"], scope["deformation_visibility"]
        native.require(support["scope_ref"] == scope["ref"] and support["preview_ref"] == active
                      and active == visibility["preview_ref"] and visibility["status"] == "clear"
                      and live.geometry() == support["evaluated_geometry_sha256"] == visibility["evaluated_geometry_sha256"],
                      "opposite_eye_current_visible_draft_unverified")
        fixed = protected | ~allowed
        fixed[np.asarray(support["fixed_vertices"], dtype=np.intp)] = True
        native.require(np.array_equal(original.points[fixed], live.points[fixed]),
                       "opposite_eye_current_draft_protected_coordinates_changed")
        try:
            previous_id, previous_scene = _previous_endpoint(scope, support, obj, live, material, base_id)
            if previous_scene is not None:
                native.require(_same_context(previous_scene, current), "opposite_eye_previous_scene_context_changed")
        except (KeyError, ValueError):
            previous_id, previous_scene = None, None
    identity = {"phase": "live_original" if active is None else "active_trial", "session_id": spec["session_id"],
                "scope_ref": scope["ref"], "preview_ref": active, "reference_ref": spec["reference_ref"],
                "registration_sha256": reference["dossier_sha256"], "file_sha256": spec["expected_input_sha256"],
                "evaluated_geometry_sha256": current_id["evaluated_geometry_sha256"], "object": obj.name_full,
                "object_uid": str(obj.session_uid), "frame": proof["frame"], "stage": "live",
                "current": current_id, "original": base_id, "previous": previous_id}

    def evaluate(endpoint, binding=None):
        return measure(endpoint, proof, reference, allowed_vertices=allowed, protected_vertices=protected,
                       deadline_ns=spec["deadline_ns"], binding=binding)

    measured = evaluate(current, identity)
    reference_result = measured if active is None else None
    earlier = None
    if active is not None and measured.get("section", {}).get("status") == "measured":
        reference_result = evaluate(base)
        if previous_scene is not None:
            earlier = evaluate(previous_scene)
    previous_result = reference_result if previous_id == base_id else earlier
    measured["comparison"] = {
        "relative_to_original": _comparison(reference_result, measured, base_id),
        "relative_to_previous": _comparison(previous_result, measured, previous_id),
    }
    native.require(native.verify_unchanged_context(scope, obj, spec).geometry() == live.geometry()
                   and native.file_hash(original_path) == spec["expected_input_sha256"],
                   "opposite_eye_source_changed_during_live_read")
    measured["live_read_cost"] = {"current_capture_wall_ns": now_capture["wall_ns"],
                                  "current_geometry_wall_ns": measured["wall_ns"],
                                  "original_recomputed_wall_ns": reference_result["wall_ns"]
                                  if reference_result is not None and active is not None else 0,
                                  "previous_recomputed_wall_ns": earlier["wall_ns"] if earlier is not None else 0,
                                  "wall_ns": perf_counter_ns() - started}
    return {"status": "unknown" if measured["status"] == "unknown" else "reviewed",
            "preview_ref": active or "base", "read_only": True, "writes": 0, "trial_attempt_consumed": False,
            "opposite_eye_comparison": measured}


def live_review(spec, state):
    """Do not activate a shape key, grant review-to-save authority, or consume a trial."""
    from . import local_refine_native as native

    reference = spec.get("opposite_eye")
    if (reference is None or reference.get("schema") != 2
            or spec.get("reference_ref") != spec.get("opposite_eye_ref")):
        return {**unknown_result("opposite_eye_reference_mismatch_or_expired"), "preview_ref": None}
    try:
        path, _ = native.isolated_file(spec)
        scope, obj = native.bound_scope(state, spec)
        native.require(scope["ref"] == spec["scope_ref"] and "regional_selected" not in scope
                       and spec["preview_ref"] == (scope["active"] or "base"),
                       "opposite_eye_live_scope_or_preview_expired")
        live = native.verify_unchanged_context(scope, obj, spec)
        validate_live_scope(reference, spec, bpy.context.scene, obj, scope)
        return _evaluate(spec, scope, obj, live, reference, path)
    except (OSError, RuntimeError, ValueError, TypeError, IndexError, KeyError) as error:
        return {**unknown_result(str(error)[:160] or "opposite_eye_live_evidence_unavailable"),
                "preview_ref": None, "trial_attempt_consumed": False}
