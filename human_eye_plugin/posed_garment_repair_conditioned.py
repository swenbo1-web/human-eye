"""Author one bounded, zero-extrapolated dose curve on native subframes."""

from bisect import bisect_left
from math import ceil, floor, isfinite, isclose


BASE_DIVISIONS = 64
TRANSITION_PASSES = 4
FINE_DIVISIONS = 1024


def transition_probes(samples):
    """Refine both contact boundaries by the same rule on a distinct grid."""
    rows = []
    for left, right in zip(samples, samples[1:]):
        left_contact = bool(left["inspection"]["crossing_pairs"])
        right_contact = bool(right["inspection"]["crossing_pairs"])
        if left_contact == right_contact:
            continue
        lo = floor(left["frame"] * FINE_DIVISIONS) + 1
        hi = ceil(right["frame"] * FINE_DIVISIONS) - 1
        first, last = lo + 1 - lo % 2, hi - 1 + hi % 2
        if first <= last:
            wanted = (left["frame"] + right["frame"]) * FINE_DIVISIONS * .5
            lower = 2 * floor((wanted - 1.) * .5) + 1
            eligible = [max(first, min(last, tick)) for tick in (lower, lower + 2)]
            rows.append(min(eligible, key=lambda tick: (abs(tick - wanted), tick)) / FINE_DIVISIONS)
    return rows


def profile(samples, frame_weight_bounds, reserved):
    """Use only weights supported by the actual posed contacts."""
    knots = []
    for row in samples:
        frame = row["frame"]
        low, high = frame_weight_bounds[frame]
        if not isfinite(low) or not isfinite(high) or not 0. <= low <= high <= 1.:
            raise ValueError("cloth_conditioned_dose_bounds_conflict")
        collision = row["inspection"]["crossing_pairs"]
        if not collision and (low or high) or collision and low <= 0.:
            raise ValueError("cloth_conditioned_dose_does_not_match_contact")
        knots.append((frame, low))
    if len(knots) < 2 or knots[0][1] != 0. or knots[-1][1] != 0.:
        raise ValueError("cloth_conditioned_dose_boundary_incomplete")
    if any(weight_at(knots, frame) != 0. for frame in reserved):
        raise ValueError("cloth_conditioned_dose_overlaps_reserved_pose")
    return knots


def weight_at(knots, frame):
    i = bisect_left(knots, (frame, -1.))
    if i < len(knots) and frame == knots[i][0]:
        return knots[i][1]
    if i in (0, len(knots)):
        return 0.
    left, a = knots[i - 1]
    right, b = knots[i]
    return a + (b - a) * ((frame - left) / (right - left))


def author_curve(curve, knots, *, scale=FINE_DIVISIONS):
    """Remove Blender's default curve, then explicitly allocate all subframes."""
    if (len(knots) < 2 or knots[0][1] or knots[-1][1]
            or any(a[0] >= b[0] for a, b in zip(knots, knots[1:]))):
        raise ValueError("cloth_driver_requires_ordered_zero_boundaries")
    origin = knots[0][0]
    curve.driver.type = "SCRIPTED"
    curve.driver.expression = f"(frame - {origin!r}) * {scale}"
    for modifier in list(curve.modifiers):
        curve.modifiers.remove(modifier)
    curve.keyframe_points.clear()
    curve.extrapolation = "CONSTANT"
    for frame, weight in knots:
        point = curve.keyframe_points.insert((frame - origin) * scale, weight, options={"FAST"})
        point.interpolation = "LINEAR"
    curve.update()
    return verify_curve(curve, knots, scale=scale)


def verify_curve(curve, knots, *, scale=FINE_DIVISIONS):
    origin = knots[0][0]
    actual = [tuple(point.co) for point in curve.keyframe_points]
    expected = [((frame - origin) * scale, weight) for frame, weight in knots]
    if (len(actual) != len(expected) or curve.modifiers or curve.extrapolation != "CONSTANT"
            or curve.driver.expression != f"(frame - {origin!r}) * {scale}"
            or any(p.interpolation != "LINEAR" for p in curve.keyframe_points)
            or any(x != target_x or not isclose(y, target_y, abs_tol=1e-7, rel_tol=0.)
                   for (x, y), (target_x, target_y) in zip(actual, expected))):
        raise ValueError("cloth_driver_subframe_readback_unverified")
    return {"origin_frame": origin, "driver_scale": scale, "points": actual,
            "interpolation": "LINEAR", "extrapolation": "CONSTANT", "modifiers": 0}
