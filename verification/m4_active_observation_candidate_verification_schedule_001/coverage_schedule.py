"""Select the fixed-prefix 48-trial queue from prospective registered depth centres."""

from collections import Counter
from math import isclose, isfinite
from numbers import Integral, Real
from time import perf_counter_ns

import numpy as np


TRIAL_CAP = 48
FIXED_PREFIX = 32
PER_VIEW_CAP = 18
GRID_HEIGHT = 288
SIGMA_HEIGHT_DIVISOR = 16
TIE_TOLERANCE = 1e-12


def _integer(value):
    return isinstance(value, Integral) and not isinstance(value, (bool, np.bool_))


def _finite_real(value):
    return isinstance(value, Real) and not isinstance(value, (bool, np.bool_)) and isfinite(value)


def _roster(angles, cameras, depths, expected_height):
    if len(angles) != 8 or len(set(angles)) != 8 or set(cameras) != set(depths) or set(cameras) != set(angles):
        return None
    steps = set()
    for yaw in angles:
        view, grid = cameras[yaw], depths[yaw]
        if (view.yaw != yaw or not _integer(view.height) or not _integer(view.width)
                or view.height <= 0 or view.width <= 0 or not _finite_real(view.step) or view.step <= 0
                or not isinstance(grid, np.ndarray) or grid.shape != (view.height, view.width)
                or grid.dtype.kind not in "fiu"):
            return None
        steps.add(float(view.step))
    if len(steps) != 1:
        return None
    step, = steps
    height = GRID_HEIGHT * step
    if (not isfinite(height) or height <= 0 or not _finite_real(expected_height)
            or not isclose(expected_height, height, rel_tol=2e-15, abs_tol=0.0)):
        return None
    return step, height


def _center(item, ordinal, cameras, depths):
    yaw, kind, row, column = (item[key] for key in ("yaw", "kind", "row", "column"))
    note = {"candidate_ordinal": ordinal, "kind": kind if isinstance(kind, str) else None,
            "address": [int(v) if _integer(v) else None for v in (yaw, row, column)],
            "depth_read": False, "status": "invalid_original_nomination_address"}
    if (not all(_integer(v) for v in (yaw, row, column)) or not isinstance(kind, str) or not kind
            or yaw not in cameras):
        return note
    view = cameras[yaw]
    if not (0 <= row < view.height and 0 <= column < view.width):
        return note
    value = float(depths[yaw][row, column])
    note.update(depth_read=True, status="original_center_depth_not_finite_positive")
    if not isfinite(value) or value <= 0:
        return note
    origin, direction = (np.asarray(vec, dtype=np.float64) for vec in view.ray(row, column))
    if (origin.shape != (3,) or direction.shape != (3,)
            or not np.isfinite(origin).all() or not np.isfinite(direction).all()
            or not isclose(float(np.linalg.norm(direction)), 1., rel_tol=1e-12, abs_tol=1e-12)):
        return {**note, "status": "invalid_original_registered_ray"}
    with np.errstate(over="ignore", invalid="ignore"):
        point = origin + value * direction
    if not np.isfinite(point).all():
        return {**note, "status": "nonfinite_original_center_world_point"}
    return {**note, "status": "bound_original_center", "depth_world_m": value, "xyz_world": point.tolist()}


def _same_kind_kernel(centers, sigma):
    n = len(centers)
    points = np.asarray([row["xyz_world"] for row in centers], dtype=np.float64)
    kinds = [row["kind"] for row in centers]
    kernel = np.zeros((n, n), dtype=np.float64)
    for kind in dict.fromkeys(kinds):
        indices = [i for i, label in enumerate(kinds) if label == kind]
        coords = points[indices]
        with np.errstate(over="ignore", invalid="ignore", under="ignore"):
            vector = (coords[:, None, :] - coords[None, :, :]) / sigma
            distance_squared = np.sum(vector * vector, axis=-1)
            if not np.isfinite(distance_squared).all():
                return None
            kernel[np.ix_(indices, indices)] = np.exp(-.5 * distance_squared)
    return kernel


def _choose(kernel, weights, old, locks):
    """Use all capped demands and update the coverage vector once per free slot."""
    planned = list(old)
    positions = [i for i in range(TRIAL_CAP) if i not in locks]
    used = {old[i] for i in locks}
    covered = np.max(kernel[sorted(used)], axis=0)
    history = []
    for pos in positions:
        free = np.array([i for i in range(len(weights)) if i not in used], dtype=np.intp)
        improvement = np.maximum(kernel[free] - covered, 0.)
        margins = np.sum(improvement * weights, axis=1, dtype=np.float64)
        top = float(np.max(margins))
        tied = free[top - margins <= TIE_TOLERANCE].tolist()
        chosen = old[pos] if old[pos] in tied else tied[0]
        margin = float(margins[np.searchsorted(free, chosen)])
        planned[pos] = chosen
        used.add(chosen)
        np.maximum(covered, kernel[chosen], out=covered)
        history.append({"trial_ordinal": pos + 1, "original_candidate_ordinal": old[pos] + 1,
                        "selected_candidate_ordinal": chosen + 1, "selected_marginal": margin,
                        "maximum_marginal": top, "tie_candidate_ordinals": [i + 1 for i in tied],
                        "original_occupant_preferred": chosen == old[pos],
                        "unassigned_candidate_marginals": [[int(i) + 1, float(m)]
                                                           for i, m in zip(free, margins, strict=True)]})
    return planned, history


def rank_coverage(rank, schedule, candidates, cameras, depths, height):
    """Return an exact old queue or one scheduler pass with every protected position bound."""
    started = perf_counter_ns()
    evidence = {"status": None, "scheduled_count": len(schedule), "capped_count": len(candidates), "centers": [],
                "rounds": [], "locked": [], "registered_depth_reads": 0, "ranking_native_verification_rays": 0,
                "original_ordinals": [], "actual_ordinals": [], "changed_slots": [], "changed_order": False,
                "changed_membership": False, "shared_occurrence_relative_order_changed": False,
                "displaced_candidate_ordinals": [], "admitted_candidate_ordinals": []}

    def done(status, queue=schedule):
        evidence.update(status=status, elapsed_ns=perf_counter_ns() - started)
        return queue, evidence

    occurrence_by_id = {id(item): i for i, item in enumerate(candidates)}
    old = [occurrence_by_id.get(id(item)) for item in schedule]
    if (len(occurrence_by_id) != len(candidates) or len(set(old)) != len(schedule) or None in old
            or len(schedule) > TRIAL_CAP):
        return done("original_occurrence_order_unbound")
    evidence["original_ordinals"] = evidence["actual_ordinals"] = [i + 1 for i in old]
    if len(schedule) != TRIAL_CAP or len(candidates) <= TRIAL_CAP:
        return done("installed_schedule_not_saturated")
    try:
        angles = tuple(rank.ANGLES)
        occurrence_counts = Counter(item["yaw"] for item in candidates)
        if (len(candidates) > len(angles) * PER_VIEW_CAP or set(occurrence_counts) - set(angles)
                or max(occurrence_counts.values(), default=0) > PER_VIEW_CAP):
            return done("installed_capped_capacity_unbound")
        known = _roster(angles, cameras, depths, height)
    except (TypeError, ValueError, IndexError, KeyError, AttributeError):
        return done("registered_camera_roster_or_scale_unbound")
    if known is None:
        return done("registered_camera_roster_or_scale_unbound")
    step, subject_height = known
    sigma = subject_height / SIGMA_HEIGHT_DIVISOR
    evidence.update(registered_step_m=step, subject_height_m=subject_height,
                    kernel_sigma_m=sigma, tie_abs_tolerance=TIE_TOLERANCE)
    if not isfinite(sigma) or sigma <= 0:
        return done("registered_camera_roster_or_scale_unbound")

    try:
        precap = rank._PRECAP_TRIAL
        locked = {slot for slot, index in enumerate(old) if slot < FIXED_PREFIX or bool(candidates[index].get(precap))}
        evidence["locked"] = [{"trial_ordinal": slot + 1, "candidate_ordinal": index + 1,
                               "fixed_prefix": slot < FIXED_PREFIX,
                               "forced_precap": bool(candidates[index].get(precap))}
                              for slot, index in enumerate(old) if slot in locked]
        for ordinal, item in enumerate(candidates, 1):
            row = _center(item, ordinal, cameras, depths)
            evidence["centers"].append(row)
            evidence["registered_depth_reads"] += int(row["depth_read"])
    except (TypeError, ValueError, OverflowError, IndexError, KeyError, AttributeError):
        return done("original_registered_center_unbound")
    if any(row["status"] != "bound_original_center" for row in evidence["centers"]):
        return done("original_registered_center_unbound")

    cells = [(row["address"][0], row["kind"]) for row in evidence["centers"]]
    cell_counts = Counter(cells)
    weights = np.array([1. / cell_counts[cell] for cell in cells], dtype=np.float64)
    for row, cell, weight in zip(evidence["centers"], cells, weights, strict=True):
        row["same_view_and_kind_count"] = cell_counts[cell]
        row["demand_weight"] = float(weight)
    kernel = _same_kind_kernel(evidence["centers"], sigma)
    if kernel is None:
        return done("same_kind_world_distance_unbound")
    planned, evidence["rounds"] = _choose(kernel, weights, old, locked)
    old_set, next_set = set(old), set(planned)
    evidence.update(actual_ordinals=[i + 1 for i in planned], changed_order=planned != old,
                    changed_membership=next_set != old_set,
                    shared_occurrence_relative_order_changed=(
                        [i for i in old if i in next_set] != [i for i in planned if i in old_set]),
                    changed_slots=[position for position, (a, b) in enumerate(zip(old, planned, strict=True), 1) if a != b],
                    displaced_candidate_ordinals=[i + 1 for i in old if i not in next_set],
                    admitted_candidate_ordinals=[i + 1 for i in planned if i not in old_set])
    return (done("coverage_reordered", [candidates[index] for index in planned])
            if planned != old else done("coverage_identical"))
