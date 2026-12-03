"""Offline local review proposals from bounded annular depth support.

Inputs describe one currently visible subject and its own registered grid.
Depth-based prediction only schedules a proposal. The installed full-scene
verification and same-source path predicates decide whether it may be shown.
"""
from collections import Counter
from contextlib import contextmanager
from math import sqrt
from time import perf_counter_ns

import numpy as np


KIND = "local_surface_residual"
RADII = (6, 12)
MIN_ALIGNMENT = 0.32
MIN_RESIDUAL_PITCH = 0.50
MIN_DIRECTION_SUPPORT = 3
MAX_VIEW_NOMINATIONS = 2
MAX_RESIDUAL_TRIALS = 8
MAX_SEEDS_PER_VIEW = 512
MAX_GRID_CELLS = 8 * 304 * 768
MAX_WORK_CELLS = 500_000_000
MAX_LOCAL_POINTS = 11
DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))
NEIGHBORS = tuple((dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0))


def _result_is_residual(row):
    return row.get("kind") == KIND


def _proposal_key(row):
    return [row["yaw"], row["kind"], row["row"], row["column"]]


def _window(array, margin, dy, dx):
    height, width = array.shape
    return array[margin + dy:height - margin + dy, margin + dx:width - margin + dx]


def _axis_prediction(depth, valid, margin, dy, dx, radius, pitch, work):
    baseline = _window(depth, margin, 0, 0)
    continuous = _window(valid, margin, 0, 0).copy()
    # Disallow a step sharper than the accepted facing envelope along the
    # chord. A full chord must be supported, including between annulus rings.
    step_limit = pitch * sqrt((1 / MIN_ALIGNMENT ** 2 - 1) * (dy * dy + dx * dx))
    for direction in (-1, 1):
        prev = baseline
        for distance in range(1, 2 * radius + 1):
            y, x = direction * distance * dy, direction * distance * dx
            following = _window(depth, margin, y, x)
            continuous &= _window(valid, margin, y, x)
            continuous &= abs(following - prev) <= step_limit
            prev = following
    inner = radius * dy, radius * dx
    outer = 2 * inner[0], 2 * inner[1]
    pair_inner = (_window(depth, margin, *inner) + _window(depth, margin, -inner[0], -inner[1])) / 2
    pair_outer = (_window(depth, margin, *outer) + _window(depth, margin, -outer[0], -outer[1])) / 2
    # Symmetric sampling cancels the slope and the two rings cancel constant
    # curvature. Every accepted direction predicts its own center independently.
    prediction = (4 * pair_inner - pair_outer) / 3
    work["chord_edge_tests"] += continuous.size * (4 * radius)
    work["direction_predictions"] += continuous.size
    return np.where(continuous, prediction, np.inf)


def _residual_map(depth, alignment, pitch, work, checkpoint):
    shape = depth.shape
    finite = np.isfinite(depth) & (depth > 0)
    valid = finite & np.isfinite(alignment) & (alignment >= MIN_ALIGNMENT)
    clean = np.where(finite, depth, 0.0)
    strength = np.zeros(shape, dtype=np.float64)
    supporting = np.zeros(shape, dtype=np.uint8)
    scales = np.zeros(shape, dtype=np.uint8)
    margin = RADII[-1] * 2
    if min(shape) <= 2 * margin:
        work["grid_too_small_for_outer_ring"] += 1
        return strength, supporting, scales
    baseline = _window(clean, margin, 0, 0)
    min_residual = MIN_RESIDUAL_PITCH * pitch
    for radius in RADII:
        checkpoint()
        predictions = np.stack([
            _axis_prediction(clean, valid, margin, dy, dx, round(radius / sqrt(dy*dy+dx*dx)), pitch, work)
            for dy, dx in DIRECTIONS
        ])
        count = np.count_nonzero(np.isfinite(predictions), axis=0)
        ordered = np.sort(predictions, axis=0)
        median = np.full(baseline.shape, np.inf, dtype=np.float64)
        three, four = count == 3, count == 4
        median[three] = ordered[1, three]
        median[four] = .5 * (ordered[1, four] + ordered[2, four])
        has_support = count >= MIN_DIRECTION_SUPPORT
        residual = np.subtract(baseline, median, out=np.zeros_like(baseline), where=has_support)
        tolerance = np.maximum(.35 * pitch, .28 * abs(residual))
        difference = np.subtract(predictions, np.where(has_support, median, 0.0))
        agreement = np.count_nonzero(abs(difference) <= tolerance, axis=0)
        active = has_support & (agreement >= MIN_DIRECTION_SUPPORT) & (abs(residual) >= min_residual)
        # Count depth/facing support separately from agreement and the signal gate.
        work["scale_centers"] += baseline.size
        work["unsupported_centers"] += np.count_nonzero(~has_support)
        work["disagreeing_centers"] += np.count_nonzero(has_support & (agreement < MIN_DIRECTION_SUPPORT))
        work["centers_over_residual_floor"] += np.count_nonzero(active)
        strength_core = _window(strength, margin, 0, 0)
        stronger = active & (abs(residual) > abs(strength_core))
        strength_core[stronger] = residual[stronger]
        _window(supporting, margin, 0, 0)[stronger] = agreement[stronger]
        _window(scales, margin, 0, 0)[stronger] = radius
        # Explicit NumPy working arrays are counted independently of wall time.
        # Twelve float grids is a conservative upper bound for transient ufunc
        # arithmetic, stack assembly, indexing, and sorted predictions here.
        work["scratch_array_upper_bytes"] = max(
            work["scratch_array_upper_bytes"],
            clean.nbytes + finite.nbytes + valid.nbytes + strength.nbytes + supporting.nbytes
            + scales.nbytes + 24 * baseline.nbytes,
        )
    return strength, supporting, scales


def _peak_footprint(values, row, col):
    peak = values[row, col]
    sign = np.sign(peak)
    low = .55 * abs(peak)
    radius = 4
    todo = [(int(row), int(col))]
    seen = set(todo)
    for y, x in todo:
        for dy, dx in NEIGHBORS:
            next_row, next_col = y + dy, x + dx
            point = (next_row, next_col)
            if (point not in seen and abs(row - next_row) <= radius and abs(col - next_col) <= radius
                    and sign * values[point] >= low):
                seen.add(point)
                todo.append(point)
    return todo


def propose_view(view, depth, alignment, height, work=None, *, checkpoint=None):
    """Return up to two current-surface suggestions for one registered view."""
    stats = work if work is not None else Counter()
    check = checkpoint or (lambda: None)
    if not np.isfinite(view.step) or view.step <= 0 or not np.isfinite(height) or height <= 0:
        raise ValueError("invalid_residual_registered_pitch")
    if depth.shape != (view.height, view.width) or alignment.shape != depth.shape:
        raise ValueError("residual_grid_registration_mismatch")
    if view.height > 304 or view.width > 768 or eval_bound(depth.shape) > MAX_WORK_CELLS:
        stats["grid_budget_refusals"] += 1
        return []
    residual, supporting, scales = _residual_map(depth, alignment, view.step, stats, check)
    coords = np.argwhere(residual != 0.0)
    stats["candidate_pixels"] += len(coords)
    if len(coords) == 0:
        return []
    strengths = abs(residual[coords[:, 0], coords[:, 1]])
    order = np.argsort(-strengths, kind="stable")[:MAX_SEEDS_PER_VIEW]
    proposals = []
    for sequence, index in enumerate(order):
        if sequence % 32 == 0:
            check()
        row, col = map(int, coords[index])
        if any(max(abs(item["row"]-row), abs(item["column"]-col)) <= 10 for item in proposals):
            continue
        stats["seeds_examined"] += 1
        members = _peak_footprint(residual, row, col)
        ys, xs = zip(*members)
        if len(members) < 6 or max(ys)-min(ys) < 2 or max(xs)-min(xs) < 2:
            stats["rejected_small_or_linear_peaks"] += 1
            continue
        depth_delta = float(residual[row, col])
        ranked = sorted(members, key=lambda address: (-abs(residual[address]), address))
        # Preserve the exact seed first, even when a tied neighboring pixel
        # appears earlier in row-major order.
        witness_pixels = [(row, col)] + [cell for cell in ranked if cell != (row, col)]
        proposals.append({
            "yaw": view.yaw, "kind": KIND, "row": row, "column": col,
            "score": abs(depth_delta) / height, "amount_world": abs(depth_delta),
            "extent_px": [min(ys), min(xs), max(ys) + 1, max(xs) + 1],
            "sign": "behind_annular_surface" if depth_delta > 0 else "in_front_of_annular_surface",
            "grid_samples": [list(cell) for cell in witness_pixels[:MAX_LOCAL_POINTS]],
            "support_pixels": len(members),
            "annular_support": {"inner_radius_pixels":int(scales[row, col]),
                                "independent_chord_axes":int(supporting[row, col]),
                                "signed_camera_depth_residual_world": depth_delta,
                                "is_first_layer_proof":False},
        })
        if len(proposals) == MAX_VIEW_NOMINATIONS:
            break
    stats["raw_proposals"] += len(proposals)
    return proposals


def eval_bound(shape):
    margin = 2 * RADII[-1]
    cells = max(0, shape[0] - 2 * margin) * max(0, shape[1] - 2 * margin)
    return cells * sum(4 * round(r / sqrt(dy*dy+dx*dx)) + 1
                       for r in RADII for dy, dx in DIRECTIONS)


def augment(rank, base_candidates, depths, alignments, cameras, height, *, diagnostics=None, checkpoint=None):
    """Add bounded proposals to the existing per-view roster before verification."""
    started = perf_counter_ns()
    audit = {} if diagnostics is None else diagnostics
    counts = Counter()
    budget = sum(eval_bound(depths[yaw].shape) for yaw in cameras)
    all_cells = sum(depths[yaw].size for yaw in cameras)
    new = []
    base = list(base_candidates)
    dropped = []
    raw = []
    if all_cells > MAX_GRID_CELLS or budget > MAX_WORK_CELLS:
        counts["scene_budget_refusals"] += 1
    else:
        added_by_yaw = {}
        for yaw, view in cameras.items():
            stats = Counter()
            proposals = propose_view(view, depths[yaw], alignments[yaw], height, stats, checkpoint=checkpoint)
            raw.extend(proposals)
            added_by_yaw[yaw] = proposals
            scratch = max(counts["scratch_array_upper_bytes"], stats.pop("scratch_array_upper_bytes", 0))
            counts.update(stats)
            counts["scratch_array_upper_bytes"] = scratch
        # Favor evicting ordinary proposals already below the global schedule.
        # Never remove a marked compact peak or the admitted stock recess.
        stock_ordinary = [p for p in base if not p.get(rank._PRECAP_TRIAL)]
        stock_scheduled = {id(p) for p in rank._quota(stock_ordinary, rank.MAX_VERIFICATION_TRIALS,
                                                     rank.LOCAL_PEAK_VERIFICATION_RESERVE)}
        for yaw in cameras:
            in_view = [p for p in base if p["yaw"] == yaw]
            choices = sorted((p for p in in_view if rank._nomination_source(p) != rank._LOCAL_PEAK
                              and not p.get(rank._PRECAP_TRIAL)),
                             key=lambda p: (id(p) in stock_scheduled, p["score"]))
            for proposal in added_by_yaw[yaw]:
                if len(in_view) == rank.MAX_RAW_REGIONS_PER_VIEW:
                    if not choices:
                        counts["skipped_to_preserve_protected_per_view_roster"] += 1
                        continue
                    victim = choices.pop(0)
                    in_view.remove(victim)
                    dropped.append(_proposal_key(victim))
                in_view.append(proposal)
            new.extend(in_view)
        base = sorted(new, key=rank._proposal_order)
    audit.update({
        "raw_residual_proposals": raw, "per_view_displacements": dropped,
        "roster_residuals": [_proposal_key(row) for row in base if _result_is_residual(row)],
        "residual_work": {k:int(v) for k,v in counts.items()},
        "max_estimated_grid_work_cells": MAX_WORK_CELLS, "registered_grid_cells": all_cells,
        "estimated_grid_work_cells": budget, "residual_elapsed_ns": perf_counter_ns() - started,
    })
    return base


@contextmanager
def research_queue(rank):
    """Use the installed verifier and merge, with one corroborated public reserve."""
    original_quota = rank._quota
    original_summary = rank._summarize
    original_public = rank._select_public
    audit = {"verification_admissions": [], "verification_displacements": [],
             "confirmed_residual_summaries": [], "public_residual_reserved": None}
    merged = []

    def quota(rows, maximum, reserve):
        added = [p for p in rows if _result_is_residual(p)]
        regular = [p for p in rows if not _result_is_residual(p)]
        stock = original_quota(regular, maximum, reserve)
        if maximum != rank.MAX_VERIFICATION_TRIALS or not added:
            return stock
        candidates = sorted((p for p in stock if rank._nomination_source(p) != rank._LOCAL_PEAK),
                            key=lambda item:item["score"])
        # Preserve one stock ordinary recess for the production pre-cap
        # replacement if its existing marker is present upstream.
        ordinary_recesses = [p for p in stock if rank._ordinary_recess(p)]
        if ordinary_recesses:
            candidates = [p for p in candidates if p is not ordinary_recesses[0]]
        for proposal in sorted(added, key=rank._proposal_order)[:MAX_RESIDUAL_TRIALS]:
            if len(stock) >= maximum:
                if not candidates:
                    break
                victim = candidates.pop(0)
                stock.remove(victim)
                audit["verification_displacements"].append(_proposal_key(victim))
            stock.append(proposal)
            audit["verification_admissions"].append(_proposal_key(proposal))
        return sorted(stock, key=rank._proposal_order)

    def summary(group, height, surface, source_identity):
        row = original_summary(group, height, surface, source_identity)
        if _result_is_residual(row):
            primary = next(p for p in group if _proposal_key(p["proposal"]) == _proposal_key(row))
            directions, votes, support = rank._recess_detections(group, primary, surface)
            # Nearby reprojected witnesses do not vote. Require independent
            # direct detections with bounded continuous paths in the same mesh.
            if (row["checks"]["blocked_addresses"] == 0
                    and any(abs((d - primary["proposal"]["yaw"] + 180) % 360 - 180) >= 20
                            for d in directions)
                    and len(primary["direct"]) >= 3
                    and all(len(vote["direct"]) >= 3 for vote in votes)):
                audit["confirmed_residual_summaries"].append(_proposal_key(row))
                row["annular_support"] = {**row["annular_support"], "continuous_direct_views":list(directions)}
                row["_surface_support"] = support
                # No scientific claim about the cause or the author's intention.
                row["interpretation"] = "Current visible local surface deviation merits review."
        merged.append(row)
        return row

    def public(details, height, *, audit=None):
        # Recover the ordinary ordered details from the actual merged results.
        # At most one residual may consume a detail and first-packet place.
        by_kind = Counter()
        old = []
        for row in sorted((p for p in merged if not _result_is_residual(p)), key=lambda p:p["_priority"], reverse=True):
            if by_kind[row["kind"]] >= rank.MAX_DETAILS // 2:
                continue
            old.append(row)
            by_kind[row["kind"]] += 1
            if len(old) == rank.MAX_DETAILS:
                break
        details[:] = old
        result = original_public(details, height, audit=audit)
        eligible = [p for p in merged if _result_is_residual(p)
                    and p["annular_support"].get("continuous_direct_views")
                    and not any(rank._repeated_public_area(p, item, height) for item in result)]
        if not eligible:
            return result
        chosen = max(eligible, key=lambda p:(len(p["annular_support"]["continuous_direct_views"]), p["score"]))
        details[:] = details[:rank.MAX_DETAILS-1] + [chosen]
        # Keep the strongest existing suggestion and at least the next two
        # when available. Only one physically corroborated proposal is reserved.
        result = result[:1] + [chosen] + result[1:rank.MAX_PUBLIC_REGIONS-1]
        events["public_residual_reserved"] = _proposal_key(chosen)
        return result

    events = audit
    rank._quota, rank._summarize, rank._select_public = quota, summary, public
    try:
        yield events
    finally:
        rank._quota, rank._summarize, rank._select_public = original_quota, original_summary, original_public
