"""Resolve contact boundaries on the scene's observable native time lattice."""

from math import ceil, log2

import numpy as np


CONTACT = "certified_crossing"
REFUSAL = "unknown"
BOUNDARY_NEIGHBORS = 3
APPROACH_EXPONENTS = range(1, 11)
MAX_SEARCH_STEPS = 24


def tick(frame):
    value = np.float32(frame)
    if float(value) != frame or not 1. <= value <= 100_000.:
        raise ValueError("cloth_transition_frame_not_exact_on_supported_lattice")
    return int(value.view(np.uint32))


def frame_at(index):
    return float(np.uint32(index).view(np.float32))


def _boundary(left, right, evaluate, *, ascending):
    for _ in range(MAX_SEARCH_STEPS):
        if right - left == 1:
            return (left, right)
        middle = (left + right) // 2
        state = evaluate(middle)
        crossed = state == CONTACT
        if crossed == ascending:
            right = middle
        else:
            left = middle
    raise ValueError("cloth_transition_adjacent_tick_search_budget")


def bracket_rows(source_frames, evaluate):
    """Find, then resample, both sides of one observed crossing episode."""
    indices = [tick(frame) for frame in source_frames]
    positive = [i for i, index in enumerate(indices) if evaluate(index) == CONTACT]
    if not positive:
        raise ValueError("cloth_transition_no_certified_crossing")
    first, last = positive[0], positive[-1]
    if first == 0 or last == len(indices) - 1 or positive != list(range(first, last + 1)):
        raise ValueError("cloth_transition_no_bounded_single_episode")
    enter = _boundary(indices[first - 1], indices[first], evaluate, ascending=True)
    exit_ = _boundary(indices[last], indices[last + 1], evaluate, ascending=False)
    # All immediate native neighbors are checked on both ends. Geometrically
    # spaced probes inside the episode retain coverage as the dose approaches zero.
    for center, sign in ((enter[1], 1), (exit_[0], -1)):
        close = range(center - BOUNDARY_NEIGHBORS, center + BOUNDARY_NEIGHBORS + 1)
        approach = (center + sign * 2**power for power in APPROACH_EXPONENTS)
        for index in sorted(set(close).union(approach)):
            if indices[0] <= index <= indices[-1]:
                evaluate(index)
    return {"entry": [frame_at(i) for i in enter], "exit": [frame_at(i) for i in exit_],
            "lattice": "binary32_scene_frame", "continuous_between_sampled_poses": False}


def curve_scale(knots):
    """Space adjacent authored subframes without losing their binary32 times."""
    gap = min(b[0] - a[0] for a, b in zip(knots, knots[1:]))
    if gap <= 0.:
        raise ValueError("cloth_transition_knots_out_of_order")
    scale = 2 ** max(10, ceil(-log2(gap)))
    origin = knots[0][0]
    x = [(frame - origin) * scale for frame, _ in knots]
    if max(x) > 2**24 or any(float(np.float32(value)) != value for value in x):
        raise ValueError("cloth_transition_curve_lattice_unrepresentable")
    return scale


def world_sample(local, matrix, metres):
    points = np.asarray(local, dtype=np.float32)
    lo = np.nextafter(points, np.float32(-np.inf)).astype(np.float64)
    hi = np.nextafter(points, np.float32(np.inf)).astype(np.float64)
    center = points.astype(np.float64)
    half_cell = np.maximum(center - lo, hi - center) * .5
    linear = matrix[:3, :3]
    return ((center @ linear.T + matrix[:3, 3]) * metres, (half_cell @ abs(linear).T) * metres)


def _motion_pair(left, right, fps):
    seconds = (right["frame"] - left["frame"]) / fps
    def difference(state):
        return np.asarray(right[f"{state}_m"]) - np.asarray(left[f"{state}_m"])

    old, new = difference("before"), difference("after")
    uncertainty = sum((np.asarray(row[f"{state}_cell_m"]) for row in (left, right)
                       for state in ("before", "after")))
    limit = np.linalg.norm(uncertainty, axis=1) / seconds
    baseline = np.linalg.norm(old, axis=1) / seconds
    preview = np.linalg.norm(new, axis=1) / seconds
    increase = preview - baseline
    return {"frames": [left["frame"], right["frame"]], "dt_seconds": seconds,
            "before_max_step_mm": float(np.linalg.norm(old, axis=1).max()) * 1000.,
            "after_max_step_mm": float(np.linalg.norm(new, axis=1).max()) * 1000.,
            "before_speed_m_s": baseline.tolist(), "after_speed_m_s": preview.tolist(),
            "speed_increase_m_s": increase.tolist(), "readback_rounding_bound_m_s": limit.tolist(),
            "observable_speed_increase": bool(np.any(increase > limit))}


def native_motion(rows, bracket, fps):
    result = {}
    for name, pair in bracket.items():
        if name not in ("entry", "exit"):
            continue
        low, high = tick(pair[0]) - BOUNDARY_NEIGHBORS + 1, tick(pair[1]) + BOUNDARY_NEIGHBORS - 1
        local = [row for row in rows if low <= tick(row["frame"]) <= high]
        if len(local) != high - low + 1:
            raise ValueError("cloth_transition_adjacent_motion_samples_incomplete")
        measured = [_motion_pair(a, b, fps) for a, b in zip(local, local[1:])]
        for prior, row in zip(measured, measured[1:]):
            for state in ("before", "after"):
                a = np.asarray(prior[f"{state}_speed_m_s"])
                b = np.asarray(row[f"{state}_speed_m_s"])
                row[f"{state}_speed_change_m_s"] = (b - a).tolist()
        result[name] = {"pairs": measured, "observable_speed_increase": any(
            row["observable_speed_increase"] for row in measured)}
    return result
