"""Compare two authenticated native endpoints on the registered bilateral grid."""

from collections import Counter
from time import perf_counter_ns

import numpy as np

from .local_refine_opposite_eye import (_COVERAGE_MIN, _NUMERIC_MM, _PATCH_HEIGHT_MM, _SECTION_WIDTH_MM, _SIDES,
                                       _STEP_MM, _Budget, _Frame, _SceneRays, _Unknown, _block, _confirmed,
                                       _masks, _need, _section_result, _source)


def _scene(endpoint, frame, registration, reference, allowed, hard, scale_mm, budget, *, keep_blocks=False):
    subject = endpoint["subject"]
    blocks = [(None, _block(subject, material=True)),
              *((owner, _block(surface)) for owner, surface in endpoint["occluders"].items())]
    world, triangles, materials = blocks[0][1]
    polygons = np.asarray(subject["polygons"])
    _need(polygons.shape == (len(triangles),) and polygons.dtype.kind in "iu"
          and all(mask.dtype == np.dtype(bool) and mask.shape == (len(world),) for mask in (allowed, hard))
          and all(type(owner) is str and owner for owner in endpoint["occluders"]), "native_skin_scope_unverified")
    masks, adjacent = _masks(world, triangles, polygons, materials, registration, reference, frame, allowed, hard, scale_mm)
    budget.guard()
    return {"world": world, "triangles": triangles, "polygons": polygons, "materials": materials,
            "masks": masks, "adjacent": adjacent, "front": _SceneRays(blocks, frame.basis, adjacent, budget, scale_mm),
            "angles": {side: _SceneRays(blocks, frame.angle[side], adjacent, budget, scale_mm) for side in _SIDES},
            **({"blocks": blocks} if keep_blocks else {})}


def _visits(scene, side, points, scale_mm):
    return _confirmed(points, scene["front"], scene["angles"][side], scene["masks"][side],
                      scene["adjacent"], scale_mm, polygons=scene["polygons"])


def _reason(visits):
    return next((issue for hit, issue in visits if hit is None), None)


def _address(scene, hit):
    row, weights, point = hit
    return {**_source(row, scene["triangles"], scene["polygons"], scene["materials"], weights),
            "world": list(map(float, point))}


def _row_sources(scene, visits):
    return {key: _address(scene, visit[0]) for key, visit in zip(("nasal_end", "sample", "temporal_end"), visits, strict=True)}


def _row_height(visits, fraction, outward, scale_mm):
    a, b, c = (item[0][2] for item in visits)
    return float((b - ((1. - fraction) * a + fraction * c)) @ outward * scale_mm)


def _same_reference(before, current, first, second):
    """Bind the two differences to the same unchanged visible reference material point."""
    a, b = first[0], second[0]
    return (a is not None and b is not None and a[0] == b[0]
            and np.array_equal(before["world"][before["triangles"][a[0]]], current["world"][current["triangles"][b[0]]])
            and np.array_equal(a[1], b[1]) and np.array_equal(a[2], b[2]))


def _grid(scene, frame, u, v, scale_mm):
    traces, heights, visible, effective, reasons = {}, {}, {}, {}, {}
    for side in _SIDES:
        points = [frame.anchors[side] + (x * frame.toward_temple[side] + y * frame.up) / scale_mm
                  for y in v for x in u]
        visits = _visits(scene, side, points, scale_mm)
        ok = np.asarray([hit is not None for hit, _ in visits]).reshape(len(v), len(u))
        rays = [visits[start:start + len(u)] for start in range(0, len(visits), len(u))]
        usable = ok & ok[:, :1] & ok[:, -1:]
        values = np.zeros(ok.shape, dtype=np.float64)
        for row, column in zip(*np.nonzero(usable), strict=True):
            samples = (rays[row][0], rays[row][column], rays[row][-1])
            values[row, column] = _row_height(samples, float(column / (len(u) - 1)), frame.outward, scale_mm)
        traces[side], heights[side], visible[side], effective[side] = rays, values, ok, usable
        reasons[side] = dict(Counter(issue if issue else "measured" for _, issue in visits))
    return {"traces": traces, "heights": heights, "visible": visible["target"] & visible["reference"],
            "effective": effective["target"] & effective["reference"], "reasons": reasons}


def _coverage(visible, valid):
    count = int(valid.sum())
    total = int(valid.size)
    return {"valid": count, "missing_same_layer_or_visibility": int(total - visible.sum()),
            "missing_same_row_endpoints": int((visible & ~valid).sum()), "total": total, "fraction": count / total}


def _point_values(before, current, reference):
    return {"before_target_height_mm": before, "current_target_height_mm": current, "reference_height_mm": reference,
            "before_absolute_difference_mm": abs(before - reference), "current_absolute_difference_mm": abs(current - reference),
            "change_toward_reference_mm": abs(before - reference) - abs(current - reference)}


def _point_detail(u, v, change, visible, point, valid):
    measured = change[valid]
    _need(np.isfinite(measured).all(), "opposite_eye_point_change_not_finite")
    rows = np.full(valid.shape, "V", dtype=object)
    rows[visible] = "R"
    rows[point] = "E"
    rows[valid] = measured.tolist()
    return {"unit": "mm", "toward_temple_mm": u.tolist(), "up_mm": v.tolist(), "rows": rows.tolist(),
            "quantity": "change_toward_reference_mm", "alignment": "nominal_registered_alignment",
            "numeric_resolution_mm": _NUMERIC_MM,
            "reading": ("Rows follow up_mm and columns follow toward_temple_mm. Each number is the before minus "
                        "current absolute difference from the opposite eye in surface relief measured against the "
                        "same-row endpoint chord. Positive means closer and negative means farther. Magnitudes at "
                        "or below numeric_resolution_mm are within resolution. Zero is a measured value. Use the "
                        "separate representative checks for evidence across alignment variants."),
            "unknown_codes": {"V": "No common visible same-layer sample at this position.",
                              "R": "The visible reference material point differs between the saved drafts.",
                              "E": "The before and current comparisons lack verified same-row chord endpoints."}}


def _nominal_witness(previous, current, before_grid, current_grid, row, column):
    def sources(scene, grid, side):
        visits = grid["traces"][side][row]
        return _row_sources(scene, (visits[0], visits[column], visits[-1]))

    return {"before_target": sources(previous, before_grid, "target"), "current_target": sources(current, current_grid, "target"),
            "reference_at_both_endpoints": sources(previous, before_grid, "reference")}


def _reference_variants(scene, points, scale_mm):
    # Repeated positions have the same registered camera and immutable endpoint.
    keys = [tuple(point) for point in points]
    unique = list(dict.fromkeys(keys))
    visits = _visits(scene, "reference", unique, scale_mm)
    by_point = dict(zip(unique, visits, strict=True))
    return [by_point[key] for key in keys], len(unique)


def _sample_perturbations(previous, current, frame, positions, u, v, row, column, values, scale_mm, budget):
    x, y = float(u[column]), float(v[row])
    direction = frame.toward_temple["reference"]
    fraction = column / (len(u) - 1)
    probes = [frame.point(pixel) + (offset * direction + y * frame.up) / scale_mm
              for pixel in positions for offset in (u[0], x, u[-1])]
    evidence = {"status": "unknown", "tested": 0, "qualified": 0, "total": len(positions),
                "numeric_change_error_mm": 2 * _NUMERIC_MM,
                "registration_samples": "fixed_256_anchor_corners_and_25_mapped_positions"}
    try:
        before_hits, before_unique = _reference_variants(previous, probes, scale_mm)
        after_hits, after_unique = _reference_variants(current, probes, scale_mm)
        budget.guard()
    except _Unknown as error:
        return {**evidence, "reason": str(error)}
    evidence.update(tested=len(positions), unique_reference_rays={"before": before_unique, "current": after_unique})
    valid, failures = [], Counter()
    first_unknown = None
    for index, pixel in enumerate(positions):
        start = 3 * index
        before, after = before_hits[start:start + 3], after_hits[start:start + 3]
        issue = _reason(before) or _reason(after)
        if issue is None and not all(_same_reference(previous, current, a, b) for a, b in zip(before, after, strict=True)):
            issue = "reference_locus_changed_between_endpoints"
        if issue:
            failures[issue] += 1
            if first_unknown is None:
                first_unknown = {"variant_index": index, "reference_center_pixel": list(map(float, pixel)), "reason": issue}
            continue
        height = _row_height(before, fraction, frame.outward, scale_mm)
        variation = _point_values(values["before_target_height_mm"], values["current_target_height_mm"], height)
        valid.append((variation["change_toward_reference_mm"], index, variation))
    evidence.update(qualified=len(valid), unknown=len(positions) - len(valid), reasons=dict(failures))
    if first_unknown is not None:
        evidence["first_unknown"] = first_unknown
    if not valid:
        return {**evidence, "reason": "no_common_qualified_reference_variants"}

    def witness(item):
        _, index, variation = item
        return {"variant_index": index, "reference_center_pixel": list(map(float, positions[index])), **variation,
                "reference_at_both_endpoints": _row_sources(previous, before_hits[3 * index:3 * index + 3])}

    low = min(valid, key=lambda item: item[0])
    high = max(valid, key=lambda item: item[0])
    error = 2 * _NUMERIC_MM
    evidence.update(raw_sampled_change_mm=[low[0], high[0]],
                    with_numeric_error_mm=[low[0] - error, high[0] + error])
    if low[0] < -error and high[0] > error:
        return {**evidence, "status": "alignment_sensitive", "farther_witness": witness(low), "closer_witness": witness(high)}
    if len(valid) != len(positions):
        return {**evidence, "reason": "reference_not_verified_at_all_variants"}
    if low[0] > error:
        return {**evidence, "status": "stable_closer", "least_change_witness": witness(low)}
    if high[0] < -error:
        return {**evidence, "status": "stable_farther", "least_change_witness": witness(high)}
    return {**evidence, "reason": "sampled_change_not_separated_from_numeric_error"}


def _draft_section(scene, frame, seeds, scale_mm, budget):
    sections = {}
    keep = ("status", "center_sag_mm", "center_source", "nasal_half_maximum", "nasal_crest")
    for side in _SIDES:
        try:
            section = _section_result(scene["blocks"], scene["masks"][side], frame, side, seeds[side], scene["front"],
                                      scene["angles"][side], scene["adjacent"], scale_mm, scene["polygons"],
                                      scene["materials"], budget)
            sections[side] = {key: section[key] for key in keep}
        except _Unknown as error:
            sections[side] = {"status": "unknown", "reason": str(error), **error.details}
    target, reference = (sections[side] for side in ("target", "reference"))
    if all(side["status"] == "measured" for side in (target, reference)):
        sections["target_excess_sag_mm"] = target["center_sag_mm"] - reference["center_sag_mm"]
        high, opposite_high = target["nasal_half_maximum"], reference["nasal_half_maximum"]
        if high["status"] == opposite_high["status"] == "measured":
            sections["nasal_maximum_absolute_gap_mm"] = abs(high["outward_above_own_chord_mm"]
                                                           - opposite_high["outward_above_own_chord_mm"])
    return sections


def _paired_sections(old, new, frame, registration, reference, scale_mm, budget):
    start = perf_counter_ns()
    box_rows, face_rows = budget.box_rows, budget.face_rows
    seeds = {"target": registration["source_triangle"], "reference": reference["reference_registered_triangle"]}
    before, current = (_draft_section(scene, frame, seeds, scale_mm, budget) for scene in (old, new))
    change = {key: current[key] - before[key] for key in ("target_excess_sag_mm", "nasal_maximum_absolute_gap_mm")
              if key in before and key in current}
    high_before = before["target"].get("nasal_half_maximum", {})
    high_current = current["target"].get("nasal_half_maximum", {})
    if high_before.get("status") == high_current.get("status") == "measured":
        change["target_nasal_maximum_height_mm"] = (high_current["outward_above_own_chord_mm"]
                                                 - high_before["outward_above_own_chord_mm"])
    return {"status": "measured" if len(change) == 3 else "unknown", "before": before, "current": current,
            "current_minus_before": change, "width_mm": _SECTION_WIDTH_MM, "numeric_resolution_mm": _NUMERIC_MM,
            "meaning": ("Before is the configured comparison draft. Each eye uses its own full 7 mm endpoint chord. "
                        "Maxima include both nasal-half boundaries. Center sag is positive inward. "
                        "The height differences use this registered alignment and only the measured line."),
            "work": {"wall_ns": perf_counter_ns() - start, "ray_box_rows": budget.box_rows - box_rows,
                     "ray_candidate_faces": budget.face_rows - face_rows}}


def compare(before, current, registration, reference, *, allowed_vertices, protected_vertices, deadline_ns, binding=None,
            include_points=False, include_sections=False):
    """Return two sourced local comparisons, without authorizing observations as edits."""
    started = perf_counter_ns()
    budget = _Budget(deadline_ns)
    output = {"status": "unknown", "writes": 0, "requests_further_edit": False,
              **({"binding": binding} if binding is not None else {})}
    patch = {"status": "unknown", "width_mm": _SECTION_WIDTH_MM, "height_mm": _PATCH_HEIGHT_MM, "step_mm": _STEP_MM,
             "denominator": 377, "minimum_fraction": _COVERAGE_MIN, "numeric_resolution_mm": _NUMERIC_MM}
    output["patch"] = patch
    representatives = {"center": {"status": "unknown"}, "largest_nominal_decline": {"status": "unknown"}}
    output["representatives"] = representatives
    try:
        budget.guard()
        fields = ("triangles", "polygons", "triangle_loops", "material_slots", "matrix")
        _need(before["material_binding"] == current["material_binding"] and all(
            np.array_equal(before["subject"][key], current["subject"][key]) for key in fields),
            "native_bilateral_comparison_pose_or_skin_mapping_changed")
        scale_mm = float(registration["units_m"]) * 1000
        _need(np.isfinite(scale_mm) and scale_mm > 0 and float(reference["units_m"]) * 1000 == scale_mm
              and reference["target_registered_triangle"] == registration["source_triangle"], "native_registration_units_or_subject_mismatch")
        allowed, hard = np.asarray(allowed_vertices), np.asarray(protected_vertices)
        frame = _Frame(registration, reference)
        u = np.linspace(-_SECTION_WIDTH_MM / 2, _SECTION_WIDTH_MM / 2, round(_SECTION_WIDTH_MM / _STEP_MM) + 1)
        v = np.linspace(-_PATCH_HEIGHT_MM / 2, _PATCH_HEIGHT_MM / 2, round(_PATCH_HEIGHT_MM / _STEP_MM) + 1)
        old, new = (_scene(endpoint, frame, registration, reference, allowed, hard, scale_mm, budget,
                           keep_blocks=include_sections)
                    for endpoint in (before, current))
        orig, curr = (_grid(scene, frame, u, v, scale_mm) for scene in (old, new))
        old_ref, new_ref = (grid["traces"]["reference"] for grid in (orig, curr))
        stable_ref = np.asarray([[_same_reference(old, new, b, a) for b, a in zip(p, q, strict=True)]
                                 for p, q in zip(old_ref, new_ref, strict=True)])
        visible = orig["visible"] & curr["visible"]
        point = visible & stable_ref
        valid = orig["effective"] & curr["effective"] & point & stable_ref[:, :1] & stable_ref[:, -1:]
        report = _coverage(point, valid)
        enough = report["fraction"] >= _COVERAGE_MIN
        baseline, active = (grid["heights"]["target"] for grid in (orig, curr))
        shared = orig["heights"]["reference"]
        change = abs(baseline - shared) - abs(active - shared)
        closer = int(((change > _NUMERIC_MM) & valid).sum())
        farther = int(((change < -_NUMERIC_MM) & valid).sum())
        patch.update(status="covered_samples" if enough else "unknown", reason="sampled_grid_only" if enough
                     else "insufficient_common_coverage", before=_coverage(orig["visible"], orig["effective"]),
                     current=_coverage(curr["visible"], curr["effective"]), common=report,
                     nominal={"closer": closer, "farther": farther, "within_numeric_resolution": report["valid"] - closer - farther},
                     side_sample_outcomes={"before": orig["reasons"], "current": curr["reasons"]})
        positions = frame.variants()
        middle = (len(v) // 2, len(u) // 2)
        selection = {"center": middle}
        eligible = valid.copy()
        eligible[:, (0, -1)] = False
        eligible[middle] = False
        indexes = np.flatnonzero(eligible)
        if len(indexes):
            row, column = np.unravel_index(indexes[np.argmin(change.ravel()[indexes])], eligible.shape)
            if change[row, column] < -_NUMERIC_MM:
                selection["largest_nominal_decline"] = (row, column)
            else:
                representatives["largest_nominal_decline"] = {"status": "no_decline_above_numeric_resolution", "eligible_samples": len(indexes)}
        else:
            representatives["largest_nominal_decline"] = {"status": "unknown", "reason": "no_common_noncenter_interior_samples"}
        for name, (row, column) in selection.items():
            if not valid[row, column]:
                representatives[name] = {"status": "unknown", "reason": "registered_position_or_chord_unverified"}
                continue
            values = _point_values(float(baseline[row, column]), float(active[row, column]), float(shared[row, column]))
            representatives[name] = {"status": "nominal_measured", "toward_temple_mm": float(u[column]), "up_mm": float(v[row]),
                                     "nominal": values, "source": _nominal_witness(old, new, orig, curr, row, column),
                                     "perturbations": _sample_perturbations(old, new, frame, positions, u, v, row, column,
                                                                             values, scale_mm, budget)}
        budget.check_deadline()
        if include_points:
            format_start = perf_counter_ns()
            detail = _point_detail(u, v, change, visible, point, valid)
            format_wall = perf_counter_ns() - format_start
            budget.check_deadline()
            output.update(point_detail=detail, point_detail_format_wall_ns=format_wall)
        if include_sections:
            sections = _paired_sections(old, new, frame, registration, reference, scale_mm, budget)
            budget.check_deadline()
            output["section_comparison"] = sections
        output["status"] = "sampled" if report["valid"] else "unknown"
    except (ArithmeticError, IndexError, KeyError, TypeError, ValueError) as error:
        output["reason"] = str(error)[:160]
    return {**output, "wall_ns": perf_counter_ns() - started,
            "work": {"ray_box_rows": budget.box_rows, "ray_candidate_faces": budget.face_rows}}
