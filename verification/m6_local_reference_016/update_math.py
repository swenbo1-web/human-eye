"""Array-only, one-response-step mathematics for M6-LOCAL-REFERENCE-016.

The controller supplies its independently recomputed public geometry fit and
five actually rendered probes. This module opens no files or private targets.
"""

from __future__ import annotations

import hashlib
import math
import time

import numpy as np
from scipy.optimize import lsq_linear


PARAMETER_NAMES = ("center_x", "center_y", "width_x", "width_y", "amplitude")
STEP_SCALES = np.asarray([0.05, 0.05, 0.05, 0.05, 0.01], dtype=np.float64)
LOWER = np.asarray([-1.0, -1.0, 0.4, 0.4, 0.0], dtype=np.float64)
UPPER = np.asarray([1.0, 1.0, 2.5, 2.5, 0.4], dtype=np.float64)
MAX_STEP_UNITS = 2.0
IMAGE_WEIGHT = 1.0
ANGLE_SCALE = math.pi / 6.0
POWERS = tuple((i, j) for i in range(4) for j in range(4 - i))
SOLVER_TOLERANCE = 1e-10
SOLVER_MAX_ITER = 100
for _fixed_array in (STEP_SCALES, LOWER, UPPER):
    _fixed_array.setflags(write=False)


def public_spec() -> dict:
    """Fixed constants and objective, suitable for preregistration."""
    return dict(
        model="016_one_joint_local_reference_response_v1",
        parameters=list(PARAMETER_NAMES), parameter_lower=LOWER.tolist(), parameter_upper=UPPER.tolist(),
        step_scales=STEP_SCALES.tolist(), maximum_update_step_units=MAX_STEP_UNITS,
        one_sided_rule="try +h; otherwise -h; if neither full h fits, use the larger feasible remaining distance, positive on exact tie",
        geometry="015 negative elliptical Gaussian and same PCA, editable domain and finite quintic radial taper; no diagnostic mask",
        polynomial="At every q, c=lstsq(D,z+G(q),rcond=None); retain least-norm coefficients and report rank",
        data_residual="(D*c-G(q)-z)/sqrt(N_fit)",
        angular_weight=1.0, angle_scale_radians=ANGLE_SCALE,
        angular_residual="atan2(sin(theta(candidate)-theta(current)),cos(theta(candidate)-theta(current)))/(pi/6)",
        image_weight=IMAGE_WEIGHT,
        image_residual="concatenate two fixed bands: RGB(candidate-reference)/(255*sqrt(2*N_view_scalar_RGB_samples)); preserve view, spatial and channel order",
        image_objective="mean of the two band RGB mean-square errors after division by 255",
        response="For scaled update s=dq/h, J[:,i]=(r(q_probe_i)-r(q0))/(actual_probe_delta_i/h_i); r=[r_geometry,sqrt(image_weight)*r_image]",
        objective="minimize ||r(q0)+J*s||_2^2 once, in intersection of [-2,2]^5 and original q bounds",
        rank="Joint stacked response SVD; tolerance=max(J.shape)*float64_epsilon*smax; rank<5 freezes zero update; report image-only and geometry-only ranks separately",
        linear_solver=dict(method="trf", tol=SOLVER_TOLERANCE, lsq_solver="exact", max_iter=SOLVER_MAX_ITER),
        outer_updates=1, probes=5, probe_views=2,
        no_second_update=True,
    )


def _array_identity(values) -> dict:
    values = np.ascontiguousarray(values, dtype=np.float64)
    return dict(shape=list(values.shape), dtype=str(values.dtype), bytes=values.nbytes,
                sha256=hashlib.sha256(values.tobytes()).hexdigest())


def _ids(values, label):
    result = np.asarray(values)
    if result.ndim != 1 or not np.issubdtype(result.dtype, np.integer):
        raise ValueError(label + "_requires_1D_integer_source_ids")
    result = result.astype(np.int64, copy=False)
    if len(np.unique(result)) != len(result):
        raise ValueError(label + "_contains_duplicate_source_ids")
    return result


def _rows(ids, lookup, label):
    try:
        return np.asarray([lookup[int(value)] for value in ids], dtype=np.int64)
    except KeyError as exc:
        raise ValueError(label + "_source_id_not_in_mesh") from exc


def _marker(faces, source_ids, marked_edge_source_ids):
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
    lookup = {int(value): row for row, value in enumerate(source_ids)}
    return (lookup[first], lookup[second]), (next(r for r, forward in hits if forward),
                                             next(r for r, forward in hits if not forward))


def _angle(vertices, faces, edge_rows, face_rows):
    first, second = edge_rows
    tangent = vertices[second] - vertices[first]
    length = np.linalg.norm(tangent)
    corners = vertices[faces[list(face_rows)]]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    if length <= 1e-12 or np.any(lengths <= 1e-12 * max(length * length, np.finfo(float).tiny)):
        raise ValueError("marked_edge_or_incident_face_is_degenerate")
    normals = normals / lengths[:, None]
    tangent = tangent / length
    return float(np.arctan2(np.dot(tangent, np.cross(normals[0], normals[1])),
                           np.clip(np.dot(normals[0], normals[1]), -1.0, 1.0)))


def _wrap(value):
    return float(np.arctan2(np.sin(value), np.cos(value)))


def _taper(radius):
    result = np.ones_like(radius)
    result[radius >= 6.0] = 0.0
    middle = (radius > 3.0) & (radius < 6.0)
    t = (radius[middle] - 3.0) / 3.0
    result[middle] = 1 - 10 * t**3 + 15 * t**4 - 6 * t**5
    return result


def _q(values):
    result = np.asarray(values, dtype=np.float64)
    if result.shape != (5,) or not np.isfinite(result).all():
        raise ValueError("five_finite_Gaussian_parameters_required")
    if (result < LOWER).any() or (result > UPPER).any():
        raise ValueError("Gaussian_parameters_outside_original_bounds")
    return result


def prepare_model(vertices_world, faces, source_ids, *, marked_edge_source_ids, fit_result) -> dict:
    """Bind current arrays to this route's fresh 015-equivalent fit result.

    The returned model holds NumPy arrays and is an in-memory object. It is not a
    file descriptor. Faces contain mesh row indices. No old result is loaded.
    """
    vertices = np.asarray(vertices_world, dtype=np.float64)
    triangles = np.asarray(faces)
    ids = _ids(source_ids, "source_ids")
    if vertices.shape != (len(ids), 3) or not np.isfinite(vertices).all():
        raise ValueError("finite_N_by_3_world_vertices_required")
    if (triangles.ndim != 2 or triangles.shape[1] != 3 or not len(triangles)
            or not np.issubdtype(triangles.dtype, np.integer)):
        raise ValueError("faces_require_integer_triangle_row_indices")
    triangles = triangles.astype(np.int64, copy=False)
    if (triangles < 0).any() or (triangles >= len(ids)).any():
        raise ValueError("triangle_row_index_out_of_range")
    diagnostics = fit_result["diagnostics"]
    if (fit_result["status"] != "solved" or float(fit_result["angular_weight"]) != 1.0
            or diagnostics.get("diagnostic") is not False):
        raise ValueError("fresh_public_solved_weight_one_fit_required")
    if not np.array_equal(ids, _ids(fit_result["source_ids"], "fit_source_ids")):
        raise ValueError("fit_source_ID_order_differs_from_current_input")
    lookup = {int(value): row for row, value in enumerate(ids)}
    editable = _ids(fit_result["I_ids"], "editable")
    edit_rows = _rows(editable, lookup, "editable")
    fit_rows = _rows(_ids(diagnostics["fit_source_ids"], "fit_rows"), lookup, "fit_rows")
    if not len(editable) or len(fit_rows) <= 15:
        raise ValueError("nonempty_editable_and_more_than_15_fit_rows_required")
    scale = float(diagnostics["local_scale"])
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("positive_finite_local_scale_required")
    center_id = int(diagnostics["center_source_id"])
    if center_id not in lookup:
        raise ValueError("public_center_ID_not_in_current_input")
    basis = np.asarray(diagnostics["pca"]["basis"], dtype=np.float64)
    if (basis.shape != (3, 3) or not np.isfinite(basis).all()
            or not np.allclose(basis @ basis.T, np.eye(3), atol=1e-12, rtol=0)):
        raise ValueError("fit_requires_orthonormal_current_PCA_basis")
    parameters = np.asarray(fit_result["parameters"], dtype=np.float64)
    if parameters.shape != (15,) or not np.isfinite(parameters).all():
        raise ValueError("fresh_fit_requires_15_finite_parameters")
    q0 = _q(parameters[-5:]).copy()
    coordinates = ((vertices - vertices[lookup[center_id]]) / scale) @ basis.T
    design = np.column_stack([coordinates[:, 0]**i * coordinates[:, 1]**j for i, j in POWERS])
    edge_rows, face_rows = _marker(triangles, ids, marked_edge_source_ids)
    if not np.isin(np.unique(triangles[list(face_rows)]), edit_rows).all():
        raise ValueError("marked_edge_and_incident_faces_must_be_editable")
    angle = _angle(vertices, triangles, edge_rows, face_rows)
    if abs(_wrap(angle - float(fit_result["marked_angle_current_rad"]))) > 1e-12:
        raise ValueError("fresh_fit_marked_angle_does_not_match_current_geometry")
    model = dict(vertices=vertices.copy(), faces=triangles.copy(), source_ids=ids.copy(),
        editable_ids=editable.copy(), edit_rows=edit_rows, fit_rows=fit_rows, scale=scale,
        coordinates=coordinates, design=design, basis=basis.copy(), q0=q0,
        taper=_taper(np.linalg.norm(coordinates[:, :2], axis=1)),
        edge_rows=edge_rows, face_rows=face_rows, angle_current=angle,
        center_source_id=center_id, fresh_fit_geometry_calls=fit_result.get("optimizer"))
    baseline = evaluate_parameters(model, q0)
    reported_motion = np.asarray(fit_result["displacements_world"], dtype=np.float64)
    reported_vertices = np.asarray(fit_result["candidate_vertices_world"], dtype=np.float64)
    if (not np.array_equal(reported_motion, baseline["displacements_world"])
            or not np.array_equal(reported_vertices, baseline["candidate_vertices_world"])):
        raise ValueError("reconstructed_field_differs_from_own_fresh_fit")
    return model


def evaluate_parameters(model, parameters) -> dict:
    """Same Gaussian field; analytically eliminate only the cubic background."""
    q = _q(parameters)
    x = model["coordinates"]
    cx, cy, sx, sy, amplitude = q
    gaussian = amplitude * np.exp(-0.5 * (((x[:, 0] - cx) / sx)**2 + ((x[:, 1] - cy) / sy)**2))
    motion = np.zeros_like(model["vertices"])
    rows = model["edit_rows"]
    motion[rows] = model["scale"] * (gaussian[rows] * model["taper"][rows])[:, None] * model["basis"][2]
    vertices = model["vertices"] + motion
    selected = model["fit_rows"]
    design = model["design"][selected]
    coefficients, _, rank, singular = np.linalg.lstsq(design, x[selected, 2] + gaussian[selected], rcond=None)
    data = (design @ coefficients - gaussian[selected] - x[selected, 2]) / math.sqrt(len(selected))
    angle = _angle(vertices, model["faces"], model["edge_rows"], model["face_rows"])
    angle_change = _wrap(angle - model["angle_current"])
    residual = np.r_[data, angle_change / ANGLE_SCALE]
    maximum = float(np.linalg.norm(motion, axis=1).max())
    if maximum > 0.4 * model["scale"] * (1 + 1e-12):
        raise ValueError("same_shared_displacement_cap_exceeded")
    return dict(parameters=q.copy(), background_coefficients=coefficients,
        residual_geometry=residual, candidate_vertices_world=vertices,
        source_ids=model["editable_ids"].copy(), displacements_world=motion[rows],
        marked_angle_current_rad=model["angle_current"], marked_angle_candidate_rad=angle,
        wrapped_marked_angle_change_rad=angle_change, maximum_displacement_world=maximum,
        cubic_rank=int(rank), cubic_singular_values=singular)


def probe_plan(model) -> dict:
    """Five fixed feasible single-coordinate probes, before any images arrive."""
    q0 = _q(model["q0"])
    probes = np.tile(q0, (5, 1))
    for i, h in enumerate(STEP_SCALES):
        plus, minus = UPPER[i] - q0[i], q0[i] - LOWER[i]
        if plus >= h:
            change = h
        elif minus >= h:
            change = -h
        else:
            change = plus if plus >= minus else -minus
        probes[i, i] = np.clip(q0[i] + change, LOWER[i], UPPER[i])
    differences = probes - q0
    diagonal = np.diag(differences)
    if np.any(diagonal == 0) or not np.isfinite(diagonal).all():
        raise ValueError("registered_one_sided_probe_has_no_feasible_motion")
    return dict(q0=q0.tolist(), step_scales=STEP_SCALES.tolist(),
        probe_parameters=probes.tolist(), probe_deltas=differences.tolist(),
        signs=np.sign(diagonal).astype(int).tolist(),
        parameter_lower=LOWER.tolist(), parameter_upper=UPPER.tolist(),
        step_lower=np.maximum(-MAX_STEP_UNITS, (LOWER - q0) / STEP_SCALES).tolist(),
        step_upper=np.minimum(MAX_STEP_UNITS, (UPPER - q0) / STEP_SCALES).tolist())


def local_image_residual(reference_views, candidate_views, band_masks) -> np.ndarray:
    """Two fixed RGB bands, same order and mask for baseline and all probes."""
    if len(reference_views) != 2 or len(candidate_views) != 2 or len(band_masks) != 2:
        raise ValueError("exactly_two_reference_candidate_and_mask_views_required")
    result = []
    for reference, candidate, mask in zip(reference_views, candidate_views, band_masks, strict=True):
        a, b = np.asarray(reference), np.asarray(candidate)
        keep = np.asarray(mask)
        if (a.dtype != np.uint8 or b.dtype != np.uint8 or a.shape != b.shape
                or a.ndim != 3 or a.shape[2] != 3 or keep.dtype != np.bool_ or keep.shape != a.shape[:2]):
            raise ValueError("fixed_uint8_HWC_RGB_and_boolean_H_by_W_band_required")
        count = int(np.count_nonzero(keep)) * 3
        if not count:
            raise ValueError("each_frozen_view_band_must_have_scalar_RGB_samples")
        difference = b[keep].astype(np.float64) - a[keep].astype(np.float64)
        result.append(difference.reshape(-1) / (255.0 * math.sqrt(2 * count)))
    return np.concatenate(result)


def _json_evaluation(evaluated):
    return {key: value.tolist() if isinstance(value, np.ndarray) else value
            for key, value in evaluated.items()}


def _response_rank(response):
    singular = np.linalg.svd(response, compute_uv=False)
    tolerance = max(response.shape) * np.finfo(np.float64).eps * singular[0]
    return int(np.count_nonzero(singular > tolerance)), float(tolerance), singular


def solve_response_update(model, base_image_residual, probe_image_residuals) -> dict:
    """Use the five response columns for exactly one joint bounded solve.

    Image arrays must already follow ``local_image_residual`` normalization.
    The controller retains the masks, reference/probe PNGs and residual arrays.
    Returned array identities bind the precise numerical response used here.
    """
    started, cpu = time.perf_counter(), time.process_time()
    plan = probe_plan(model)
    q0 = np.asarray(plan["q0"])
    probes = np.asarray(plan["probe_parameters"])
    image0 = np.asarray(base_image_residual, dtype=np.float64)
    images = np.asarray(probe_image_residuals, dtype=np.float64)
    if (image0.ndim != 1 or not len(image0) or images.shape != (5, len(image0))
            or not np.isfinite(image0).all() or not np.isfinite(images).all()):
        raise ValueError("finite_base_image_vector_and_five_same_shape_probe_vectors_required")
    baseline = evaluate_parameters(model, q0)
    probe_geometry = [evaluate_parameters(model, q) for q in probes]
    geometry0 = baseline["residual_geometry"]
    geometry_probes = np.asarray([row["residual_geometry"] for row in probe_geometry])
    residual0 = np.r_[geometry0, math.sqrt(IMAGE_WEIGHT) * image0]
    probe_residuals = np.concatenate((geometry_probes, math.sqrt(IMAGE_WEIGHT) * images), axis=1)
    scales = np.diag(np.asarray(plan["probe_deltas"])) / STEP_SCALES
    response = ((probe_residuals - residual0) / scales[:, None]).T
    rank, rank_tolerance, singular = _response_rank(response)
    image_rank, image_rank_tolerance, image_singular = _response_rank(response[len(geometry0):])
    geometry_rank, geometry_rank_tolerance, geometry_singular = _response_rank(response[:len(geometry0)])
    step = np.zeros(5)
    optimizer = None
    status = "insufficient_response_rank" if rank < 5 else "updated"
    if rank == 5:
        solved = lsq_linear(response, -residual0, bounds=(plan["step_lower"], plan["step_upper"]),
                            method="trf", tol=SOLVER_TOLERANCE, lsq_solver="exact", max_iter=SOLVER_MAX_ITER)
        optimizer = dict(success=bool(solved.success), status=int(solved.status), message=str(solved.message),
            nit=int(solved.nit), cost=float(solved.cost), optimality=float(solved.optimality),
            active_mask=solved.active_mask.tolist())
        if solved.success and np.isfinite(solved.x).all():
            step = solved.x
        else:
            status = "bounded_update_failed"
    raw_final = q0.copy() if not np.any(step) else q0 + STEP_SCALES * step
    final_q = np.clip(raw_final, LOWER, UPPER)
    effective_step = (final_q - q0) / STEP_SCALES
    if np.any(np.abs(effective_step) > MAX_STEP_UNITS + 1e-12):
        raise ValueError("registered_maximum_response_update_exceeded")
    final = evaluate_parameters(model, final_q)
    predicted = residual0 + response @ effective_step
    n_geom = len(geometry0)
    return dict(status=status, specification=public_spec(), probe_plan=plan,
        parameters_initial=q0.tolist(), parameters_final=final_q.tolist(),
        raw_parameters_final=raw_final.tolist(), step_scaled=effective_step.tolist(),
        rank=rank, required_rank=5, rank_tolerance=float(rank_tolerance), singular_values=singular.tolist(),
        image_response_rank=image_rank, image_rank_tolerance=image_rank_tolerance,
        image_response_singular_values=image_singular.tolist(),
        geometry_response_rank=geometry_rank, geometry_rank_tolerance=geometry_rank_tolerance,
        geometry_response_singular_values=geometry_singular.tolist(),
        rank_failure_rule_applied=rank < 5, optimizer=optimizer,
        objective_before=float(np.dot(residual0, residual0)),
        objective_linear_prediction=float(np.dot(predicted, predicted)),
        geometry_objective_before=float(np.dot(geometry0, geometry0)),
        geometry_objective_after=float(np.dot(final["residual_geometry"], final["residual_geometry"])),
        image_objective_before=float(np.dot(image0, image0)),
        image_objective_linear_prediction=float(np.dot(predicted[n_geom:], predicted[n_geom:])),
        image_objective_after=None,
        image_after_reason="Requires the final saved-file renders; no second response step is performed.",
        baseline=_json_evaluation(baseline), final=_json_evaluation(final),
        response_identities=dict(base_image_residual=_array_identity(image0),
            probe_image_residuals=_array_identity(images), base_geometry_residual=_array_identity(geometry0),
            probe_geometry_residuals=_array_identity(geometry_probes), response_matrix=_array_identity(response),
            joint_initial_residual=_array_identity(residual0)),
        counts=dict(outer_response_updates=1, bounded_linear_solves=int(rank == 5),
            Gaussian_probe_parameters=5, geometry_residual_evaluations=7, analytic_cubic_eliminations=7),
        count_scope="Inside solve_response_update only; excludes prepare_model equivalence check and caller field evaluations.",
        wall_s=time.perf_counter() - started, CPU_s=time.process_time() - cpu)


def synthetic_smoke() -> dict:
    """Fixed mathematical responses only; no asset, renderer, or file access."""
    # A flat polynomial plus a localized depression with the marker in its tail.
    axis = np.linspace(-2.0, 2.0, 17)
    xx, yy = np.meshgrid(axis, axis)
    q0 = np.asarray([0.1, 0.1, 1.2, 1.2, 0.18])
    scale = 0.25
    x = xx.ravel() / scale
    y = yy.ravel() / scale
    gaussian = q0[4] * np.exp(-0.5 * (((x - q0[0]) / q0[2])**2 + ((y - q0[1]) / q0[3])**2))
    vertices = np.column_stack((xx.ravel(), yy.ravel(), -scale * gaussian))
    faces = []
    for row in range(16):
        for col in range(16):
            i = row * 17 + col
            faces.extend(((i, i + 1, i + 18), (i, i + 18, i + 17)))
    triangles = np.asarray(faces, dtype=np.int64)
    ids = np.arange(len(vertices))
    coordinates = vertices / scale
    design = np.column_stack([coordinates[:, 0]**i * coordinates[:, 1]**j for i, j in POWERS])
    edge_rows, face_rows = _marker(triangles, ids, [0 + 8 * 17, 1 + 8 * 17])
    model = dict(vertices=vertices, faces=triangles, source_ids=ids, editable_ids=ids,
        edit_rows=ids, fit_rows=ids, scale=scale, coordinates=coordinates, design=design,
        basis=np.eye(3), q0=q0, taper=_taper(np.linalg.norm(coordinates[:, :2], axis=1)),
        edge_rows=edge_rows, face_rows=face_rows,
        angle_current=_angle(vertices, triangles, edge_rows, face_rows))
    plan = probe_plan(model)
    desired = np.asarray([0.01, -0.02, 0.02, -0.01, 0.002])
    # Fixed five independent signed responses, exactly linear in q, with an
    # additional row retaining their spatially distinct influence.
    matrix = np.r_[np.diag([3.0, 3.0, 3.0, 3.0, 30.0]), np.ones((1, 5))]
    image0 = -matrix @ desired
    images = np.asarray([image0 + matrix @ (np.asarray(q) - q0) for q in plan["probe_parameters"]])
    updated = solve_response_update(model, image0, images)
    corner = dict(model, q0=UPPER.copy())
    corner_plan = probe_plan(corner)
    # With zero initial amplitude, the four center/width probes have exactly
    # zero response. Only the amplitude probe can supply an independent column.
    invariant = dict(model, q0=np.asarray([0., 0., 1.2, 1.2, 0.]))
    deficient = solve_response_update(invariant, np.zeros(2), np.zeros((5, 2)))
    reference = [np.zeros((2, 2, 3), dtype=np.uint8)] * 2
    candidate = [np.full((2, 2, 3), 255, dtype=np.uint8)] * 2
    residual = local_image_residual(reference, candidate, [np.ones((2, 2), dtype=bool)] * 2)
    checks = dict(
        full_rank_updated=updated["status"] == "updated" and updated["rank"] == 5,
        predicted_objective_reduced=updated["objective_linear_prediction"] < updated["objective_before"],
        joint_motion_nonzero=bool(np.linalg.norm(np.asarray(updated["parameters_final"]) - q0) > 0),
        maximum_update_respected=bool(np.max(np.abs(updated["step_scaled"])) <= 2 + 1e-12),
        upper_bounds_probe_negative=all(sign == -1 for sign in corner_plan["signs"]),
        rank_deficient_freezes=deficient["status"] == "insufficient_response_rank"
            and deficient["parameters_initial"] == deficient["parameters_final"],
        two_view_image_mean_normalization=bool(np.isclose(np.dot(residual, residual), 1.0, atol=1e-15, rtol=0)),
        signed_image_residual=bool(np.all(residual > 0)),
    )
    return dict(status="pass" if all(checks.values()) else "fail", checks=checks,
        independent_fixture="analytic surface and fixed linear signed image responses; no rendered or real-asset data",
        full_rank=updated["rank"], deficient_rank=deficient["rank"],
        step_scaled=updated["step_scaled"], objective_before=updated["objective_before"],
        objective_linear_prediction=updated["objective_linear_prediction"])
