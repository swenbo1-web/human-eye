"""Read the current marked points and optionally bound one authorized sparse stroke."""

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
