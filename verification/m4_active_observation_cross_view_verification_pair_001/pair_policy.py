"""Choose at most one cross-view recess pair from pre-verification depth centers."""

from itertools import combinations
from math import dist, isclose, isfinite
from numbers import Integral
from time import perf_counter_ns

import numpy as np


MAX_TRIALS = 48
NOMINATIONS_PER_VIEW = 18
HEIGHT_PIXELS = 288
MAX_NOMINATIONS = 8 * NOMINATIONS_PER_VIEW


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def integer(number):
    return isinstance(number, Integral) and not isinstance(number, bool)


def compact_rows(rank, items, ordinals):
    """Describe live occurrences using only input metadata that precedes verification."""
    rows = []
    for item in items:
        yaw, row, col = (item[name] for name in ("yaw", "row", "column"))
        require(all(map(integer, (yaw, row, col))), "invalid integer nomination address")
        source = rank._nomination_source(item)
        rows.append({"candidate_ordinal": ordinals[id(item)],
                     "key": [int(yaw), item["kind"], int(row), int(col), source],
                     "source": source, "forced_precap": bool(item.get(rank._PRECAP_TRIAL)),
                     "center_rc": [int(row), int(col)]})
    return rows


def _center(meta, cameras, depths, step):
    yaw, _, row, col, _ = meta["key"]
    projection = {"address": [yaw, row, col]}
    view, grid = cameras.get(yaw), depths.get(yaw)
    if (view is None or view.yaw != yaw or view.step != step or grid is None
            or grid.shape != (view.height, view.width)):
        return {**projection, "status": "registered_camera_or_depth_unavailable"}
    if not (0 <= row < view.height and 0 <= col < view.width):
        return {**projection, "status": "outside_registered_grid"}
    depth = float(grid[row, col])
    if not isfinite(depth) or depth <= 0:
        return {**projection, "status": "center_depth_not_finite_positive"}
    origin, direction = view.ray(row, col)
    point = np.asarray(origin) + depth * np.asarray(direction)
    if point.shape != (3,) or not np.isfinite(point).all():
        return {**projection, "status": "center_projection_not_finite"}
    return {**projection, "status": "center_located", "depth_world_m": depth,
            "xyz_world": point.tolist(), "direction_mod180": yaw % 180}


def _ranked_pairs(available, centers, scheduled, distances, scores, radius):
    covered = {i: any(distances[i][j] <= radius for j in scheduled) for i in available}
    results = []
    for first, second in combinations(available, 2):
        distance = distances[first][second]
        if centers[first]["direction_mod180"] == centers[second]["direction_mod180"] or distance > radius:
            continue
        intersection = {point["direction_mod180"] for i, point in centers.items()
                        if distances[first][i] <= radius and distances[second][i] <= radius}
        results.append({"candidate_ordinals": [first, second],
                        "covered_endpoint_count": int(covered[first]) + int(covered[second]),
                        "covered_endpoints": [covered[first], covered[second]],
                        "intersection_directions_mod180": sorted(intersection),
                        "intersection_direction_count": len(intersection),
                        "lower_original_score": min(scores[first], scores[second]),
                        "center_distance_world_m": distance})
    results.sort(key=lambda row: (row["covered_endpoint_count"], -row["intersection_direction_count"],
                                  -row["lower_original_score"], row["center_distance_world_m"],
                                  row["candidate_ordinals"]))
    return results


def _remove_ordinary_recesses(scheduled_order, eligible, centers, distances):
    """Remove from the old queue sequentially; the elected pair is outside both searches."""
    remaining = dict(scheduled_order)
    removed = []
    for _ in range(2):
        options = []
        for candidate in eligible:
            if candidate not in remaining:
                continue
            peers = [(distances[candidate][other], remaining[other], other) for other in remaining
                     if other in centers and centers[other]["direction_mod180"] != centers[candidate]["direction_mod180"]]
            nearest = min(peers, default=None)
            options.append({"candidate_ordinal": candidate, "trial_ordinal": remaining[candidate],
                            "nearest_distance_world_m": nearest[0] if nearest is not None else None,
                            "nearest_candidate_ordinal": nearest[2] if nearest is not None else None,
                            "nearest_trial_ordinal": nearest[1] if nearest is not None else None})
        options.sort(key=lambda row: (row["nearest_distance_world_m"] is None,
                                      row["nearest_distance_world_m"], -row["trial_ordinal"]))
        victim = options[0]
        removed.append({**victim, "options_in_order": options})
        del remaining[victim["candidate_ordinal"]]
    return removed


def rank_pairs(rank, schedule, candidates, cameras, depths, height):
    """Return the unchanged queue or replace two original ordinary-recess occurrences."""
    started = perf_counter_ns()
    ordinals = {id(item): i for i, item in enumerate(candidates, 1)}
    require(len(candidates) == len(ordinals) <= MAX_NOMINATIONS,
            "capped nomination roster does not bind its occurrence order")
    require(len({id(item) for item in schedule}) == len(schedule) <= MAX_TRIALS
            and all(id(item) in ordinals for item in schedule),
            "verification schedule does not bind unique capped occurrences")
    meta = compact_rows(rank, candidates, ordinals)
    per_view = {yaw: sum(row["key"][0] == yaw for row in meta) for yaw in rank.ANGLES}
    require(sum(per_view.values()) == len(meta) and max(per_view.values(), default=0) <= NOMINATIONS_PER_VIEW,
            "capped nomination roster exceeds the installed per-view bounds")
    old = {ordinals[id(item)]: i for i, item in enumerate(schedule, 1)}
    audit = {"status": None, "scheduled_count": len(schedule), "capped_count": len(meta), "per_view": per_view,
             "centers": [], "ranked_pairs": [], "selected_pair": None, "removed": [], "insertions": [],
             "ranking_native_verification_rays": 0, "registered_depth_reads": 0, "world_distance_pairs": 0,
             "pair_order": ["covered_endpoint_count_ascending", "intersection_direction_count_descending",
                            "lower_original_score_descending", "center_distance_ascending",
                            "capped_occurrence_ordinals_ascending"]}

    def done(status, result=schedule):
        audit.update(status=status, elapsed_ns=perf_counter_ns() - started)
        return result, audit

    if len(schedule) != MAX_TRIALS:
        return done("installed_schedule_not_full")
    registered_steps = {view.step for yaw, view in cameras.items() if view.yaw == yaw and yaw in per_view}
    if len(registered_steps) != 1:
        return done("registered_subject_scale_unavailable")
    step, = registered_steps
    subject_height = HEIGHT_PIXELS * step
    if (not isfinite(subject_height) or subject_height <= 0 or not isfinite(height)
            or not isclose(height, subject_height, rel_tol=2e-15, abs_tol=0.0)):
        return done("registered_subject_scale_unavailable")
    radius = 1.7 * 0.055 * subject_height
    audit.update(subject_height_m=subject_height, registered_step_m=step, radius_m=radius)

    recess = rank._KINDS[1]
    centers, scores, available, removable = {}, {}, [], []
    scheduled_keys = {tuple(meta[i - 1]["key"]) for i in old}
    available_keys = set()
    for row, item in zip(meta, candidates, strict=True):
        if row["key"][1] != recess:
            continue
        i = row["candidate_ordinal"]
        projection = _center(row, cameras, depths, step)
        if projection["status"] not in ("outside_registered_grid", "registered_camera_or_depth_unavailable"):
            audit["registered_depth_reads"] += 1
        recorded = {**row, "trial_ordinal": old.get(i), "projection": projection}
        audit["centers"].append(recorded)
        if projection["status"] != "center_located":
            recorded["pool_status"] = "unusable_original_center"
            continue
        centers[i] = projection
        if row["source"] != rank._ORDINARY or row["forced_precap"]:
            recorded["pool_status"] = "contributes_center_only_protected_source_or_precap"
            continue
        if i in old:
            removable.append(i)
            recorded["pool_status"] = "old_ordinary_recess_eligible_for_removal"
            continue
        key = tuple(row["key"])
        if key in scheduled_keys or key in available_keys:
            recorded["pool_status"] = "duplicate_nomination_key"
            continue
        score = float(item["score"])
        if not isfinite(score):
            recorded["pool_status"] = "unusable_original_score"
            continue
        available_keys.add(key)
        available.append(i)
        scores[i] = score
        recorded.update(pool_status="unscheduled_ordinary_recess", original_score=score)

    distances = {i: {i: 0.0} for i in centers}
    for i, j in combinations(centers, 2):
        distance = dist(centers[i]["xyz_world"], centers[j]["xyz_world"])
        if not isfinite(distance):
            return done("nonfinite_registered_center_distance")
        distances[i][j] = distances[j][i] = distance
        audit["world_distance_pairs"] += 1
    pairs = _ranked_pairs(available, centers, [i for i in old if i in centers], distances, scores, radius)
    audit["ranked_pairs"] = pairs
    if not pairs:
        return done("no_eligible_unscheduled_pair")
    if len(removable) < 2:
        return done("fewer_than_two_removable_original_recesses")

    removed = _remove_ordinary_recesses(old, removable, centers, distances)
    audit["selected_pair"] = pairs[0]
    audit["removed"] = removed
    slots = sorted(row["trial_ordinal"] for row in removed)
    new = list(schedule)
    for slot, i in zip(slots, pairs[0]["candidate_ordinals"], strict=True):
        new[slot - 1] = candidates[i - 1]
        audit["insertions"].append({"trial_ordinal": slot, "candidate_ordinal": i})
    return done("pair_replaced", new)
