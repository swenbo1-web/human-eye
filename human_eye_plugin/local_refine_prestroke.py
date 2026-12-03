"""Read what is visible and bound a single, already authorized sparse stroke."""

from fractions import Fraction
from math import inf, nextafter

from .local_refine_sparse import ARRIVAL_TOLERANCE_MM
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


def measure(spec, scope, obj, live):
    from . import local_refine_native as native

    evidence = native.sparse_evidence(spec, scope, obj, live, inspect=True)
    points = evidence.get("points", ())
    original = scope["original"]
    measured_points = [point for point in points if "interval_mm" in point]
    measured = target_residuals(measured_points, original.world, live.world, scope["direction"], scope["metres"])
    actual_by_triangle_point = {(row["triangle"], tuple(row["barycentric"])): row for row in measured}

    strength = spec["strength"]
    configured, _, allowed = native.sparse_strengths(spec)
    limits = spec.get("trial_limits")
    remaining = None if limits is None else max(0, limits["attempts"] - scope.get("bounded_trial_attempts", 0))
    authorized = strength in allowed and remaining != 0
    error_mm = native.POSITION_TOLERANCE_M * 1000
    amount = native.STRENGTH_FRACTIONS[strength] * scope["radius"]
    total_mm = float(amount * scope["weights"].sum() * 1000)
    peak_mm = amount * 1000
    marks = []
    for point in points:
        native.guard_deadline(spec)
        mark = {key: point[key] for key in ("triangle", "polygon", "vertices", "corner_loops",
                                           "barycentric", "visibility", "write_support", "target_evidence_issue")
                if key in point}
        actual = actual_by_triangle_point.get((point["triangle"], tuple(point.get("barycentric", ()))))
        if actual is not None:
            mark.update(authored_outward_interval_mm=point["interval_mm"],
                        actual_outward_since_bind_mm=actual["axial_change_mm"],
                        actual_remaining_to_authored_interval_mm=actual["remaining_target_interval_mm"])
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
        decision = ("already_within_authored_tolerance" if all(row["target_interval_within_arrival_tolerance"]
                                                               for row in measured)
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
    result = {"status": "measured" if any(mark["visibility"]["status"] == "verified" for mark in marks)
              else "insufficient_evidence", "scope_ref": scope["ref"], "preview_ref": scope["active"],
              "base_geometry_sha256": original.geometry(), "evaluated_geometry_sha256": live.geometry(),
              "measurement_basis": "distance_to_registered_design_target", "target_evidence": evidence,
              "prestroke_check": check, "wrote_shape_key": False}
    if feasibility is not None:
        result["strength_feasibility"] = feasibility
    native.guard_deadline(spec)
    return result
