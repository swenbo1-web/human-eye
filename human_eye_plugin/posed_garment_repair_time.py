"""Bound one reversible stroke to observed transverse-crossing episodes."""

from bisect import bisect_left
from itertools import groupby
from math import ceil, floor, isfinite

from .posed_garment_repair_solve import _complete


_TRANSITION_GRID = 256
TRANSITION_REFINEMENT_PASSES = 4


def _observations(samples):
    observations = []
    previous = float("-inf")
    for sample in samples:
        frame = float(sample["frame"])
        if not isfinite(frame) or frame <= previous:
            raise ValueError("cloth_pose_frames_unordered")
        if not _complete(sample):
            raise ValueError("cloth_temporal_contact_coverage_incomplete")
        observations.append((frame, bool(sample["inspection"]["crossing_pairs"])))
        previous = frame
    return observations


def transition_probes(samples):
    """Pick at most one odd-grid probe in each observed transition bracket.

    A caller can reevaluate the brackets for up to four passes. Odd ticks
    stay distinct from all coarser 1/128 grid samples.
    """
    observations = _observations(samples)
    probes = []
    for (left, crosses_left), (right, crosses_right) in zip(observations, observations[1:]):
        if crosses_left == crosses_right:
            continue
        first = floor(left * _TRANSITION_GRID) + 1
        last = ceil(right * _TRANSITION_GRID) - 1
        first += 1 - first % 2
        last -= 1 - last % 2
        if first <= last:
            target = (left + right) * _TRANSITION_GRID / 2.
            lower = 2 * floor((target - 1.) / 2.) + 1
            options = [max(first, min(last, item)) for item in (lower, lower + 2)]
            tick = min(options, key=lambda item: (abs(item - target), item))
            probes.append(tick / _TRANSITION_GRID)
    return probes


def support(samples):
    """Return a smooth scalar support bounded by complete native observations."""
    try:
        observations = _observations(samples)
        if not observations:
            raise ValueError("cloth_temporal_observations_empty")
        if observations[0][1] or observations[-1][1]:
            raise ValueError("cloth_crossing_reaches_observation_boundary")
        windows = []
        knots = {}
        groups = groupby(enumerate(observations), key=lambda item: item[1][1])
        for crosses, group in groups:
            if not crosses:
                continue
            indices = [index for index, _ in group]
            first, last = indices[0], indices[-1]
            start, end = observations[first - 1][0], observations[last + 1][0]
            entry, exit = observations[first][0], observations[last][0]
            windows.append({"start_clear": start, "first_crossing": entry,
                            "last_crossing": exit, "end_clear": end})
            knots.update({start: 0., entry: 1., exit: 1., end: 0.})
        if not knots:
            return {"status": "unchanged", "reason": "no_certified_crossing", "windows": [], "knots": []}
        return {"status": "ready", "windows": windows, "knots": sorted(knots.items()),
                "interpolation": "cubic_smoothstep", "between_observations_certified": False}
    except ValueError as exc:
        return {"status": "unknown", "reason": str(exc), "windows": [], "knots": []}


def weight_at(knots, frame):
    """Evaluate the continuous, zero-extrapolated support in scene frames."""
    if not isfinite(frame):
        raise ValueError("cloth_temporal_frame_unverified")
    insertion = bisect_left(knots, (frame, float("-inf")))
    if insertion < len(knots) and knots[insertion][0] == frame:
        return knots[insertion][1]
    if insertion in (0, len(knots)):
        return 0.
    left, a = knots[insertion - 1]
    right, b = knots[insertion]
    fraction = (frame - left) / (right - left)
    return a + (b - a) * fraction * fraction * (3. - 2. * fraction)


def bezier_points(knots):
    """Free horizontal handles giving smoothstep and linear time on each span."""
    points = []
    for index, (frame, value) in enumerate(knots):
        previous = knots[index - 1][0] if index else frame
        following = knots[index + 1][0] if index + 1 < len(knots) else frame
        points.append({"co": (frame, value), "handle_left": (frame - (frame - previous) / 3., value),
                       "handle_right": (frame + (following - frame) / 3., value)})
    return points
