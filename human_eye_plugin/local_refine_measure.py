"""Read signed local depth against an explicitly authorized, corresponding skin surface."""
from __future__ import annotations

from hashlib import file_digest, sha256
from heapq import heapify, heappop, heappush
import json
from pathlib import Path
import re
from time import perf_counter_ns

import numpy as np


_MAX_REFERENCE_BYTES = 16 * 1024 * 1024
_MAX_BLEND_BYTES = 128 * 1024 * 1024
_MAX_POINTS_RESPONSE = 2048
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_REFERENCE_FIELDS = {"schema", "source_blend_sha256", "same_source_identity", "object_name",
                     "mesh_name", "frame", "units_m", "matrix_world", "topology_sha256",
                     "positions_world", "correspondence", "layer", "pose_keys"}


def _ensure(valid, reason):
    if not valid:
        raise ValueError(reason)


def _digest(*arrays):
    hasher = sha256()
    for array in arrays:
        hasher.update(repr((array.dtype.str, array.shape)).encode("ascii"))
        hasher.update(array.tobytes(order="C"))
    return hasher.hexdigest()


def settings(value, workspace, armed, output):
    """Only a trusted editable/archival session profile can add a reference."""
    _ensure(type(value) is dict and set(value) ==
            {"reference", "tolerance_mm", "lateral_limit_mm", "evidence_error_mm", "read_radius_mm"},
            "local_refine_measurement_registration_required")
    result = dict(value)
    for name in ("tolerance_mm", "lateral_limit_mm", "evidence_error_mm", "read_radius_mm"):
        number = value[name]
        _ensure(type(number) in (int, float) and 0 <= number <= 20,
                "local_refine_measurement_limit_invalid")
    _ensure(0.002 <= value["tolerance_mm"] <= value["read_radius_mm"]
            and 0.002 <= value["lateral_limit_mm"] <= value["read_radius_mm"]
            and value["evidence_error_mm"] <= min(value["tolerance_mm"], value["lateral_limit_mm"])
            and value["read_radius_mm"] >= 1.5, "local_refine_measurement_resolution_invalid")
    reference = value["reference"]
    if reference is None:
        return result
    _ensure(type(reference) is dict and set(reference) == {"path", "sha256", "source_blend"}
            and type(reference["sha256"]) is str and _SHA.fullmatch(reference["sha256"]),
            "local_refine_measurement_reference_pin_required")
    pinned = dict(reference)
    for key, suffix in (("path", ".json"), ("source_blend", ".blend")):
        _ensure(type(reference[key]) is str and Path(reference[key]).is_absolute(),
                "local_refine_measurement_reference_absolute_path_required")
        path = Path(reference[key]).resolve(strict=True)
        _ensure(path.is_file() and path.suffix == suffix and path.is_relative_to(workspace)
                and not path.is_relative_to(output) and path != armed,
                "local_refine_measurement_reference_outside_read_scope")
        pinned[key] = str(path)
    result["reference"] = pinned
    return result


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _ensure(key not in result, "local_refine_measurement_duplicate_field")
        result[key] = value
    return result


def _reference(pin):
    path = Path(pin["path"])
    _ensure(path.resolve(strict=True) == path, "local_refine_measurement_reference_path_changed")
    with path.open("rb") as source:
        raw = source.read(_MAX_REFERENCE_BYTES + 1)
    _ensure(0 < len(raw) <= _MAX_REFERENCE_BYTES and sha256(raw).hexdigest() == pin["sha256"],
            "local_refine_measurement_reference_content_changed")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    _ensure(type(value) is dict and set(value) == _REFERENCE_FIELDS
            and value["schema"] == "human-eye-dent-reference-v1"
            and value["correspondence"] == "same_source_native_vertex"
            and value["layer"] == "evaluated_main_skin"
            and type(value["same_source_identity"]) is str and 0 < len(value["same_source_identity"]) <= 120
            and type(value["source_blend_sha256"]) is str and _SHA.fullmatch(value["source_blend_sha256"]),
            "local_refine_measurement_same_layer_correspondence_unproven")
    path = Path(pin["source_blend"])
    _ensure(path.resolve(strict=True) == path and 0 < path.stat().st_size <= _MAX_BLEND_BYTES,
            "local_refine_measurement_pinned_blender_source_unavailable")
    with path.open("rb") as source:
        source_digest = file_digest(source, "sha256").hexdigest()
    _ensure(source_digest == value["source_blend_sha256"],
            "local_refine_measurement_pinned_blender_source_changed")
    return value


def reference_issue(config):
    if config and config["reference"] is not None:
        try:
            _reference(config["reference"])
        except (OSError, ValueError, TypeError) as exc:
            reason = str(exc)
            return (reason if reason.startswith("local_refine_measurement_")
                    else "local_refine_measurement_reference_unreadable")
    return None


def normalize_pose(rows):
    """A newly created sole Basis has the same effective pose as no shape keys."""
    rows = [list(row) for row in rows if row[0] != "Human Eye \u00b7 Local Lift"]
    if (len(rows) == 1 and rows[0][0] == rows[0][4] and
            rows[0][1] in (0.0, 1.0) and rows[0][2:4] == [False, ""]):
        return []
    if any(row[0] != row[4] and row[1] != 0.0 and not row[2] for row in rows):
        _ensure(all(len(row) == 8 and isinstance(row[7], str) and _SHA.fullmatch(row[7]) for row in rows),
                "local_refine_measurement_active_pose_key_coordinates_unproven")
        return rows
    return [row[:7] for row in rows]


def _target_geometry(value, live, proof, object_name, mesh_name, pose):
    direction = np.asarray(proof["view_direction_outward"], dtype=np.float64)
    direction /= np.linalg.norm(direction)
    _ensure(value["object_name"] == object_name and value["mesh_name"] == mesh_name
            and value["frame"] == proof["frame"] and value["units_m"] == proof["units_m"]
            and value["topology_sha256"] == _digest(live.faces, live.loops, live.polygons)
            and normalize_pose(value["pose_keys"]) == normalize_pose(pose)
            and np.array_equal(value["matrix_world"], live.matrix),
            "local_refine_measurement_reference_native_pose_or_topology_mismatch")
    reference = np.asarray(value["positions_world"], dtype=np.float64)
    _ensure(reference.shape == live.points.shape and np.isfinite(reference).all(),
            "local_refine_measurement_reference_positions_invalid")
    source = live.faces[proof["source_triangle"]]
    a, b, c = reference[source]
    crossed = np.cross(b - a, c - a)
    normal = float(np.linalg.norm(crossed))
    _ensure(np.isfinite(normal) and normal > 0 and crossed @ direction >= .25 * normal,
            "local_refine_measurement_reference_face_orientation_unresolved")
    return reference, direction, source


def _connected_local(reference, anchor, faces, seeds, read_radius, hard, scale):
    # Freeze this domain in the authorized reference, then apply to every current draft.
    local = np.linalg.norm((reference - anchor) * scale, axis=1) <= read_radius
    adjacency = {}
    for triangle in faces[np.any(local[faces], axis=1)]:
        for first, second in zip(triangle, np.roll(triangle, 1), strict=True):
            if local[first] and local[second]:
                adjacency.setdefault(int(first), []).append(int(second))
                adjacency.setdefault(int(second), []).append(int(first))
    seen = {int(index) for index in seeds if local[index] and not hard[index]}
    queue = list(seen)
    for index in queue:
        for neighbour in adjacency.get(index, []):
            if neighbour not in seen:
                seen.add(neighbour)
                if not hard[neighbour]:
                    queue.append(neighbour)
    selected = np.zeros(len(local), dtype=bool)
    selected[list(seen)] = True
    return local, selected


def _point_vector(delta, direction):
    signed = delta @ direction
    lateral = np.linalg.norm(delta - signed[:, None] * direction, axis=1)
    return signed, lateral


def _statistics(mask, known, signed, lateral, tolerance, points, scale, area):
    rows = np.flatnonzero(mask & known)
    residual = signed[rows]
    dents = rows[residual > tolerance]
    overshoots = rows[residual < -tolerance]

    def peak(values, order):
        if not len(values):
            return None
        index = int(values[order(signed[values])])
        return {"vertex": index, "point_world_mm": (points[index] * scale).tolist(),
                "signed_target_mm": float(signed[index])}

    return {"points": int(mask.sum()), "known": len(rows), "unknown": int((mask & ~known).sum()),
            "reference_vertex_area_mm2": float(area[mask].sum()),
            "unknown_reference_vertex_area_mm2": float(area[mask & ~known].sum()),
            "within_tolerance": len(rows) - len(dents) - len(overshoots),
            "remaining_dent": len(dents), "overshoot": len(overshoots),
            "remaining_dent_reference_vertex_area_mm2": float(area[dents].sum()),
            "overshoot_reference_vertex_area_mm2": float(area[overshoots].sum()),
            "rms_target_difference_mm": float(np.sqrt(np.mean(residual ** 2))) if len(rows) else None,
            "maximum_lateral_mm": float(lateral[rows].max()) if len(rows) else None,
            "deepest_remaining": peak(dents, np.argmax), "greatest_overshoot": peak(overshoots, np.argmin)}


def measure(config, proof, live, object_name, mesh_name, pose, geometry_sha, *, detail=False,
            current_estimate=None):
    """Compare the same native sample positions without editing either evaluated mesh."""
    response, _ = _measure_samples(config, proof, live, object_name, mesh_name, pose, geometry_sha,
                                   detail=detail, current_estimate=current_estimate)
    return response


def _measure_samples(config, proof, live, object_name, mesh_name, pose, geometry_sha, *, detail=False,
                     current_estimate=None):
    estimate = ({} if current_estimate is None else {
        "current_ring_estimate": {"basis": "current_mesh_only_not_a_qualified_target", **current_estimate}
    })
    prefix = {"unit": "mm", "evaluated_geometry_sha256": geometry_sha, "object": object_name,
              "editable_control_layer": "shape_key", "frame": proof["frame"],
              "main_surface_source_triangle": proof["source_triangle"],
              "source_vertices": proof["source_vertices"], "barycentric": proof["barycentric"],
              "writes": 0, **estimate}

    def unknown(reason):
        return {**prefix, "status": "target_depth_unknown", "reason": reason,
                "target_depth_mm": None, "coverage_known": 0}, None

    if not config or config["reference"] is None:
        return unknown("no_authorized_corresponding_reference")
    pin = config["reference"]
    try:
        value = _reference(pin)
        reference, outward, seeds = _target_geometry(value, live, proof, object_name, mesh_name, pose)
    except (OSError, ValueError, TypeError, IndexError, np.linalg.LinAlgError) as exc:
        reason = str(exc)
        return unknown(reason if reason.startswith("local_refine_measurement_")
                       else "local_refine_measurement_reference_unreadable")
    scale = proof["units_m"] * 1000
    barycentric = np.asarray(proof["barycentric"], dtype=np.float64)
    anchor = barycentric @ reference[seeds]
    allowed = np.zeros(len(reference), dtype=bool)
    allowed[proof["transition_vertices"]] = True
    protected = {label: np.isin(np.arange(len(reference)), points)
                 for label, points in proof["hard_regions"].items()}
    hard = np.logical_or.reduce(list(protected.values()))
    radius = config["read_radius_mm"]
    region, connected = _connected_local(reference, anchor, live.faces, seeds, radius, hard, scale)
    if not connected[seeds].all():
        return unknown("insufficient_connected_same_layer_reference_support")
    current = live.world
    delta = (reference - current) * scale
    signed, lateral = _point_vector(delta, outward)
    finite = np.isfinite(signed) & np.isfinite(lateral)
    comparable = finite & (lateral <= config["lateral_limit_mm"])
    known = connected & comparable
    tolerance = config["tolerance_mm"]
    numerical_limit = 0.002  # Existing native capture alignment tolerance expressed in mm.
    comparison_guard = config["evidence_error_mm"] + numerical_limit
    threshold = tolerance + comparison_guard
    relative = np.linalg.norm((reference - anchor) * scale, axis=1)
    writable = region & allowed & ~hard & (relative <= 1000 * proof["max_radius_m"])
    classes = {"permitted_write_region": writable, **{label: region & mask for label, mask in protected.items()},
               "other_read_only_skin": region & ~writable & ~hard}
    rows = np.flatnonzero(region)
    area = np.zeros(len(reference), dtype=np.float64)
    triangles = live.faces[np.all(region[live.faces], axis=1)]
    vertices = reference[triangles] * scale
    face_area = 0.5 * np.linalg.norm(np.cross(vertices[:, 1] - vertices[:, 0],
                                              vertices[:, 2] - vertices[:, 0]), axis=1)
    np.add.at(area, triangles.ravel(), face_area.repeat(3) / 3)
    current_anchor = barycentric @ current[seeds]
    anchor_signed, anchor_lateral = _point_vector(((anchor - current_anchor) * scale)[None, :], outward)
    coverage = "partial" if not known[region].all() else "complete"
    position_reference = {
        "schema": value["schema"], "source": value["same_source_identity"], "layer": value["layer"],
        "correspondence": value["correspondence"], "reference_sha256": pin["sha256"],
        "source_blend_sha256": value["source_blend_sha256"],
        "topology_sha256": value["topology_sha256"], "direction_world": outward.tolist(),
        "reference_anchor_world_mm": (anchor * scale).tolist(), "read_radius_mm": radius,
        "native_sample_set_sha256": _digest(rows.astype(np.int32)),
        "area_basis": "one third of each fully sampled native reference triangle assigned to each vertex",
    }
    response = {
        **prefix, "status": "measured" if np.any(known) else "target_depth_unknown",
        "reference": position_reference, "coverage": coverage, "coverage_points": len(rows),
        "coverage_known": int(known.sum()), "coverage_unknown": int((region & ~known).sum()),
        "unknown_point_reasons": {"outside_connected_registered_skin": int((region & ~connected).sum()),
                                  "lateral_or_nonfinite": int((connected & ~comparable).sum())},
        "target_depth_mm": float(anchor_signed[0]) if float(anchor_lateral[0]) <= config["lateral_limit_mm"] else None,
        "anchor_lateral_mm": float(anchor_lateral[0]), "anchor_current_world_mm": (current_anchor * scale).tolist(),
        "sign": "positive_reference_outward_of_current_remaining_dent; negative_current_outward_overshoot",
        "tolerance_mm": tolerance, "evidence_error_mm": config["evidence_error_mm"],
        "native_alignment_guard_mm": numerical_limit, "classification_threshold_mm": threshold,
        "lateral_limit_mm": config["lateral_limit_mm"], "point_classification_basis": (
            "registered transition mask and radius are nominal permissions; "
            "preview separately enforces geodesic support and hard protection"
        ),
        "statistics": {name: _statistics(mask, known, signed, lateral, threshold, current, scale, area)
                       for name, mask in classes.items()},
    }
    if detail:
        if len(rows) > _MAX_POINTS_RESPONSE:
            response["point_rows_unavailable"] = "registered_sample_count_exceeds_point_reply_budget"
        else:
            response["points"] = [
                {"vertex": int(i), "zone": next(name for name, mask in classes.items() if mask[i]),
                 "point_world_mm": (current[i] * scale).tolist(), "reference_point_world_mm": (
                     (reference[i] * scale).tolist() if connected[i] else None),
                 "signed_target_mm": float(signed[i]) if connected[i] and finite[i] else None,
                 "lateral_mm": float(lateral[i]) if connected[i] and finite[i] else None,
                 "classification": ("unmatched" if not known[i] else "remaining_dent" if signed[i] > threshold
                                    else "overshoot" if signed[i] < -threshold else "within_tolerance")}
                for i in rows
            ]
    return response, (writable, known, signed, outward)


def _bounded_change(ceiling, edges, lengths, maximum_gradient, coordinate_reserve_m):
    """Find the greatest pointwise permitted lift with the original edge bound."""
    lift = ceiling.copy()
    active = np.flatnonzero(ceiling > 0)
    graph = {int(i): [] for i in active}
    # Each endpoint may differ from its float64 proposal by the existing native position tolerance.
    bounds = np.maximum(0., np.maximum(lengths, 1e-12) * maximum_gradient - 2 * coordinate_reserve_m)
    for (i, j), limit in zip(edges, bounds, strict=True):
        if i in graph and j in graph:
            graph[i].append((j, limit))
            graph[j].append((i, limit))
        elif i in graph:
            lift[i] = min(lift[i], limit)
        elif j in graph:
            lift[j] = min(lift[j], limit)
    pending = [(lift[i], i) for i in graph]
    heapify(pending)
    while pending:
        current, i = heappop(pending)
        if current != lift[i]:
            continue
        for j, limit in graph[i]:
            proposed = current + limit
            if proposed < lift[j]:
                lift[j] = proposed
                heappush(pending, (proposed, j))
    return lift


def compensate(config, proof, live, object_name, mesh_name, pose, geometry_sha, brush_weights, edges,
               edge_lengths_m, cap_m, maximum_gradient, coordinate_reserve_m):
    """Propose a bounded axial lift from the approved baseline and registered reference."""
    measured, samples = _measure_samples(config, proof, live, object_name, mesh_name, pose, geometry_sha)
    method = "bounded_axial_residual"
    if measured["status"] != "measured" or samples is None:
        return None, {"status": "insufficient_evidence", "reason": measured.get("reason", "no_comparable_points"),
                      "method": method, "measurement": measured}
    writable, known, residual_mm, outward = samples
    threshold = measured["classification_threshold_mm"]
    support = (brush_weights > 0) & writable
    considered = support & known
    actionable = considered & (residual_mm > threshold)
    detail = {"method": method, "slope_limit": maximum_gradient, "strength_cap_mm": 1000 * cap_m,
              "coordinate_rounding_reserve_mm": coordinate_reserve_m * 1000,
              "registered_brush_vertices": int((brush_weights > 0).sum()),
              "known_writable_vertices": int(considered.sum()),
              "unknown_writable_vertices": int((support & ~known).sum()),
              "unwritable_brush_vertices": int(((brush_weights > 0) & ~writable).sum()),
              "within_tolerance_vertices": int((considered & (abs(residual_mm) <= threshold)).sum()),
              "already_overfilled_vertices": int((considered & (residual_mm < -threshold)).sum()),
              "remaining_dent_vertices": int(actionable.sum()), "measurement": measured}
    if not actionable.any():
        return None, {**detail, "status": "unchanged", "reason": "no_known_writable_outward_deficit"}
    gap_guard_mm = measured["evidence_error_mm"] + measured["native_alignment_guard_mm"]
    ceiling = np.zeros(len(known))
    safe_cap_m = max(0., cap_m - coordinate_reserve_m)
    ceiling[actionable] = np.minimum((residual_mm[actionable] - gap_guard_mm) / 1000, safe_cap_m)
    lift_m = _bounded_change(ceiling, edges, edge_lengths_m, maximum_gradient, coordinate_reserve_m)
    detail.update(gradient_limited_vertices=int(np.count_nonzero(lift_m < ceiling)),
                  capped_vertices=int(np.count_nonzero(actionable & (ceiling >= safe_cap_m))))
    if not lift_m.any():
        return None, {**detail, "status": "unchanged", "reason": "no_motion_within_transition_constraints"}
    return lift_m[:, None] * outward / proof["units_m"], {**detail, "status": "proposed"}


def _reachable_vertices(allowed, seeds, edges):
    graph = [[] for _ in allowed]
    for i, j in edges[allowed[edges].all(axis=1)]:
        graph[i].append(j)
        graph[j].append(i)
    seen = np.zeros(len(allowed), dtype=bool)
    queue = list(seeds[allowed[seeds]])
    seen[queue] = True
    for index in queue:
        for neighbour in graph[index]:
            if not seen[neighbour]:
                seen[neighbour] = True
                queue.append(neighbour)
    return seen


def extend_keep_center(config, proof, original, selected, object_name, mesh_name, pose,
                       selected_geometry_sha, brush_weights, edges, edge_lengths_m, cap_m,
                       maximum_gradient, coordinate_reserve_m, *, permission, guard=None, visible=None):
    """Propose additional motion from a selected measured draft with its old footprint pinned."""
    started = perf_counter_ns()
    measured, samples = _measure_samples(config, proof, selected, object_name, mesh_name, pose,
                                        selected_geometry_sha)
    details = {"method": "bounded_axial_periphery_keep_center", "measurement": measured,
               "selected_geometry_sha256": selected_geometry_sha,
               "strength_cap_mm": float(cap_m * 1000), "slope_limit": maximum_gradient,
               "coordinate_rounding_reserve_mm": float(coordinate_reserve_m * 1000),
               "writes": 0}

    def finish(status, reason=None, delta=None):
        result = {**details, "status": status, "solve_wall_ns": perf_counter_ns() - started}
        if reason is not None:
            result["reason"] = reason
        if guard is not None:
            guard()
        return delta, result

    if measured["status"] != "measured" or samples is None:
        return finish("insufficient_evidence", measured.get("reason", "no_comparable_points"))
    if (original.points.shape != selected.points.shape
            or any(not np.array_equal(getattr(original, key), getattr(selected, key))
                   for key in ("matrix", "base", "faces", "loops", "polygons", "authored"))):
        return finish("insufficient_evidence", "local_refine_periphery_selected_native_identity_changed")
    if guard is not None:
        guard()

    writable, known, residual_mm, outward = samples
    size = len(writable)
    scale_m = proof["units_m"]
    selected_world = selected.world
    original_world = original.world
    original_delta_m = (selected_world - original_world) * scale_m
    old_axial_m, old_lateral_m = _point_vector(original_delta_m, outward)
    old_magnitude_m = np.linalg.norm(original_delta_m, axis=1)
    old_brush = brush_weights > 0
    i, j = edges.T
    lengths = np.maximum(1e-12, edge_lengths_m)
    changed = np.any(selected.points != original.points, axis=1)
    details.update(locked_vertices=np.flatnonzero(old_brush).tolist(),
                   old_support_vertices=int(old_brush.sum()), old_moved_vertices=int(changed.sum()),
                   old_total_displacement_mm=float(old_magnitude_m.sum() * 1000),
                   old_peak_displacement_mm=float(old_magnitude_m.max(initial=0) * 1000))
    if (np.any(changed & ~old_brush) or np.min(old_axial_m, initial=0) < -coordinate_reserve_m
            or np.max(old_lateral_m, initial=0) > coordinate_reserve_m
            or old_magnitude_m.max(initial=0) > cap_m
            or np.any(np.linalg.norm(original_delta_m[i] - original_delta_m[j], axis=1)
                      > maximum_gradient * lengths)):
        return finish("insufficient_evidence", "local_refine_periphery_original_stroke_unverified")

    registered = np.zeros(size, dtype=bool)
    registered[proof["transition_vertices"]] = True
    hard = np.zeros(size, dtype=bool)
    for entries in proof["hard_regions"].values():
        hard[entries] = True
    registered &= ~hard
    boundary = np.zeros(size, dtype=bool)
    boundary[i[registered[i] & ~registered[j]]] = True
    boundary[j[registered[j] & ~registered[i]]] = True
    allowed = np.zeros(size, dtype=bool)
    allowed[permission["vertices"]] = True
    traversable = registered & writable & known & ~boundary & (allowed | old_brush)
    seeds = np.asarray(proof["source_vertices"], dtype=np.int32)
    connected = _reachable_vertices(traversable, seeds, edges)
    initially_eligible = connected & allowed & ~old_brush
    unseen = np.zeros(size, dtype=bool)
    visible_connected = connected
    if visible is not None and initially_eligible.any():
        candidates = np.flatnonzero(initially_eligible)
        witnessed = np.asarray(visible(candidates))
        if witnessed.shape != candidates.shape or witnessed.dtype != np.dtype(bool):
            return finish("insufficient_evidence", "local_refine_periphery_visibility_evidence_invalid")
        unseen[candidates[~witnessed]] = True
        if unseen.any():
            visible_connected = _reachable_vertices(traversable & ~unseen, seeds, edges)
    eligible = initially_eligible & visible_connected
    threshold = measured["classification_threshold_mm"]
    actionable = eligible & (residual_mm > threshold)
    nominal_dents = writable & known & (residual_mm > threshold)
    details.update(
        writable_vertices=np.flatnonzero(actionable).tolist(),
        visibility_authorization=("native_outward_view_witness_required" if visible is not None
                                  else "geometry_forecast_visibility_unchecked"),
        region_counts={"nominal_writable": int(writable.sum()),
                       "nominal_known": int((writable & known).sum()),
                       "nominal_unknown": int((writable & ~known).sum()),
                       "authorized_vertices": int(allowed.sum()),
                       "authorized_boundary_locked": int((allowed & boundary).sum()),
                       "authorized_hard_protected": int((allowed & hard).sum()),
                       "authorized_outside_registered_surface": int((allowed & ~registered & ~hard).sum()),
                       "authorized_out_of_range": int((allowed & registered & ~writable).sum()),
                       "authorized_disconnected_or_incomparable": int((allowed & registered & writable
                                                                       & ~connected & ~boundary).sum()),
                       "authorized_without_native_visibility_witness": int(unseen.sum()),
                       "authorized_disconnected_after_visibility_check": int((initially_eligible & ~unseen
                                                                               & ~visible_connected).sum()),
                       "remaining_dents_outside_permission": int((nominal_dents & ~allowed & ~old_brush).sum()),
                       "periphery_with_confirmed_outward_deficit": int(actionable.sum())},
        extra_total_limit_mm=permission["extra_total_mm"])
    if not actionable.any():
        if visible is not None and np.any(initially_eligible & nominal_dents):
            return finish("insufficient_evidence", "local_refine_periphery_no_visible_connected_outward_deficit")
        return finish("unchanged", "local_refine_periphery_no_known_writable_outward_deficit")
    if permission["extra_total_mm"] == 0:
        return finish("unchanged", "local_refine_periphery_no_additional_motion_authorized")

    # The old scalar field is a fixed boundary condition. Quantization in an
    # already written coordinate may shift it slightly from its float64 source.
    ceiling = np.maximum(old_axial_m, 0.0)
    rounding_margin_mm = measured["evidence_error_mm"] + measured["native_alignment_guard_mm"]
    ceiling[actionable] = np.minimum((residual_mm[actionable] - rounding_margin_mm) / 1000,
                                     max(0.0, cap_m - coordinate_reserve_m))
    incident = actionable[edges].any(axis=1)
    lift = _bounded_change(ceiling, edges[incident], lengths[incident], maximum_gradient, coordinate_reserve_m)
    if np.any(lift[old_brush] < ceiling[old_brush] - coordinate_reserve_m):
        return finish("insufficient_evidence", "local_refine_periphery_fixed_stroke_conflicts_with_edge_limits")
    # Reuse the native writer's arithmetic. Fixed coordinates are carried from
    # the selected key without recomputing their stored float32 values.
    delta = np.zeros_like(selected_world)
    delta[actionable] = lift[actionable, None] * outward / scale_m
    stored = (selected.points + delta @ np.linalg.inv(selected.matrix[:3, :3]).T).astype(np.float32)
    rounded_world = stored @ selected.matrix[:3, :3].T + selected.matrix[:3, 3]
    extra_m = (rounded_world - selected_world) * scale_m
    total_m = original_delta_m + extra_m
    extra_axial_m, extra_lateral_m = _point_vector(extra_m, outward)
    moved = np.any(stored != selected.points, axis=1)
    extra_total_mm = float(np.linalg.norm(extra_m, axis=1).sum() * 1000)
    peak_mm = float(np.linalg.norm(total_m, axis=1).max(initial=0) * 1000)
    gradient = float(np.max(np.linalg.norm(total_m[i] - total_m[j], axis=1) / lengths, initial=0))
    remaining_mm = residual_mm - extra_axial_m * 1000
    old_excess_threshold = threshold + measured["evidence_error_mm"]
    new_clearance_threshold = threshold - measured["evidence_error_mm"]
    crossed = (writable & known & (residual_mm > old_excess_threshold)
               & (remaining_mm <= new_clearance_threshold))
    still = writable & known & (remaining_mm > threshold)
    details.update(extra_total_displacement_mm=extra_total_mm, cumulative_peak_displacement_mm=peak_mm,
                   edge_gradient=gradient, moved_vertices=int(moved.sum()),
                   forecast_newly_within_vertices=np.flatnonzero(crossed).tolist(),
                   confirmed_transition_thresholds_mm={"before_above": old_excess_threshold,
                                                       "after_at_or_below": new_clearance_threshold},
                   forecast_remaining_dent_vertices=int(still.sum()),
                   projected_key_sha256=_digest(stored),
                   requires_preview_and_review=True)
    if (not np.isfinite(stored).all() or np.any(moved & ~actionable)
            or np.max(np.linalg.norm(extra_m - delta * scale_m, axis=1), initial=0) > coordinate_reserve_m
            or np.min(extra_axial_m, initial=0) < 0
            or np.max(extra_lateral_m, initial=0) > coordinate_reserve_m
            or np.any(remaining_mm[moved] < 0)
            or peak_mm > cap_m * 1000 or gradient > maximum_gradient):
        return finish("insufficient_evidence", "local_refine_periphery_projected_native_constraints_unverified")
    if not moved.any():
        return finish("unchanged", "local_refine_periphery_no_motion_within_transition_constraints")
    if extra_total_mm > permission["extra_total_mm"]:
        return finish("unchanged", "local_refine_periphery_additional_motion_exceeds_permission")
    return finish("proposed", delta=delta)
