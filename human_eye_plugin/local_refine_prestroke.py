"""Read the current marked points and optionally bound one authorized sparse stroke."""

from fractions import Fraction
from math import inf, nextafter
from time import perf_counter_ns

from .local_refine_sparse import ARRIVAL_TOLERANCE_MM, registration_binding
from .local_refine_sparse_profile import target_residuals


def point_reach(point, peak_mm, total_mm, error_mm):
    """Maximize the relaxed axial motion of one point on its three native corners."""
    allowed = set(point["write_support"]["writable_vertices"])
    weights = sorted((Fraction(weight) for vertex, weight in
                      zip(point["vertices"], point["barycentric"], strict=True)
                      if vertex in allowed), reverse=True)
    total, peak = Fraction(total_mm), Fraction(peak_mm)
    bound = Fraction(0)
    for weight in weights:
        allocation = min(total, peak)
        bound += weight * allocation
        total -= allocation
    # Each bound spends the full budget independently. Expand once for the
    # native-coordinate uncertainty and round the published bound upward.
    upper = nextafter(float(bound + Fraction(error_mm)), inf)
    lo, hi = point["interval_mm"]

    def verdict(impossible):
        return "ruled_out" if impossible else "not_ruled_out"

    tolerance = ARRIVAL_TOLERANCE_MM
    return {"optimistic_raw_upper_mm": float(bound), "conservative_upper_mm": upper,
            "nominal_interval": verdict(upper < lo),
            "any_target_within_tolerance": verdict(upper < lo - tolerance),
            "whole_interval_within_tolerance": verdict(upper < hi - tolerance or hi - lo > 2 * tolerance)}


def _marks(points, scope, live):
    visible = [point for point in points if point["visibility"]["status"] == "verified"]
    measured = iter(target_residuals(visible, scope["original"].world, live.world,
                                    scope["direction"], scope["metres"]))
    marks = []
    for point in points:
        mark = {key: point[key] for key in ("triangle", "polygon", "vertices", "corner_loops",
                                           "barycentric", "visibility", "write_support", "target_evidence_issue")
                if key in point}
        if point["visibility"]["status"] == "verified":
            actual = next(measured)
            mark.update(actual_outward_since_bind_mm=actual["axial_change_mm"],
                        actual_lateral_since_bind_mm=actual["lateral_change_mm"])
            if "interval_mm" in actual:
                low, high = actual["remaining_target_interval_mm"]
                mark.update(authored_outward_interval_mm=actual["interval_mm"],
                            actual_remaining_to_authored_interval_mm=[low, high],
                            lower_endpoint_within_arrival_tolerance=bool(abs(low) <= ARRIVAL_TOLERANCE_MM),
                            whole_interval_within_arrival_tolerance=actual["target_interval_within_arrival_tolerance"])
        marks.append(mark)
    return marks


def _forecast(spec, scope, obj, evidence, readback_marks, remaining, native):
    strength = spec["strength"]
    configured, _, allowed = native.sparse_strengths(spec)
    authorized = strength in allowed and remaining != 0
    error_mm = native.POSITION_TOLERANCE_M * 1000
    amount = native.STRENGTH_FRACTIONS[strength] * scope["radius"]
    total_mm = float(amount * scope["weights"].sum() * 1000)
    peak_mm = amount * 1000
    marks = []
    for point, readback in zip(evidence.get("points", ()), readback_marks, strict=True):
        native.guard_deadline(spec)
        mark = {key: value for key, value in readback.items() if key not in (
            "actual_lateral_since_bind_mm", "lower_endpoint_within_arrival_tolerance", "whole_interval_within_arrival_tolerance")}
        if "authored_outward_interval_mm" not in mark:
            mark.pop("actual_outward_since_bind_mm", None)
        if authorized and point.get("classification") == "outward_interval":
            mark["relaxed_reach"] = point_reach(point, peak_mm, total_mm, error_mm)
        marks.append(mark)

    feasibility = None
    if not authorized:
        decision = ("trial_attempt_limit_reached" if remaining == 0 else "strength_not_authorized")
    elif not marks:
        decision = "needs_registered_target_evidence"
    elif any(mark["visibility"]["status"] != "verified" for mark in marks):
        decision = "needs_source_visibility_evidence"
    elif any("target_evidence_issue" in mark for mark in marks):
        decision = "needs_authored_target_evidence"
    elif any(not mark["write_support"]["full_triangle_supported"] for mark in marks):
        decision = "unsupported_by_original_stroke"
    elif evidence["status"] == "unchanged":
        decision = ("already_within_authored_tolerance" if all(row["whole_interval_within_arrival_tolerance"]
                                                               for row in readback_marks)
                    else "original_within_tolerance_current_requires_review")
    elif "transition_guide" in spec:
        decision = "configured_transition_guide_forecast_unverified"
    else:
        forecast_spec = {**spec, "allowed_strengths": [strength], "target_completion": "full_only"}
        feasibility = native.sparse_strength_feasibility(forecast_spec, scope, obj, evidence)
        decision = ("original_native_forecast_calculable" if
                    any(option["status"] == "calculable" for option in feasibility["options"])
                    else "original_native_forecast_not_established")

    def ruled_out(field):
        return [mark["triangle"] for mark in marks if mark.get("relaxed_reach", {}).get(field) == "ruled_out"]

    check = {"decision": decision, "strength": strength, "authorized_strengths": configured,
             "trial_attempts_remaining": remaining, "basis": "one_full_stroke_from_original_bound_shape",
             "would_replace_current_preview": scope["active"] is not None,
             "healthy_ideal_depth": {"status": "unknown", "reason": "no_authorized_corresponding_reference"},
             "authored_target_basis": "registered_marked_pixels_and_outward_axis",
             "arrival_tolerance_mm": ARRIVAL_TOLERANCE_MM, "coordinate_uncertainty_mm": error_mm,
             "total_displacement_cap_mm": total_mm if authorized else None,
             "peak_displacement_cap_mm": peak_mm if authorized else None,
             "per_point_bounds_spend_same_budget_independently": True,
             "nominal_interval_ruled_out_by_triangles": ruled_out("nominal_interval"),
             "any_target_within_tolerance_ruled_out_by_triangles": ruled_out("any_target_within_tolerance"),
             "requires_preview_and_review": True, "marks": marks}
    return check, feasibility


def measure(spec, scope, obj, live):
    from . import local_refine_native as native

    evidence = native.sparse_evidence(spec, scope, obj, live, inspect=True)
    marks = _marks(evidence.get("points", ()), scope, live)
    limits = spec.get("trial_limits")
    remaining = None if limits is None else max(0, limits["attempts"] - scope.get("bounded_trial_attempts", 0))
    identity = {"scope_ref": scope["ref"], "preview_ref": scope["active"],
                "base_geometry_sha256": scope["original"].geometry(), "evaluated_geometry_sha256": live.geometry()}
    observed = sum(mark["visibility"]["status"] == "verified" for mark in marks)
    result = {"status": "measured" if observed else "insufficient_evidence", **identity,
              "measurement_basis": "distance_to_registered_design_target", "wrote_shape_key": False}
    if spec.get("measurement_detail") == "points":
        status = "unknown" if not observed else "measured" if observed == len(marks) else "partial"
        result["current_mark_readback"] = {
            "status": status, **identity,
            "current_state": "active_preview" if scope["active"] is not None else "original_bound_shape",
            **{key: evidence[key] for key in ("target_id", "provenance", "registration_sha256",
                                            "camera_registration_sha256") if key in evidence},
            "comparison_basis": "current_evaluated_shape_minus_original_bound_shape",
            "authored_target_basis": "registered_marked_pixels_and_outward_axis",
            "arrival_tolerance_mm": ARRIVAL_TOLERANCE_MM, "trial_attempts_remaining": remaining,
            "healthy_ideal_depth": {"status": "unknown", "reason": "no_authorized_corresponding_reference"},
            "measured_mark_count": observed, "registered_mark_count": len(marks) if marks else None,
            "marks": [{**mark, "status": "measured" if mark["visibility"]["status"] == "verified" else "unknown"}
                      for mark in marks],
        }
        if status == "unknown":
            result["current_mark_readback"]["reason"] = evidence.get("reason", "no_verified_native_marks")
    result["target_evidence"] = evidence
    if "strength" in spec:
        check, feasibility = _forecast(spec, scope, obj, evidence, marks, remaining, native)
        result["prestroke_check"] = check
        if feasibility is not None:
            result["strength_feasibility"] = feasibility
    native.guard_deadline(spec)
    return result


def read_sparse(spec, scope, obj):
    from . import local_refine_native as native

    native.require(spec["scope_ref"] == scope["ref"] and scope["goal"] == "repair_sparse",
                   "local_refine_preview_scope_or_intent_invalid")
    live = native.verify_unchanged_context(scope, obj, spec)
    if "strength" in spec or spec.get("measurement_detail") == "points":
        return measure(spec, scope, obj, live)
    original = scope["original"]
    evidence = native.sparse_evidence(spec, scope, obj, live)
    status = evidence["status"]
    points = [row for row in evidence.get("points", ()) if "interval_mm" in row]
    measured = target_residuals(points, original.world, live.world, scope["direction"], scope["metres"])
    native.guard_deadline(spec)
    result = {"status": "measured" if status in {"qualified", "unchanged"} else status,
              "scope_ref": scope["ref"], "preview_ref": scope["active"],
              "base_geometry_sha256": original.geometry(), "evaluated_geometry_sha256": live.geometry(),
              "measurement_basis": "distance_to_registered_design_target", "target_evidence": evidence,
              "marked_target_measurement": measured, "wrote_shape_key": False}
    if spec.get("guided_sparse_actions") is True:
        result["strength_feasibility"] = native.sparse_strength_feasibility(spec, scope, obj, evidence)
    if scope["active"] is not None and scope.get("stroke_mode") == "half":
        result["draft_stroke"] = {"stroke_mode": "half", "original_target_complete": False,
                                  "fraction_of_original_conservative_target": .5}
    return result


def current_review(spec, original_file, state):
    """Resolve and read the one live draft inside the same native request."""
    from . import local_refine_native as native

    started = perf_counter_ns()
    scope, obj = native.bound_scope(state, spec)
    source = spec["armed_input"], spec["expected_input_sha256"]
    proof = spec["registration"]
    visual = spec.get("visual")
    targets = spec.get("sparse_targets")
    native.require(scope["goal"] == "repair_sparse" and "regional_selected" not in scope
                   and scope.get("sparse_input") == source and scope.get("sparse_registration") == proof
                   and scope.get("sparse_visual") == visual
                   and scope.get("sparse_target_bank") == native.fingerprint(targets),
                   "local_refine_current_sparse_registration_mismatch")
    preview = scope["active"]
    live = native.verify_unchanged_context(scope, obj, spec)
    geometry = live.geometry()
    base = scope["original"].geometry()
    context_ns = perf_counter_ns() - started
    current = {"status": "none", "object": obj.name, "source_triangle": proof["source_triangle"],
               "frame": proof["frame"], "input_sha256": source[1], "base_geometry_sha256": base,
               "evaluated_geometry_sha256": geometry}
    result = {"status": "no_active_draft", "read_only": True, "writes": 0,
              "wrote_shape_key": False, "current_draft_review": current}
    projection_ns = 0
    if preview is None:
        blocks = obj.data.shape_keys.key_blocks if obj.data.shape_keys is not None else None
        native.require(scope["key"] is None and (blocks is None or blocks.get(native.KEY_NAME) is None),
                       "local_refine_current_sparse_owned_layer_unverified")
    else:
        native.require(scope["key"] is not None, "local_refine_current_sparse_owned_layer_unverified")
        current.update(status="active", draft_identity_sha256=native.fingerprint([scope["ref"], preview, geometry]))
        binding = registration_binding(scope["original"], proof, visual) if visual is not None else None
        guides = (targets or {}).get("guides", ())
        matches = [guide for guide in guides if guide["registration"] == binding]
        if len(matches) == 1:
            request = {**spec, "scope_ref": scope["ref"], "preview_ref": preview, "target_id": matches[0]["target_id"]}
            measured = measure(request, scope, obj, live)
            readback = measured["current_mark_readback"]
            evidence = measured["target_evidence"]
            # These two native references also select edits on the writer route.
            del readback["scope_ref"], readback["preview_ref"]
            for mark, point in zip(readback["marks"], evidence.get("points", ()), strict=True):
                mark.pop("write_support", None)
                if mark["visibility"]["status"] == "verified":
                    mark["front_current_full_xy"] = point["views"]["front"]["current_full_xy"]
            readback["front_pixel_coordinate_convention"] = evidence.get("pixel_coordinate_convention")
            readback["draft_identity_sha256"] = current["draft_identity_sha256"]
            result.update(status=measured["status"], current_mark_readback=readback)
            projection_ns = evidence["projection_wall_ns"]
        else:
            result["status"] = "insufficient_evidence"
            current["marked_read_reason"] = ("current_sparse_target_not_unique" if matches
                                             else "current_sparse_target_not_registered")
    file_started = perf_counter_ns()
    native.guard_deadline(spec)
    native.require(native.file_hash(original_file) == source[1], "local_refine_input_file_changed")
    native.require(scope["active"] == preview and not scope["dirty"], "local_refine_current_sparse_draft_changed")
    native.guard_deadline(spec)
    result["read_cost"] = {"native_geometry_reads": 1, "full_scene_captures": 0, "solver_calls": 0, "renders": 0,
                           "context_wall_ns": context_ns, "projection_wall_ns": projection_ns,
                           "file_verification_wall_ns": perf_counter_ns() - file_started,
                           "wall_ns": perf_counter_ns() - started}
    return result
