"""Redistribute a verified visible lift using its own target section and mesh edges."""
from fractions import Fraction
from time import perf_counter_ns

import numpy as np

from .local_refine_opposite_eye import (_FIRST_LAYER_MM, _NUMERIC_MM, _SECTION_WIDTH_MM,
                                       _Budget, _Frame, _SceneRays, _confirmed, _edge_index, _skin_neighbours)
from .local_refine_profile import _Unknown, _block, _dual, _section


_SOLVE_MARGIN_MM = .0005
_CONSTRAINT_RESIDUAL_MM = .00002
_SWEEPS = 4500
_GRAPH_WEIGHT = 2.0


def _need(condition, reason):
    if not condition:
        raise ValueError("local_refine_center_nose_" + reason)


def _fraction(value):
    return Fraction(float(value))


def _target_section(endpoint, registration, reference, allowed, protected, deadline_ns):
    frame = _Frame(registration, reference)
    subject = endpoint["subject"]
    blocks = [(None, _block(subject, material=True)),
              *((name, _block(layer)) for name, layer in endpoint["occluders"].items())]
    world, triangles, material = blocks[0][1]
    polygons = np.asarray(subject["polygons"])
    seed = registration["source_triangle"]
    _need(reference["target_registered_triangle"] == seed and 0 <= seed < len(triangles)
          and triangles[seed].tolist() == registration["source_vertices"]
          and int(polygons[seed]) == registration["source_polygon"], "registered_target_mapping_unverified")
    mask = allowed[triangles].all(axis=1) & ~protected[triangles].any(axis=1)
    mask &= material == reference["target_material_slot"]
    _need(mask[seed], "target_section_outside_original_skin")
    scale = float(registration["units_m"]) * 1000
    scale_exact = Fraction(str(scale))
    half = Fraction(str(_SECTION_WIDTH_MM / 2)) / scale_exact
    outward, anchor = frame.outward, frame.anchors["target"]
    along = frame.toward_temple["target"]
    budget = _Budget(deadline_ns)
    budget.guard()
    try:
        read, spans = _section(blocks, mask, _dual(along, frame.up, outward), tuple(map(_fraction, anchor)),
                               half, outward, scale_exact, Fraction(str(_FIRST_LAYER_MM)) / scale_exact, seed)
        adjacent = _skin_neighbours(_edge_index(triangles))
        first = _SceneRays(blocks, frame.basis, adjacent, budget, scale)
        angle = _SceneRays(blocks, frame.angle["target"], adjacent, budget, scale)
        probe = [((lo + hi) / 2, span.face) for lo, hi, span in spans]
        probe.extend((t, receipt["source_triangle"]) for t, receipt in zip((-half, 0, half), read["landmarks"], strict=True))
        for (_, native), (hit, issue) in zip(probe, _confirmed([anchor + float(t) * along for t, _ in probe],
                    first, angle, mask, adjacent, scale, polygons=polygons), strict=True):
            _need(not issue and (hit[0] == native or hit[0] in adjacent[native]), "target_section_angle_unverified")
    except _Unknown as error:
        raise ValueError("local_refine_center_nose_target_section_unverified:" + str(error)) from error
    return {"read": read, "spans": spans, "half": half, "scale": scale_exact, "outward": outward, "world": world}


def _height(section, offset):
    span = next((span for left, right, span in section["spans"] if left <= offset <= right), None)
    _need(span is not None, "target_section_point_uncovered")
    read = section["read"]
    left, right = read["chord_endpoint_depths_mm"]
    chord = left + (right - left) * float((offset + section["half"]) / (2 * section["half"]))
    depth = float(span.depth(offset) * section["scale"])
    return depth - chord, span.vertices, tuple(map(float, span.address(offset)))


def _knots(section):
    return sorted({left for left, _, _ in section["spans"]} | {section["half"]})


def _crest(section):
    return max(((offset, _height(section, offset)[0]) for offset in _knots(section) if offset < 0),
               key=lambda pair: (pair[1], pair[0]))


def _peak_detail(section):
    nasal_offset, nasal = _crest(section)
    highest_offset, highest = max(((offset, _height(section, offset)[0]) for offset in _knots(section)),
                                  key=lambda pair: (pair[1], pair[0]))
    read = section["read"]
    return {"center_sag_mm": read["center_sag_mm"], "center_outward_depth_mm": read["center_outward_depth_mm"],
            "chord_endpoint_depths_mm": read["chord_endpoint_depths_mm"], "landmarks": read["landmarks"],
            "nasal_crest_mm": nasal, "nasal_crest_offset_mm": float(nasal_offset * section["scale"]),
            "highest_relative_height_mm": highest, "highest_offset_mm": float(highest_offset * section["scale"]),
            "lowest_relative_height_mm": read["lowest_relative_height_mm"], "lowest_offset_mm": read["lowest_offset_mm"],
            "first_surface_intervals": read["verified_full_intervals"]}


def _project_smooth(rows, limits, equality, smoothing, deadline_ns):
    """Dykstra projections in a metric penalizing both amount and edge gradients of the reduction."""
    lower = np.linalg.cholesky(smoothing)
    normals = np.linalg.solve(lower, np.asarray(rows).T).T
    limits = np.asarray(limits)
    scale = np.linalg.norm(normals, axis=1)
    static = scale == 0
    _need(np.all(limits[static] >= 0) and (not static[equality] or limits[equality] == 0), "infeasible_static_constraints")
    if not static[equality]:
        equality = np.count_nonzero(~static[:equality])
    else:
        equality = -1
    normals = normals[~static]
    scale = scale[~static]
    limits = limits[~static] / scale
    normals /= scale[:, None]
    dual = np.zeros(len(limits))
    current = np.zeros(smoothing.shape[0])
    for sweep in range(_SWEEPS):
        _need(perf_counter_ns() < deadline_ns, "deadline")
        for index, normal in enumerate(normals):
            correction = float(normal @ current) - limits[index] + dual[index]
            if index != equality:
                correction = max(correction, 0.)
            current += (dual[index] - correction) * normal
            dual[index] = correction
        if sweep % 16 == 0 or sweep == _SWEEPS - 1:
            residual = (normals @ current - limits) * scale
            if equality >= 0:
                residual[equality] = abs(residual[equality])
            if np.max(residual, initial=0.) <= _CONSTRAINT_RESIDUAL_MM:
                return np.linalg.solve(lower.T, current), sweep + 1
    raise ValueError("local_refine_center_nose_no_verified_feasible_reduction")


def _matching_endpoints(original, *drafts):
    subject = ("triangles", "polygons", "triangle_loops", "material_slots", "matrix")
    surround = ("world", "triangles", "polygons", "triangle_loops", "matrix")
    for draft in drafts:
        _need(original["material_binding"] == draft["material_binding"]
              and all(np.array_equal(original["subject"][field], draft["subject"][field]) for field in subject)
              and original["occluders"].keys() == draft["occluders"].keys()
              and all(np.array_equal(surface[field], draft["occluders"][name][field])
                      for name, surface in original["occluders"].items() for field in surround),
              "input_pose_or_native_visibility_changed")


def solve(original, subtle, light, registration, reference, *, light_delta, allowed_vertices, protected_vertices,
          edges, lengths, max_slope, deadline_ns):
    """Return funded world displacements and constraints, with zero change outside the old lift."""
    _matching_endpoints(original, subtle, light)
    allowed, protected = np.asarray(allowed_vertices, dtype=bool), np.asarray(protected_vertices, dtype=bool)
    base, low, high = [_target_section(state, registration, reference, allowed, protected, deadline_ns)
                       for state in (original, subtle, light)]
    delta = np.asarray(light_delta, dtype=float)
    scaled = float(high["scale"])
    lightward = delta @ high["outward"] * scaled
    moving = np.any(delta != 0., axis=1)
    _need(delta.shape == base["world"].shape and np.isfinite(delta).all() and np.any(moving)
          and np.all(~moving | (allowed & ~protected)) and np.all(lightward[moving] > 0)
          and np.max(np.linalg.norm(delta - (lightward / scaled)[:, None] * high["outward"], axis=1)) < 1e-9
          and np.max(np.linalg.norm(high["world"] - base["world"] - delta, axis=1)) * scaled <= _SOLVE_MARGIN_MM
          and np.array_equal(low["world"][~moving], base["world"][~moving]), "old_visible_lift_identity_unverified")
    fixed = {vertex for mark in high["read"]["landmarks"] for vertex, weight in
             zip(mark["source_vertices"], mark["barycentric"], strict=True) if weight != 0.}
    free = np.array([vertex for vertex in np.flatnonzero(moving) if vertex not in fixed], dtype=np.intp)
    _need(0 < len(free) <= 256, "bounded_free_support_missing")
    column = np.full(len(moving), -1, dtype=np.intp)
    column[free] = np.arange(len(free))

    def row_at(offset):
        height, vertices, weights = _height(high, offset)
        row = np.zeros(len(free))
        for vertex, weight in zip(vertices, weights, strict=True):
            if column[vertex] >= 0:
                row[column[vertex]] += weight
        return height, row

    crest_offset, crest_height = _crest(low)
    height, anchor = row_at(crest_offset)
    rows, limits = [anchor], [height - crest_height]
    eye = np.eye(len(free))
    rows.extend(eye)
    limits.extend(lightward[free])
    rows.extend(-eye)
    limits.extend(np.zeros(len(free)))
    min_height = high["read"]["lowest_relative_height_mm"] - _NUMERIC_MM + _SOLVE_MARGIN_MM
    for offset in _knots(high):
        value, row = row_at(offset)
        rows.append(row)
        limits.append(value - min_height)
        if offset < 0:
            rows.append(-row)
            limits.append(crest_height - value)
    lengths = np.asarray(lengths, dtype=float)
    incident = (column[edges] >= 0).any(axis=1)
    physical_lengths = lengths[incident] * 1000.
    _need(len(physical_lengths) and np.all(np.isfinite(physical_lengths)) and np.all(physical_lengths > 0.),
          "native_neighbour_edges_unverified")
    typical = float(np.median(physical_lengths))
    smoothing = eye.copy()
    for (a, b), length in zip(edges[incident], physical_lengths, strict=True):
        row = np.zeros(len(free))
        if column[a] >= 0:
            row[column[a]] += 1.
        if column[b] >= 0:
            row[column[b]] -= 1.
        difference = lightward[a] - lightward[b]
        edge_limit = max_slope * length
        rows.extend((row, -row))
        limits.extend((edge_limit + difference, edge_limit - difference))
        smoothing += _GRAPH_WEIGHT * min(4., typical / length) ** 2 * np.outer(row, row)
    reduction, sweeps = _project_smooth(rows, limits, 0, smoothing, deadline_ns)
    reduction = np.clip(reduction, 0., lightward[free])
    result = delta.copy()
    result[free] *= (1. - reduction / lightward[free])[:, None]
    return result, {"status": "projected_within_original_visible_lift", "free_vertices": len(free),
                    "unchanged_landmark_vertices": len(fixed), "constraints": len(rows), "solver_sweeps": sweeps,
                    "source": {"original": _peak_detail(base), "subtle": _peak_detail(low), "light": _peak_detail(high)}}


def _dihedral_guard(original, subtle, light, candidate):
    base = original["subject"]
    triangles = base["triangles"]
    moving = np.any(light["subject"]["world"] != base["world"], axis=1)
    affected = moving[triangles].any(axis=1)
    rows, source_edges = [], []
    skipped = 0
    for edge, owners in _edge_index(triangles).items():
        if not any(affected[face] for face, _, _ in owners):
            continue
        if len(owners) != 2 or owners[0][1:] != owners[1][:0:-1]:
            skipped += 1
            continue
        rows.append((owners[0][0], owners[1][0]))
        source_edges.append(edge)
    _need(rows, "native_dihedral_neighbours_unverified")
    pairs = np.asarray(rows, dtype=np.intp)
    faces = triangles[pairs]

    def angles(state):
        points = state["subject"]["world"][faces]
        normals = np.cross(points[:, :, 1] - points[:, :, 0], points[:, :, 2] - points[:, :, 0])
        sizes = np.linalg.norm(normals, axis=2)
        _need(np.all(np.isfinite(sizes)) and np.all(sizes > 0.), "native_dihedral_degenerate")
        left, right = (normals / sizes[:, :, None]).transpose(1, 0, 2)
        return np.degrees(np.arctan2(np.linalg.norm(np.cross(left, right), axis=1), np.sum(left * right, axis=1)))

    start = angles(original)
    low, high, actual = (np.abs(angles(state) - start) for state in (subtle, light, candidate))
    maximum = float(max(low.max(), high.max()))
    worst = int(np.argmax(actual))
    return {"pass": bool(actual[worst] <= maximum + 1e-8), "reference_limit_degrees": maximum,
            "maximum_change_degrees": float(actual[worst]), "neighbor_pairs": len(rows),
            "unverified_boundary_or_nonmanifold_edges": skipped,
            "worst_edge": source_edges[worst], "worst_faces": pairs[worst].tolist()}


def verify_candidate(original, subtle, light, candidate, registration, reference, *, allowed_vertices,
                     protected_vertices, deadline_ns):
    """Check actual candidate geometry in the same source and views, even if the LP predicted it."""
    _matching_endpoints(original, subtle, light, candidate)
    allowed, protected = np.asarray(allowed_vertices, dtype=bool), np.asarray(protected_vertices, dtype=bool)
    before, subtle_line, light_line, actual = [_target_section(state, registration, reference, allowed, protected, deadline_ns)
                                               for state in (original, subtle, light, candidate)]
    base_crest, _ = _crest(before)
    wanted, got = _peak_detail(light_line), _peak_detail(actual)
    wanted_peak = _crest(subtle_line)[1]
    anchor = np.asarray(registration["barycentric"], dtype=float)
    center = registration["source_vertices"]
    outward_error = abs(float(anchor @ (actual["world"][center] - light_line["world"][center]) @ actual["outward"]))
    outward_error *= float(actual["scale"])
    checks = {"light_center_sag": abs(got["center_sag_mm"] - wanted["center_sag_mm"]) <= _NUMERIC_MM,
              "light_center_material_depth": outward_error <= _NUMERIC_MM,
              "light_chord_endpoints": all(abs(a-b) <= _NUMERIC_MM for a, b in
                                           zip(got["chord_endpoint_depths_mm"], wanted["chord_endpoint_depths_mm"], strict=True)),
              "subtle_nasal_crest": abs(got["nasal_crest_mm"] - wanted_peak) <= _NUMERIC_MM,
              "no_deeper_than_light": got["lowest_relative_height_mm"] >= wanted["lowest_relative_height_mm"] - _NUMERIC_MM}
    dihedral = _dihedral_guard(original, subtle, light, candidate)
    checks["original_dihedral_ceiling"] = dihedral["pass"]
    old_height, old_face, old_weights = _height(before, base_crest)
    fixed_point = {"offset_mm": float(base_crest * before["scale"]), "vertices": old_face, "barycentric": old_weights,
                   "original_relative_height_mm": old_height, "actual_relative_height_mm": _height(actual, base_crest)[0],
                   "original_material_outward_motion_mm": float(np.asarray(old_weights) @
                      (actual["world"][list(old_face)] - before["world"][list(old_face)]) @ before["outward"]) * float(before["scale"])}
    return {"status": "pass" if all(checks.values()) else "unknown", "checks": checks, "actual": got,
            "original_nasal_crest_site": fixed_point, "center_material_depth_difference_mm": outward_error,
            "native_dihedral": dihedral}
