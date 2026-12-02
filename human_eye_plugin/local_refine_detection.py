"""Read-only comparison of a selected draft and its exact evaluated trial."""

from __future__ import annotations

from time import perf_counter_ns

import numpy as np

from .local_refine_measure import _measure_samples

MAX_POINT_ROWS = 512


def coordinate_effects(before_evaluated, after_evaluated, before_source, after_source, allowed,
                       hard, *, before_key=None, after_key=None):
    """Check every native row, including rows outside the diagnostic scope.

    The base mesh is immutable in a shape-key operation. Evaluated positions
    and the authored shape key may change only at the authorized rows.
    """
    def compare(before, after):
        if (before.shape != after.shape or before.ndim != 2 or before.shape[1] != 3
                or before.dtype != after.dtype or len(before) != len(allowed)
                or not np.isfinite(before).all() or not np.isfinite(after).all()):
            raise ValueError("native_coordinate_comparison_unverified")
        a = np.ascontiguousarray(before).view(np.uint8).reshape(len(before), -1)
        b = np.ascontiguousarray(after).view(np.uint8).reshape(len(after), -1)
        return np.any(a != b, axis=1)

    try:
        evaluated = compare(before_evaluated, after_evaluated)
        source = compare(before_source, after_source)
        authored = (compare(before_key, after_key) if before_key is not None and after_key is not None
                    else (np.zeros(len(allowed), dtype=bool) if before_key is after_key is None else None))
        if authored is None:
            raise ValueError("native_shape_key_coordinate_comparison_unverified")
    except ValueError as error:
        return {"status": "unknown", "reason": str(error)}
    masks = {"evaluated_outside": evaluated & ~allowed, "source_mesh": source, "authored_key_outside": authored & ~allowed,
             **{role: evaluated & locked | source & locked | authored & locked for role, locked in hard.items()}}
    return {"status": "fail" if any(row.any() for row in masks.values()) else "pass",
            "native_rows_checked": len(source), "authored_key_checked": before_key is not None,
            "violation_counts": {role: int(row.sum()) for role, row in masks.items()},
            "violation_source_vertices": {role: np.flatnonzero(row)[:64].tolist()
                                          for role, row in masks.items() if row.any()},
            "evaluated_changed_vertices": int(evaluated.sum()),
            "authored_key_changed_vertices": int(authored.sum()) if before_key is not None else None}


def fixed_position_normal_effects(before, after):
    """Keep evaluated direction/face effects distinct from coordinate safety."""
    stable = np.all(before.points == after.points, axis=1)
    fixed_corners = np.zeros(len(after.normals), dtype=bool)
    fixed_corners[after.loops] = stable[after.faces]
    first, second = before.normals.astype(np.float64), after.normals.astype(np.float64)
    corner_angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(first, second), axis=1),
                                         np.einsum("ij,ij->i", first, second)))
    changed = (corner_angles > 0.0) & fixed_corners
    old, new = before.world[before.faces], after.world[after.faces]
    a = np.cross(old[:, 1] - old[:, 0], old[:, 2] - old[:, 0])
    b = np.cross(new[:, 1] - new[:, 0], new[:, 2] - new[:, 0])
    face_angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), np.einsum("ij,ij->i", a, b)))
    near_fixed = stable[after.faces].any(axis=1)
    index = int(np.argmax(np.where(near_fixed, face_angles, -1.)))
    representative = ({"source_triangle": index, "source_vertices": after.faces[index].tolist(),
                       "source_polygon": int(after.polygons[index]), "normal_change_deg": float(face_angles[index])}
                      if near_fixed[index] and face_angles[index] > 0.0 else None)
    return {"fixed_vertex_evaluated_corners_with_changed_normals": int(changed.sum()),
            "maximum_fixed_position_corner_normal_change_deg": float(corner_angles[changed].max(initial=0)),
            "maximum_adjacent_face_normal_change_deg": float(face_angles[near_fixed].max(initial=0)),
            "authored_corner_normals_exact": np.array_equal(before.authored, after.authored),
            "representative_adjacent_face": representative}


def report(config, proof, scope, obj, live, baseline, inspection, authorized, writable_support, *,
           visibility, image_rows, image_points, detail, archive=False):
    """Use observed geometry and retained source identity; never use forecast positions."""
    began = perf_counter_ns()
    digest = live.geometry()
    measured, samples = _measure_samples(
        config, proof, live, obj.name, obj.data.name, scope["keys"], digest)
    before_measured, before_samples = _measure_samples(
        config, proof, baseline, obj.name, obj.data.name, scope["keys"], scope["detection_baseline_sha"])
    vertices = len(live.points)
    requested = np.isin(np.arange(vertices), inspection)
    permitted = np.isin(np.arange(vertices), authorized)
    hard = np.logical_or.reduce(list(scope["hard"].values()))
    in_scope = requested & scope["eligible"] & ~hard

    # Compare to the accepted middle draft, regardless of which points can be
    # measured against the healthy reference. The outside guard is global.
    extra = (live.world - baseline.world) * scope["metres"] * 1000
    direction = scope["direction"]
    axial = extra @ direction
    movement = np.linalg.norm(extra, axis=1)
    moved = np.any(extra != 0.0, axis=1)
    support = permitted & writable_support & scope["eligible"] & ~hard
    flags = {
        "moved_vertices": int(moved.sum()),
        "moved_inside_inspection": int((moved & in_scope).sum()),
        "hard_protection_changes": {
            role: int((moved & guard).sum()) for role, guard in scope["hard"].items()},
        "outside_authorized_support_changes": int((moved & ~support).sum()),
        "outside_requested_inspection_changes": int((moved & ~requested).sum()),
        "maximum_change_mm": float(movement.max(initial=0)),
        "total_change_mm": float(movement.sum()),
        "outward_vertices": int((moved & (axial > 0)).sum()),
        "inward_vertices": int((moved & (axial < 0)).sum()),
        "maximum_axial_change_mm": float(axial.max(initial=0)),
    }
    source = {"object": obj.name, "mesh": obj.data.name, "frame": proof["frame"], "units_m": proof["units_m"],
              "source_polygon": proof["source_polygon"], "source_triangle": proof["source_triangle"],
              "source_vertices": proof["source_vertices"], "barycentric": proof["barycentric"],
              "layer": "registered_native_main_skin", "outward_world": direction.tolist()}
    result = {"status": "measured", "read_only": True, "writes": 0,
              "evaluated_geometry_sha256": digest, "source": source, "motion": flags,
              "inspection_counts": {"requested": int(requested.sum()), "inside_registered_scope": int(in_scope.sum()),
                                    "hard_protection_excluded": int((requested & hard).sum()),
                                    "outside_registered_scope_excluded": int((requested & ~hard & ~in_scope).sum()),
                                    "fixed_inside_region": int((in_scope & ~support).sum())},
              "images": [{k: row[k] for k in ("role", "sha256", "width", "height")}
                         for row in image_rows],
              "image_evidence_status": ("draft_images_available" if image_rows else "draft_images_not_yet_captured"),
              "scope_note": "Residuals describe only visible comparable points within the requested native region."}
    nominal = np.zeros(vertices, dtype=bool)
    known = np.zeros(vertices, dtype=bool)
    signed = np.zeros(vertices, dtype=np.float64)
    signed_before = np.zeros(vertices, dtype=np.float64)
    known_before = np.zeros(vertices, dtype=bool)
    if before_samples is not None and before_measured["status"] == "measured":
        _, known_before, signed_before, _ = before_samples
    if samples is not None and measured["status"] == "measured":
        nominal, known, signed, direction = samples
        result["reference"] = measured["reference"]
    else:
        result.update(status="target_depth_unknown", reason=measured.get("reason", "no_comparable_reference_points"))

    comparable = in_scope & nominal & known
    visible = np.zeros(vertices, dtype=bool)
    ids = np.flatnonzero(comparable)
    visible[ids], witnesses = visibility(ids)
    qualified = comparable & visible
    result["inspection_counts"].update(qualified=int(qualified.sum()), unknown=int((in_scope & ~qualified).sum()),
        no_comparable_reference=int((in_scope & ~comparable).sum()),
        occluded_or_visibility_unresolved=int((comparable & ~visible).sum()))

    # Measurements in the uncertainty band may be on either side of the true
    # tolerance. Neither a move recommendation nor a healthy classification
    # follows from this case.
    tolerance = measured.get("tolerance_mm", 0.)
    upper = measured.get("classification_threshold_mm", tolerance)
    lower = max(0., 2 * tolerance - upper)
    remaining = qualified & (signed > upper)
    over = qualified & (signed < -upper)
    clear = qualified & (np.abs(signed) <= lower)
    marginal = qualified & ~remaining & ~over & ~clear
    uncertain = in_scope & ~qualified
    classes = {"remaining_dent": remaining, "within_tolerance": clear, "outward_overshoot": over,
               "borderline": marginal, "unknown": uncertain}
    result["residual_counts"] = {name: int(m.sum()) for name, m in classes.items()}
    result["residual_counts"]["qualified_changed"] = int((qualified & moved).sum())
    result["residual_counts"]["confirmed_deficit_on_authorized_support"] = int((remaining & support).sum())
    improvement = qualified & known_before & (np.abs(signed_before) - np.abs(signed) > 2 * (upper - tolerance))
    result["residual_counts"]["confirmed_improved"] = int(improvement.sum())
    result["residual_counts"]["unknown_in_baseline_or_preview"] = int((in_scope & (~qualified | ~known_before)).sum())
    result["thresholds_mm"] = {"tolerance": tolerance, "confirmed_outside": upper, "confirmed_within": lower}
    # It is legal to read a locked center. It must not silently become a
    # writable point or be reported from a nonvisible source.
    points = proof["source_vertices"]
    anchor_qualified = all(in_scope[point] and visible[point] for point in points)
    before_depth = before_measured.get("target_depth_mm")
    after_depth = measured.get("target_depth_mm")
    old_center = before_depth if anchor_qualified and all(known_before[point] for point in points) else None
    new_center = after_depth if anchor_qualified else None
    result["center"] = {"target_depth_mm": new_center, "before_target_depth_mm": old_center,
        "change_mm": new_center-old_center if new_center is not None and old_center is not None else None,
        "classification": "qualified_measurement" if anchor_qualified and measured.get("target_depth_mm") is not None
        else "unknown", "editable_in_this_review": False,
        "new_axial_change_mm": float(np.asarray(proof["barycentric"]) @ axial[points]) if anchor_qualified else None,
        "source": {"source_triangle": proof["source_triangle"], "source_vertices": points,
                   "barycentric": proof["barycentric"]}}

    def row(index):
        kind = next(name for name, selected in classes.items() if selected[index])
        witness = witnesses.get(int(index))
        return {"source_vertex": int(index), "source_face_witness": witness,
                "new_displacement_mm": float(movement[index]), "new_axial_change_mm": float(axial[index]),
                "signed_residual_mm": float(signed[index]) if qualified[index] else None,
                "before_signed_residual_mm": float(signed_before[index]) if qualified[index] and known_before[index] else None,
                "residual_change_mm": float(signed[index] - signed_before[index])
                if qualified[index] and known_before[index] else None,
                "classification": kind,
                "within_authorized_write_support": bool(support[index]) and not archive,
                "evidence_reason": ("native_same_layer_visible" if qualified[index] else
                                    "occluded_or_native_face_unwitnessed" if comparable[index] else
                                    "no_verified_corresponding_reference_in_scope"),
                "image_points": image_points(witness, image_rows) if witness is not None else []}

    representatives = []
    for selected, ranking in ((qualified & moved, movement), (remaining, signed), (over, -signed),
                              (clear & ~moved, movement), (marginal, np.abs(signed)), (uncertain, movement)):
        indices = np.flatnonzero(selected)
        if len(indices):
            index = int(indices[np.argmax(ranking[indices])])
            if index not in representatives:
                representatives.append(index)
    result["representative_points"] = [row(index) for index in representatives]
    if detail == "points":
        inspected = np.flatnonzero(in_scope)
        if len(inspected) <= MAX_POINT_ROWS:
            result["points"] = [row(index) for index in inspected]
        else:
            result["point_rows_unavailable"] = "registered_inspection_exceeds_point_reply_budget"
    result["work"] = {"actual_read_wall_ns": perf_counter_ns() - began, "forecast_used": False}
    return result
