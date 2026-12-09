"""Diffuse an evidenced outward stroke on its registered native surface."""
from time import perf_counter_ns

import numpy as np

from .local_refine_expression_fit import _allocate, _component, _edges


MAX_VERTICES = 512
MAX_FOLD_INCREASE_DEG = 8.
ROUNDING_RESERVE_DEG = .005


def _triangle_edges(faces):
    return faces[:, [[0, 1], [1, 2], [2, 0]]]


def fold_evidence(before, after, faces, moving):
    """Compare both owners of every edge of every affected triangle."""
    affected = moving[faces].any(axis=1)
    edge_rows = _triangle_edges(faces)
    directed = edge_rows.reshape(-1, 2)
    canonical = np.sort(directed, axis=1)
    keys, group, counts = np.unique(canonical, axis=0, return_inverse=True, return_counts=True)
    watched = np.zeros(len(keys), dtype=bool)
    watched[group[np.repeat(affected, 3)]] = True
    base = {"affected_triangles": int(affected.sum()), "edges": int(watched.sum()),
            "boundary_or_nonmanifold": int(np.count_nonzero(watched & (counts != 2)))}
    if not affected.any() or base["boundary_or_nonmanifold"]:
        return {**base, "status": "unknown", "reason": "native_edge_neighbours_unverified"}
    slots = np.flatnonzero(watched[group])
    slots = slots[np.argsort(group[slots], kind="stable")].reshape(-1, 2)
    if np.any(directed[slots[:, 0]] != directed[slots[:, 1], ::-1]):
        return {**base, "status": "unknown", "reason": "native_shared_edge_orientation_unverified"}
    owner_pairs = slots // 3
    owners, local_pairs = np.unique(owner_pairs, return_inverse=True)
    triangles = faces[owners]
    starts, ends = before[triangles], after[triangles]
    vectors = []
    for points in (starts, ends):
        area = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
        length = np.linalg.norm(area, axis=1)
        if np.any(~np.isfinite(length) | (length <= 0.)):
            return {**base, "status": "unknown", "reason": "native_neighbour_degenerate"}
        vectors.append(area / length[:, None])
    if np.any(np.einsum("ij,ij->i", *vectors) <= 0.):
        return {**base, "status": "fail", "reason": "native_neighbour_flipped"}

    def angles(unit):
        one, two = unit[local_pairs.reshape(-1, 2)].transpose(1, 0, 2)
        return np.rad2deg(np.arctan2(np.linalg.norm(np.cross(one, two), axis=1),
                                    np.einsum("ij,ij->i", one, two)))

    old, new = map(angles, vectors)
    deltas = new - old
    worst = int(np.argmax(deltas))
    edge_ids = canonical[slots[:, 0]]
    count = int(np.count_nonzero(deltas > MAX_FOLD_INCREASE_DEG))
    return {**base, "status": "fail" if count else "pass",
            "fixed_endpoint_edges": int(np.count_nonzero(~moving[edge_ids].any(axis=1))),
            "max_increase_deg": float(deltas[worst]), "new_fold_edges": count,
            "worst_edge": edge_ids[worst].tolist(), "worst_face_rows": owner_pairs[worst].tolist(),
            "worst_edge_before_deg": float(old[worst]), "worst_edge_after_deg": float(new[worst]),
            "limit_deg": MAX_FOLD_INCREASE_DEG}


def continuous_stroke(points, faces, axis, radial, eligible, seeds, fixed, *, match,
                      total_limit, peak_limit, slope_limit, guard, point_ceilings=None):
    """Apply one implicit graph step with a fixed exterior and check its geometry."""
    started = perf_counter_ns()
    support = eligible & (radial < 1.) & ~fixed
    outcome = {"match": match, "seed_total_mm": float(seeds.sum()), "seed_peak_mm": float(seeds.max()),
               "fixed_source_boundary_vertices": int((fixed & eligible).sum()),
               "aperture_vertices": int(support.sum())}

    def finish(field, reason):
        return field, {**outcome, "reason": reason, "wall_ns": perf_counter_ns() - started}

    if not 4 <= support.sum() <= MAX_VERTICES:
        return finish(None, "native_continuous_support_size_unverified")
    edges = _edges(faces[support[faces].any(axis=1)])
    support = _component(support, edges, radial)
    if support.sum() < 4 or np.any(seeds[~support] != 0.):
        return finish(None, "seed_crosses_fixed_or_disconnected_surface")
    edges = edges[support[edges].any(axis=1)]
    moving = np.flatnonzero(support)
    columns = np.full(len(points), -1, dtype=np.intp)
    columns[moving] = np.arange(len(moving))
    matrix = np.eye(len(moving))
    for start, end in (edges.T, edges[:, ::-1].T):
        stamp = columns[start] >= 0
        i, j = columns[start[stamp]], columns[end[stamp]]
        np.add.at(matrix, (i, i), 1.)
        internal = j >= 0
        matrix[i[internal], j[internal]] -= 1.
    guard()
    try:
        smoothed = np.linalg.solve(matrix, seeds[moving])
    except np.linalg.LinAlgError:
        return finish(None, "native_continuous_diffusion_not_resolved")
    if (not np.isfinite(smoothed).all() or np.any(smoothed < 0.) or not smoothed.any()
            or not np.allclose(matrix @ smoothed, seeds[moving], atol=1e-10, rtol=1e-9)):
        return finish(None, "native_continuous_diffusion_not_resolved")
    field = np.zeros(len(points))
    field[moving] = smoothed
    if point_ceilings is not None:
        # A trusted historical band can also cap each site's displacement.
        # Keep the same continuous field weights and compare aggregate dose.
        field = _allocate(field, np.where(support, point_ceilings, 0.), seeds.sum())
        if not np.any(field > 0.):
            return finish(None, "native_continuous_history_band_has_no_outward_capacity")
    scale_target = (seeds.sum() / field.sum() if match == "total" else seeds.max() / field.max())
    lengths = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1)
    if np.any(lengths <= 0.):
        return finish(None, "native_continuous_degenerate_edges")
    gradient = np.max(np.abs(np.diff(field[edges], axis=1)[:, 0]) / lengths)
    upper_scale = 1. if point_ceilings is not None else float(scale_target)
    accepted_amount = min(float(scale_target), upper_scale, float(total_limit / field.sum()),
                          float(peak_limit / field.max()), float(slope_limit / max(gradient, 1e-12)))
    outcome.update(connected_vertices=len(moving), native_edges=len(edges))
    return fold_limited(points, faces, axis, field, scale_target, accepted_amount, outcome, guard, started)


def fold_limited(points, faces, axis, field, scale_target, accepted_amount, outcome, guard, started):
    outcome.update(requested_scale=float(scale_target), feasible_scale=accepted_amount, attempts=[])

    def finish(field, reason):
        return field, {**outcome, "reason": reason, "wall_ns": perf_counter_ns() - started}

    fold_limit = MAX_FOLD_INCREASE_DEG - ROUNDING_RESERVE_DEG

    def check_strength(shrink):
        guard()
        trial = field * (accepted_amount * shrink)
        moved = trial > 0.
        checking = perf_counter_ns()
        proof = fold_evidence(points, points + trial[:, None] * axis, faces, moved)
        attempt = {"scale": shrink, **proof, "fold_wall_ns": perf_counter_ns() - checking}
        outcome["attempts"].append(attempt)
        return trial, moved, attempt

    previous, previous_moved = None, None
    for shrink in (1., .5, .25, .125):
        trial, moved, proof = check_strength(shrink)
        if proof["status"] == "unknown":
            return finish(None, "native_continuous_fold_cap_unverified")
        if proof["status"] == "pass" and proof["max_increase_deg"] <= fold_limit:
            break
        previous, previous_moved = proof, moved
    else:
        return finish(None, "native_continuous_fold_cap_unverified")

    selected = shrink
    if previous is not None:
        higher_fold = previous.get("max_increase_deg")
        # A flip or an unknown has no measured fold angle to bracket.
        # Identical endpoint masks keep the same affected edge set throughout this interval.
        if (higher_fold is not None and np.isfinite(higher_fold) and higher_fold > fold_limit
                and np.array_equal(previous_moved, moved)):
            midpoint = (shrink + previous["scale"]) / 2.
            candidate, _, proof = check_strength(midpoint)
            guard()
            if proof["status"] == "pass" and proof["max_increase_deg"] <= fold_limit:
                trial, selected = candidate, midpoint
            outcome["midpoint"] = {"lower_scale": shrink, "higher_scale": previous["scale"],
                                   "scale": midpoint, "used": selected == midpoint}

    outcome.update(selected_scale=selected, planned_total_mm=float(trial.sum()), planned_peak_mm=float(trial.max()),
                   matched_before_native_rounding=bool(abs(accepted_amount * selected - scale_target) <= 1e-10))
    return finish(trial, "native_continuous_outward_stroke")


def draft_evidence(scope, live, registration, guard):
    """Explain actual shape-key motion without inventing a healthy reference."""
    guard()
    before, after = scope["original"].world, live.world
    move = (after - before) * (scope["metres"] * 1000.)
    signed = move @ scope["direction"]
    ids = registration["source_vertices"]
    center = float(np.asarray(registration["barycentric"]) @ signed[ids])
    moving = np.any(move != 0., axis=1)
    distance = np.linalg.norm(move, axis=1)
    hard = {name: int((moving & protected).sum()) for name, protected in scope["hard"].items()}
    folds = fold_evidence(before, after, live.faces, moving)
    return {"surface": "registered_visible_skin", "native_triangle": registration["source_triangle"],
            "center_relative_to": "same_material_point_in_before_draft",
            "center_outward_motion_mm": center, "positive_is": "outward_toward_registered_front",
            "absolute_healthy_depth": "unknown_without_verified_target_curve",
            "actual_total_motion_mm": float(distance.sum()), "actual_peak_motion_mm": float(distance.max()),
            "changed_vertices": int(moving.sum()), "hard_position_changes": hard,
            "outside_brush_position_changes": int((moving & ~(scope["weights"] > 0.)).sum()),
            "adjacent_folds": folds}
