"""Deterministic, array-only public fitting model for M6-CONSTRAINED-REPAIR-015.

No paths, reference geometry, image pixels, Blender, or scoring code are used here.
The caller supplies one condition's current geometry and its public localization.
"""

from __future__ import annotations

import math
import time

import numpy as np
from scipy.optimize import least_squares


POWERS = tuple((i, j) for i in range(4) for j in range(4 - i))
NEAR_RADIUS = 6.5
FIT_RADIUS = 6.0
FIT_HALF_HEIGHT = 1.0
OUTER_RADIUS = 3.0
TAPER_INNER = 3.0
TAPER_OUTER = 6.0
ANGLE_SCALE = math.pi / 6.0
MAX_NFEV = 500
TOLERANCE = 1e-10
EPSILON = 1e-12


def public_model_spec() -> dict:
    """Return the fixed preregistration values, without inspecting an input."""
    return dict(
        model="015_cubic_negative_elliptical_gaussian_v1",
        coordinates="current-geometry PCA; centered at a public source anchor; divided by local_scale",
        pca_orientation="area-weighted current context winding normal; leading tangent largest absolute component positive; second tangent=n cross tangent",
        polynomial_powers=[list(p) for p in POWERS], variables=15,
        model_height="cubic(x,y) - a*exp(-0.5*(((x-cx)/sx)^2+((y-cy)/sy)^2))",
        data_residual="(model_height-current_z)/sqrt(number_of_fit_rows)",
        motion="+local_scale*a*Gaussian*taper(radius)*PCA_normal on editable IDs only",
        taper="1 for r<=3; 1-10t^3+15t^4-6t^5, t=(r-3)/3, for 3<r<6; zero for r>=6",
        hard_small_motion_threshold=None,
        hard_threshold_reason="A continuous taper keeps the angle residual and returned candidate identical.",
        near_radius_over_scale=NEAR_RADIUS, fit_radius_over_scale=FIT_RADIUS,
        fit_half_height_over_scale=FIT_HALF_HEIGHT, outer_radius_over_scale=OUTER_RADIUS,
        initial_center=[0.0, 0.0], initial_widths=[1.2, 1.2], initial_amplitude=0.18,
        center_bounds=[-1.0, 1.0], width_bounds=[0.4, 2.5], amplitude_bounds=[0.0, 0.4],
        initialization="outer cubic least squares; if fewer than 10 rows or rank<10 use max(10,ceil(fit_count/2)) farthest radial fit rows; retain least-norm coefficients and report rank",
        minimum_fit_rows_exclusive=15,
        angular_residual="sqrt(lambda)*atan2(sin(theta_candidate-theta_current),cos(theta_candidate-theta_current))/(pi/6)",
        angle_scale_radians=ANGLE_SCALE, registered_weights=dict(A=0.0, B=1.0),
        dihedral="edge directed from lower source ID to higher; atan2(t dot (n_left cross n_right), n_left dot n_right); left face contains the directed edge",
        solver=dict(method="trf", jac="2-point", ftol=TOLERANCE, xtol=TOLERANCE,
                    gtol=TOLERANCE, max_nfev=MAX_NFEV, x_scale="jac", loss="linear"),
        diagnostic="Only caller-authorized after main seal: same model and lambda; Gaussian masked in data/output outside supplied support; anchor nearest support centroid on current geometry, tie lowest source ID.",
    )


def _ids(values, label: str) -> np.ndarray:
    result = np.asarray(values)
    if result.ndim != 1 or not np.issubdtype(result.dtype, np.integer):
        raise ValueError(label + "_requires_1D_integer_source_ids")
    result = result.astype(np.int64, copy=False)
    if len(np.unique(result)) != len(result):
        raise ValueError(label + "_contains_duplicate_source_ids")
    return result


def _row_ids(ids: np.ndarray, lookup: dict, label: str) -> np.ndarray:
    try:
        return np.asarray([lookup[int(value)] for value in ids], dtype=np.int64)
    except KeyError as exc:
        raise ValueError(label + "_source_id_not_in_mesh") from exc


def _geometry(vertices_world, faces, source_ids):
    vertices = np.asarray(vertices_world, dtype=np.float64)
    triangles = np.asarray(faces)
    ids = _ids(source_ids, "source_ids")
    if vertices.shape != (len(ids), 3) or not np.isfinite(vertices).all():
        raise ValueError("finite_N_by_3_world_vertices_required")
    if (triangles.ndim != 2 or triangles.shape[1] != 3
            or not np.issubdtype(triangles.dtype, np.integer)):
        raise ValueError("faces_require_integer_triangle_row_indices")
    triangles = triangles.astype(np.int64, copy=False)
    if not len(triangles) or (triangles < 0).any() or (triangles >= len(ids)).any():
        raise ValueError("triangle_row_index_out_of_range")
    if np.any(np.sort(triangles, axis=1)[:, 1:] == np.sort(triangles, axis=1)[:, :-1]):
        raise ValueError("triangle_has_repeated_vertex")
    return vertices, triangles, ids, {int(value): row for row, value in enumerate(ids)}


def _edge_faces(faces, source_ids, marked_edge_source_ids):
    edge = _ids(marked_edge_source_ids, "marked_edge")
    if len(edge) != 2:
        raise ValueError("exactly_two_marked_edge_source_ids_required")
    first, second = sorted(int(value) for value in edge)
    hits = []
    for row, tri in enumerate(source_ids[faces]):
        for k in range(3):
            if {int(tri[k]), int(tri[(k + 1) % 3])} == {first, second}:
                hits.append((row, int(tri[k]) == first))
    if len(hits) != 2 or hits[0][1] == hits[1][1]:
        raise ValueError("marked_edge_requires_two_oppositely_wound_incident_faces")
    left = next(row for row, forward in hits if forward)
    right = next(row for row, forward in hits if not forward)
    lookup = {int(value): row for row, value in enumerate(source_ids)}
    return (lookup[first], lookup[second]), (left, right)


def _angle(vertices, faces, edge_rows, face_rows) -> float:
    first, second = edge_rows
    tangent = vertices[second] - vertices[first]
    length = np.linalg.norm(tangent)
    corners = vertices[faces[list(face_rows)]]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    norms = np.linalg.norm(normals, axis=1)
    if length <= EPSILON or np.any(norms <= EPSILON * max(length * length, np.finfo(float).tiny)):
        raise ValueError("marked_edge_or_incident_face_is_degenerate")
    normals = normals / norms[:, None]
    tangent = tangent / length
    return float(np.arctan2(np.dot(tangent, np.cross(normals[0], normals[1])),
                           np.clip(np.dot(normals[0], normals[1]), -1.0, 1.0)))


def dihedral_angle(vertices_world, faces, source_ids, marked_edge_source_ids) -> float:
    """Measure the registered oriented angle using triangle row indices."""
    vertices, triangles, ids, _ = _geometry(vertices_world, faces, source_ids)
    edge_rows, face_rows = _edge_faces(triangles, ids, marked_edge_source_ids)
    return _angle(vertices, triangles, edge_rows, face_rows)


def _wrapped(value):
    return float(np.arctan2(np.sin(value), np.cos(value)))


def _basis(vertices, faces, context_rows, center, scale):
    distances = np.linalg.norm((vertices[context_rows] - center) / scale, axis=1)
    near = context_rows[distances < NEAR_RADIUS]
    if len(near) < 3:
        raise ValueError("insufficient_public_context_for_PCA")
    values = (vertices[near] - vertices[near].mean(axis=0)) / scale
    _, singular, basis = np.linalg.svd(values, full_matrices=False)
    if singular[1] <= EPSILON * max(singular[0], 1.0):
        raise ValueError("public_context_has_no_two_dimensional_PCA_span")
    face_mask = np.isin(faces, context_rows).all(axis=1)
    selected = vertices[faces[face_mask]]
    area_normals = np.cross(selected[:, 1] - selected[:, 0], selected[:, 2] - selected[:, 0])
    hint = area_normals.sum(axis=0)
    if not len(selected) or np.linalg.norm(hint) <= EPSILON * max(float(np.linalg.norm(area_normals, axis=1).sum()), scale * scale):
        raise ValueError("public_context_winding_normal_is_undefined")
    hint /= np.linalg.norm(hint)
    normal = basis[2].copy()
    alignment = float(np.dot(normal, hint))
    if abs(alignment) <= EPSILON:
        raise ValueError("PCA_normal_orientation_is_ambiguous")
    if alignment < 0:
        normal *= -1
    tangent = basis[0].copy()
    if tangent[int(np.argmax(np.abs(tangent)))] < 0:
        tangent *= -1
    second = np.cross(normal, tangent)
    second /= np.linalg.norm(second)
    oriented = np.asarray([tangent, second, normal])
    return oriented, dict(near_rows=near.tolist(), singular_values=singular.tolist(),
                          orientation_hint=hint.tolist(), basis=oriented.tolist())


def _taper(radius):
    result = np.ones_like(radius)
    result[radius >= TAPER_OUTER] = 0.0
    middle = (radius > TAPER_INNER) & (radius < TAPER_OUTER)
    t = (radius[middle] - TAPER_INNER) / (TAPER_OUTER - TAPER_INNER)
    result[middle] = 1 - 10 * t**3 + 15 * t**4 - 6 * t**5
    return result


def _gaussian(parameters, coordinates):
    cx, cy, sx, sy, amplitude = parameters[-5:]
    return amplitude * np.exp(-0.5 * (((coordinates[:, 0] - cx) / sx)**2
                                     + ((coordinates[:, 1] - cy) / sy)**2))


def solve_fit(vertices_world, faces, source_ids, *, editable_source_ids,
              context_source_ids, center_source_id, marked_edge_source_ids,
              local_scale, zero_image_signal, angular_weight=0.0,
              diagnostic_support_ids=None) -> dict:
    """Solve one condition once; arrays and faces use the current mesh only.

    ``faces`` contains vertex row indices, not source IDs. Returned displacement
    rows follow ``editable_source_ids`` exactly. The optional support is solely
    for the externally authorized, post-seal localization diagnostic.
    """
    started, cpu = time.perf_counter(), time.process_time()
    vertices, triangles, ids, lookup = _geometry(vertices_world, faces, source_ids)
    editable = _ids(editable_source_ids, "editable")
    context = _ids(context_source_ids, "context")
    edit_rows = _row_ids(editable, lookup, "editable")
    context_rows = _row_ids(context, lookup, "context")
    context_rows = context_rows[np.argsort(ids[context_rows], kind="stable")]
    if not len(editable) or not len(context):
        raise ValueError("nonempty_editable_and_public_context_required")
    if not isinstance(zero_image_signal, (bool, np.bool_)):
        raise ValueError("zero_image_signal_requires_boolean")
    scale = float(local_scale)
    weight = float(angular_weight)
    if not np.isfinite(scale) or scale <= 0 or weight not in (0.0, 1.0):
        raise ValueError("positive_local_scale_and_registered_angular_weight_required")
    if not isinstance(center_source_id, (int, np.integer)) or int(center_source_id) not in lookup:
        raise ValueError("public_center_source_id_not_in_mesh")
    edge_rows, face_rows = _edge_faces(triangles, ids, marked_edge_source_ids)
    marker_rows = np.unique(triangles[list(face_rows)])
    if not np.isin(marker_rows, edit_rows).all():
        raise ValueError("marked_edge_and_both_incident_faces_must_be_editable")
    angle_current = _angle(vertices, triangles, edge_rows, face_rows)
    center_id = int(center_source_id)
    support = None
    support_mask = np.ones(len(ids), dtype=bool)
    if diagnostic_support_ids is not None:
        support = _ids(diagnostic_support_ids, "diagnostic_support")
        support_rows = _row_ids(support, lookup, "diagnostic_support")
        if not len(support) or not np.isin(support_rows, edit_rows).all():
            raise ValueError("diagnostic_support_must_be_nonempty_and_editable")
        centroid = vertices[support_rows].mean(axis=0)
        squared = np.sum((vertices[support_rows] - centroid)**2, axis=1)
        winner = np.lexsort((support, squared))[0]
        center_id = int(support[winner])
        support_mask = np.zeros(len(ids), dtype=bool)
        support_mask[support_rows] = True
    diagnostics = dict(public_center_source_id=int(center_source_id), center_source_id=center_id,
        local_scale=scale, diagnostic=support is not None,
        diagnostic_support_ids=None if support is None else support.tolist(),
        source_point_count=len(ids), editable_point_count=len(editable), context_point_count=len(context))
    base = dict(status="failed", failure_reasons=[], source_ids=ids.tolist(), I_ids=editable.tolist(),
        mode="displacements_world",
        displacements_world=np.zeros((len(editable), 3)).tolist(), candidate_vertices_world=vertices.tolist(),
        parameters=None, initial_parameters=None, bounds=None,
        marked_angle_current_rad=angle_current, marked_angle_candidate_rad=angle_current,
        wrapped_marked_angle_change_rad=0.0, residuals_data_dimensionless=[],
        residual_angular_dimensionless=0.0, objective=0.0, optimizer=None,
        diagnostics=diagnostics, specification=public_model_spec(), angular_weight=weight)

    def finish():
        diagnostics.update(wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu)
        return base

    if zero_image_signal:
        base["status"] = "zero_signal"
        diagnostics.update(reason="public_reference_current_zero_image_signal", solver_called=False,
                           moved_source_ids=[], moved_source_id_count=0)
        return finish()
    center = vertices[lookup[center_id]]
    try:
        basis, pca = _basis(vertices, triangles, context_rows, center, scale)
    except ValueError as exc:
        base["failure_reasons"].append(str(exc))
        return finish()
    coordinates = ((vertices - center) / scale) @ basis.T
    radius = np.linalg.norm(coordinates[:, :2], axis=1)
    fit_rows = context_rows[(radius[context_rows] < FIT_RADIUS)
                            & (np.abs(coordinates[context_rows, 2]) < FIT_HALF_HEIGHT)]
    # Source order fixes every reduction and radial tie, independent of caller ROI order.
    fit_rows = fit_rows[np.argsort(ids[fit_rows], kind="stable")]
    design = np.column_stack([coordinates[:, 0]**i * coordinates[:, 1]**j for i, j in POWERS])
    diagnostics.update(pca=pca, fit_source_ids=ids[fit_rows].tolist(), fit_count=len(fit_rows))
    if len(fit_rows) <= 15:
        base["failure_reasons"].append("joint_fit_requires_more_than_15_data_rows")
        return finish()
    outer = fit_rows[radius[fit_rows] > OUTER_RADIUS]
    outer_rank = int(np.linalg.matrix_rank(design[outer])) if len(outer) else 0
    initialization_rows = outer
    fallback = len(outer) < 10 or outer_rank < 10
    if fallback:
        count = min(len(fit_rows), max(10, math.ceil(len(fit_rows) / 2)))
        order = np.lexsort((ids[fit_rows], -radius[fit_rows]))
        initialization_rows = fit_rows[order[:count]]
        initialization_rows = initialization_rows[np.argsort(ids[initialization_rows], kind="stable")]
    coefficient, _, initialization_rank, _ = np.linalg.lstsq(
        design[initialization_rows], coordinates[initialization_rows, 2], rcond=None)
    initial = np.r_[coefficient, 0.0, 0.0, 1.2, 1.2, 0.18]
    lower = np.r_[np.full(10, -np.inf), -1.0, -1.0, 0.4, 0.4, 0.0]
    upper = np.r_[np.full(10, np.inf), 1.0, 1.0, 2.5, 2.5, 0.4]
    # JSON receipts spell unbounded polynomial entries as null.
    base.update(initial_parameters=initial.tolist(), bounds=dict(
        lower=[None if not np.isfinite(v) else float(v) for v in lower],
        upper=[None if not np.isfinite(v) else float(v) for v in upper]))
    diagnostics.update(outer_source_ids=ids[outer].tolist(), outer_count=len(outer), outer_rank=outer_rank,
        initialization_source_ids=ids[initialization_rows].tolist(),
        initialization_rank=int(initialization_rank), initialization_fallback=fallback,
        fit_cubic_rank=int(np.linalg.matrix_rank(design[fit_rows])), solver_called=True)
    taper = _taper(radius)
    calls = 0

    def candidate(parameters):
        gaussian = _gaussian(parameters, coordinates) * support_mask
        motion = np.zeros_like(vertices)
        motion[edit_rows] = scale * (gaussian[edit_rows] * taper[edit_rows])[:, None] * basis[2]
        return gaussian, vertices + motion, motion

    def residual(parameters):
        nonlocal calls
        calls += 1
        gaussian, actual, _ = candidate(parameters)
        data = (design[fit_rows] @ parameters[:10] - gaussian[fit_rows]
                - coordinates[fit_rows, 2]) / math.sqrt(len(fit_rows))
        if weight == 0.0:
            return data
        change = _wrapped(_angle(actual, triangles, edge_rows, face_rows) - angle_current)
        return np.r_[data, math.sqrt(weight) * change / ANGLE_SCALE]

    try:
        result = least_squares(residual, initial, bounds=(lower, upper), method="trf", jac="2-point",
                               ftol=TOLERANCE, xtol=TOLERANCE, gtol=TOLERANCE,
                               max_nfev=MAX_NFEV, x_scale="jac", loss="linear")
        gaussian, actual, motion = candidate(result.x)
        angle_after = _angle(actual, triangles, edge_rows, face_rows)
        change = _wrapped(angle_after - angle_current)
        data = (design[fit_rows] @ result.x[:10] - gaussian[fit_rows]
                - coordinates[fit_rows, 2]) / math.sqrt(len(fit_rows))
        angular = math.sqrt(weight) * change / ANGLE_SCALE
        finite = np.isfinite(result.x).all() and np.isfinite(actual).all() and np.isfinite(data).all()
        if not result.success:
            base["failure_reasons"].append("optimizer_did_not_converge")
        if not finite:
            base["failure_reasons"].append("nonfinite_solver_output")
        maximum = float(np.linalg.norm(motion, axis=1).max())
        if maximum > 0.4 * scale * (1 + 1e-12):
            base["failure_reasons"].append("shared_motion_cap_exceeded")
        changed = np.any(motion != 0.0, axis=1)
        diagnostics.update(moved_source_ids=ids[changed].tolist(), moved_source_id_count=int(changed.sum()),
            maximum_displacement_world=maximum, maximum_displacement_over_scale=maximum / scale,
            tapered_editable_points=int(np.count_nonzero(taper[edit_rows] > 0)),
            actual_jacobian_rank=int(np.linalg.matrix_rank(result.jac)),
            actual_jacobian_shape=list(result.jac.shape))
        base.update(status="solved" if not base["failure_reasons"] else "failed",
            parameters=result.x.tolist(), displacements_world=motion[edit_rows].tolist(),
            candidate_vertices_world=actual.tolist(), marked_angle_candidate_rad=angle_after,
            wrapped_marked_angle_change_rad=change, residuals_data_dimensionless=data.tolist(),
            residual_angular_dimensionless=angular, objective=float(np.dot(data, data) + angular * angular),
            optimizer=dict(success=bool(result.success), status=int(result.status), message=str(result.message),
                nfev=int(result.nfev), njev=None if result.njev is None else int(result.njev),
                cost=float(result.cost), optimality=float(result.optimality), actual_residual_calls=calls))
    except (ValueError, np.linalg.LinAlgError, FloatingPointError) as exc:
        base["failure_reasons"].append(type(exc).__name__ + ":" + str(exc))
        diagnostics["actual_residual_calls"] = calls
    return finish()


def synthetic_preflight() -> dict:
    """One fixed folded strip; no file access and no actual asset evaluation."""
    axis = np.linspace(-2.0, 2.0, 17)
    xx, yy = np.meshgrid(axis, axis)
    zz = 0.12 * np.abs(yy) - 0.075 * np.exp(-0.5 * (((xx - 0.15) / 0.30)**2 + ((yy - 0.12) / 0.32)**2))
    vertices = np.column_stack((xx.ravel(), yy.ravel(), zz.ravel()))
    faces = []
    for row in range(16):
        for col in range(16):
            a = row * 17 + col
            faces.extend(((a, a + 1, a + 18), (a, a + 18, a + 17)))
    triangles = np.asarray(faces, dtype=np.int64)
    ids = np.arange(len(vertices), dtype=np.int64)
    center = 8 * 17 + 8
    arguments = dict(vertices_world=vertices, faces=triangles, source_ids=ids,
        editable_source_ids=ids, context_source_ids=ids, center_source_id=center,
        marked_edge_source_ids=[center, center + 1], local_scale=0.25, zero_image_signal=False)
    first = solve_fit(**arguments, angular_weight=0.0)
    repeat = solve_fit(**dict(arguments, context_source_ids=ids[::-1]), angular_weight=0.0)
    protected = solve_fit(**arguments, angular_weight=1.0)
    zero = solve_fit(**dict(arguments, zero_image_signal=True), angular_weight=1.0)
    checks = dict(
        all_synthetic_solves_converged=all(row["status"] == "solved" for row in (first, repeat, protected)),
        zero_weight_exact_parameters=first["parameters"] == repeat["parameters"],
        zero_weight_exact_displacements=first["displacements_world"] == repeat["displacements_world"],
        context_source_order_invariant=first["parameters"] == repeat["parameters"],
        nonuniform_nonzero_motion=bool(np.ptp(np.linalg.norm(np.asarray(first["displacements_world"]), axis=1)) > 1e-6),
        angle_term_responds=abs(protected["wrapped_marked_angle_change_rad"]) < abs(first["wrapped_marked_angle_change_rad"]),
        weight_changes_candidate=first["displacements_world"] != protected["displacements_world"],
        zero_signal_exact=zero["status"] == "zero_signal" and not np.any(zero["displacements_world"]),
    )
    return dict(status="pass" if all(checks.values()) else "fail", checks=checks,
        fixture="fixed analytic 17x17 folded strip plus off-center negative Gaussian; no asset inputs",
        A=dict(status=first["status"], angle_change=first["wrapped_marked_angle_change_rad"],
               maximum_motion=first["diagnostics"].get("maximum_displacement_world"), optimizer=first["optimizer"]),
        B=dict(status=protected["status"], angle_change=protected["wrapped_marked_angle_change_rad"],
               maximum_motion=protected["diagnostics"].get("maximum_displacement_world"), optimizer=protected["optimizer"]))
