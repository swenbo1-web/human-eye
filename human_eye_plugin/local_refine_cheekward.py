"""Signed center displacement implied by a registered cheekward section."""

from math import isfinite


SPAN_MM = 3.5
OFFSETS_MM = tuple(i * .5 for i in range(8))


def center_displacement(center_mm, far_mm, current_slope, historical_slope, repeat_mm, station_gaps):
    """Compare two sections expressed in one outward axis and one material basis."""
    values = (center_mm, far_mm, current_slope, historical_slope, repeat_mm)
    if not all(isfinite(value) for value in values) or repeat_mm <= 0.:
        raise ValueError("cheekward_invalid_registered_measurement")
    slope_only = SPAN_MM * (current_slope - historical_slope)
    from_endpoints = far_mm + slope_only
    result = {
        "status": "measured",
        "axis": "registered_frontal_outward",
        "span_mm": SPAN_MM,
        "repeatability_mm": repeat_mm,
        "current_slope_mm_per_mm": current_slope,
        "historical_slope_mm_per_mm": historical_slope,
        "center_to_history_mm": center_mm,
        "far_to_history_mm": far_mm,
        "center_to_match_slope_if_far_held_mm": slope_only,
        "center_from_endpoint_and_slope_mm": from_endpoints,
        "center_closure_error_mm": from_endpoints - center_mm,
    }
    if abs(from_endpoints - center_mm) > repeat_mm:
        reason = "cheekward_center_and_endpoint_measurements_disagree"
    elif abs(center_mm) <= repeat_mm or abs(from_endpoints) <= repeat_mm:
        reason = "cheekward_center_within_repeatability"
    elif (len(station_gaps) == len(OFFSETS_MM) and all(value is not None and
          abs(value - center_mm) <= repeat_mm for value in station_gaps)):
        reason = "cheekward_common_displacement_without_local_shape_difference"
    elif center_mm < 0. or from_endpoints < 0.:
        reason = "cheekward_center_recovery_requires_inward_direction"
    elif abs(far_mm) > repeat_mm:
        reason = ("cheekward_center_and_slope_conflict_if_far_held" if slope_only < -repeat_mm else
                  "cheekward_far_recovery_requires_unverified_transition")
    elif slope_only <= repeat_mm:
        reason = "cheekward_no_resolvable_local_outward_center"
    else:
        reason = "cheekward_supported_center_recovery_with_far_within_repeatability"
    supported = reason == "cheekward_supported_center_recovery_with_far_within_repeatability"
    return {**result, "reason": reason, "supports_outward_center_trial_assessment": supported,
            "outward_center_gap_for_assessment_mm": from_endpoints if supported else None}
