"""Bounded same-skin under-eye surface estimates for a registered editable copy."""
from __future__ import annotations

from time import perf_counter_ns

import numpy as np


GRID = (25, 13)
FIRST_HIT_TOL_MM = .018
MOTION_FLOOR_MM = .012
MODEL_BLEND = .25


def _finite_vector(value):
    out = np.asarray(value, dtype=np.float64)
    if out.shape != (3,) or not np.isfinite(out).all():
        raise ValueError("local_refine_eye_frame_vector_invalid")
    return out


def validate_eye_surface(settings):
    if (type(settings) is not dict
            or not {"material", "target", "reference"} <= settings.keys()
            or settings.keys() - {"material", "target", "reference", "support_materials", "reference_material", "learned"}
            or type(settings["material"]) is not str or not 1 <= len(settings["material"]) <= 100):
        raise ValueError("local_refine_eye_surface_registration_invalid")
    for name in ("target", "reference"):
        side = settings[name]
        if (type(side) is not dict or side.keys() != {"center_world", "outer_axis", "down_axis",
                                                    "width_mm", "height_mm", "canthal_width_mm", "support_top_mm"}):
            raise ValueError("local_refine_eye_frame_invalid")
        _finite_vector(side["center_world"])
        outer, down = _finite_vector(side["outer_axis"]), _finite_vector(side["down_axis"])
        axes = np.asarray([outer, down])
        if not np.allclose(axes @ axes.T, np.eye(2), atol=1e-6, rtol=0):
            raise ValueError("local_refine_eye_frame_axes_not_orthonormal")
        for term, limits in (("width_mm", (5., 32.)), ("height_mm", (3., 20.)),
                             ("canthal_width_mm", (12., 70.)), ("support_top_mm", (-12., 4.))):
            if (type(side[term]) not in (float, int) or not limits[0] <= side[term] <= limits[1]):
                raise ValueError("local_refine_eye_surface_dimensions_invalid")
    supplements = settings.get("support_materials", [])
    reference = settings.get("reference_material", settings["material"])
    if (type(supplements) is not list or len(supplements) > 2
            or any(type(name) is not str or not 1 <= len(name) <= 100 for name in [*supplements, reference])
            or len(set(supplements)) != len(supplements) or settings["material"] in supplements):
        raise ValueError("local_refine_eye_surface_read_materials_invalid")
    if "learned" in settings and (type(settings["learned"]) is not dict or not settings["learned"]):
        raise ValueError("local_refine_eye_surface_prior_invalid")


def _guard(spec):
    if perf_counter_ns() >= spec["deadline_ns"]:
        raise ValueError("local_refine_eye_surface_deadline")


def _read_frame(frame, direction, units):
    origin = _finite_vector(frame["center_world"])
    axes = np.array([frame["outer_axis"], frame["down_axis"]], dtype=np.float64)
    if np.max(np.abs(axes @ direction)) > 1e-6:
        raise ValueError("local_refine_eye_frame_must_be_parallel_to_read_plane")
    factor = np.array([frame["width_mm"], frame["height_mm"]]) / (2 * units)
    return origin, axes, factor


def _grid():
    # The crop intentionally excludes the upper eye, but read coverage extends below
    # and lateral to the tapered write footprint.
    mesh = np.meshgrid(np.linspace(-1.36, 1.36, GRID[0]), np.linspace(-1.36, 1.36, GRID[1]))
    return np.column_stack([axis.ravel() for axis in mesh])


def _design(xy, order):
    x, y = xy.T
    bases = [np.ones(len(x)), x, y]
    if order == 2:
        bases.extend((x*x, x*y, y*y))
    return np.column_stack(bases)


def _fit(xy, known, order):
    design = _design(xy, order)
    pen = np.diag([0., .012, .012] + ([.45, .30, .45] if order == 2 else []))
    weight = np.ones(len(known))
    for _ in range(4):
        normal = design.T @ (weight[:, None]*design) + pen
        if not np.isfinite(normal).all() or np.linalg.cond(normal) > 1e6:
            return None, None
        coeff = np.linalg.solve(normal, design.T @ (weight*known))
        residue = design @ coeff-known
        noise = max(.06, float(1.4826*np.median(np.abs(residue-np.median(residue)))))
        weight = np.minimum(1., 1.75*noise/np.maximum(np.abs(residue), 1e-9))
    return coeff, float(np.sqrt(np.mean(residue**2)))


def _distributed(xy, mask):
    support = xy[mask]
    if len(support) < 28:
        return False
    x, y = support.T
    return (np.ptp(x) > 1.1 and np.ptp(y) > .62 and np.count_nonzero(x < -.20) >= 5
            and np.count_nonzero(x > .20) >= 5 and np.count_nonzero(y > .36) >= 10)


def fit_eye_surface(xy, depth, opposite, points, canthal_width, *, learned=None):
    """Compare a reading from the observed ring and a separately aligned opposite eye.

    All depths are signed millimetres along the common front axis; NaN denotes a
    source or visibility failure. Only the exterior ring calibrates the patch.
    """
    context = (np.linalg.norm(xy, axis=1) >= .88) & np.isfinite(depth)
    paired = context & np.isfinite(opposite)
    failures = {"context_samples": int(context.sum()), "opposite_samples": int(np.isfinite(opposite).sum()),
                "paired_context_samples": int(paired.sum()), "design": "bilateral_aligned_robust_quadratic_v1"}
    if not _distributed(xy, context):
        return None, {**failures, "reason": "insufficient_distributed_verified_same_side_context"}
    same, same_error = _fit(xy[context], depth[context], 2)
    if same is None:
        return None, {**failures, "reason": "same_side_fit_rank_unknown"}
    same_depth = _design(points, 2) @ same
    estimate = same_depth.copy()
    detail = {**failures, "same_side_context_rms_mm": same_error, "opposite_context_used": False}
    if _distributed(xy, paired):
        usable = np.isfinite(opposite)
        ref, ref_error = _fit(xy[usable], opposite[usable], 2)
        if ref is not None:
            # Remove eye-size-independent origin and slope differences using only
            # positions measured on both sides outside the repair interior.
            reference_fit = _design(xy[paired], 2) @ ref
            alignment, alignment_error = _fit(xy[paired], depth[paired]-reference_fit, 1)
            if alignment is not None:
                transfer = _design(points, 2) @ ref + _design(points, 1) @ alignment
                uncertainty = np.abs(transfer-same_depth)
                # Preserve the inside-side evidence when the shared ring shows a
                # source-dependent mismatch. A compatible opposite side contributes
                # at most half the curve estimate.
                agreement = .50/(1.+(alignment_error/max(.12, same_error))**2)
                estimate = (1-agreement)*estimate + agreement*transfer
                detail.update(opposite_context_used=True, opposite_alignment_rms_mm=alignment_error,
                              opposite_fit_rms_mm=ref_error, opposite_blend=float(agreement),
                              target_method_disagreement_rms_mm=float(np.sqrt(np.mean(uncertainty**2))),
                              target_method_disagreement_max_mm=float(np.max(uncertainty)))
    if learned is not None:
        from .local_refine_eye_prior import learned_depth
        use_prior = context & (np.max(np.abs(xy), axis=1) <= 1.)
        detail["prior_observed_context_samples"] = int(use_prior.sum())
        if not _distributed(xy, use_prior):
            return None, {**detail, "reason": "insufficient_shared_context_for_learned_shape"}
        try:
            fitted = np.asarray(learned_depth(learned, xy[use_prior], depth[use_prior]/canthal_width,
                                              np.clip(points, -1., 1.))) * canthal_width
        except (ValueError, np.linalg.LinAlgError):
            return None, {**detail, "reason": "learned_shape_prior_could_not_condition_on_context"}
        if fitted.shape != estimate.shape or not np.isfinite(fitted).all():
            return None, {**detail, "reason": "learned_shape_prior_prediction_invalid"}
        detail["learned_delta_rms_mm"] = float(np.sqrt(np.mean((fitted-estimate)**2)))
        detail["learned_shape_blend"] = MODEL_BLEND
        estimate = (1-MODEL_BLEND)*estimate + MODEL_BLEND*fitted
    return estimate, detail


def _ray_access(spec, obj, original, name, read_only_names, reference_name, outward):
    import bpy
    from mathutils import Vector

    source_slots = {}
    for material in set([name, *read_only_names, reference_name]):
        slots = [idx for idx, slot in enumerate(obj.material_slots) if slot.name == material]
        if len(slots) != 1:
            raise ValueError("local_refine_eye_surface_expected_material_missing_or_ambiguous")
        source_slots[material] = slots[0]
    material_by_poly = np.empty(len(obj.data.polygons), dtype=np.int32)
    obj.data.polygons.foreach_get("material_index", material_by_poly)
    triangles = original.faces
    tri_slots = material_by_poly[original.polygons]
    admitted = np.isin(tri_slots, list(source_slots.values()))
    links = np.arange(len(triangles), dtype=np.int32)
    def root(index):
        while index != links[index]:
            links[index] = links[links[index]]
            index = links[index]
        return index
    # Both triangles must be native neighbors along an edge with exactly two
    # incidents. Across two registered skin materials, also require consistent
    # face orientation. The supplement can never authorize a displaced point.
    edge_vertices = triangles[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1,2)
    edges = np.min(edge_vertices, axis=1).astype(np.int64)*len(original.points) + np.max(edge_vertices, axis=1)
    sorted_ids = np.argsort(edges, kind="stable")
    _, first_ids, edge_counts = np.unique(edges[sorted_ids], return_index=True, return_counts=True)
    manifold = first_ids[edge_counts == 2]
    pairs = sorted_ids[np.column_stack([manifold, manifold+1])]//3
    pairs = pairs[np.all(admitted[pairs], axis=1)]
    positions = original.world[triangles]
    normals = np.cross(positions[:,1]-positions[:,0], positions[:,2]-positions[:,0])
    lengths = np.linalg.norm(normals, axis=1)
    normals = normals/np.maximum(lengths[:,None], 1e-30)
    a, b = pairs.T
    joint_allowed = (tri_slots[a] == tri_slots[b]) | (np.sum(normals[a]*normals[b], axis=1) >= .82)
    for index, (left, right) in enumerate(pairs[joint_allowed]):
        if index % 4096 == 0:
            _guard(spec)
        links[root(right)] = root(left)
    components = {int(original.polygons[index]): int(root(index)) for index in np.flatnonzero(admitted)}
    hits = bpy.context.scene.ray_cast
    depsgraph = bpy.context.evaluated_depsgraph_get()

    def ray(position, direction, offset, length):
        hit, where, normal, polygon, source, _ = hits(depsgraph, Vector(position+direction*offset),
                                                     Vector(-direction), distance=length)
        if (not hit or source.original != obj or polygon not in components
                or np.dot(np.asarray(normal), outward) < .30):
            return None
        return (np.asarray(where, dtype=np.float64), int(polygon), components[polygon], int(material_by_poly[polygon]))
    return ray, source_slots[name], source_slots[reference_name]


def _read_grid(spec, ray, side, direction, units, xy, expected=None):
    origin, axes, adapt = _read_frame(side, direction, units)
    formulas = origin + (xy*adapt) @ axes
    oblique = .965925826 * direction + .258819045 * axes[0]
    depth = np.full(len(formulas), np.nan, dtype=np.float64)
    if expected is None:
        center = ray(origin, direction, 250./units, 500./units)
        expected = center[2] if center is not None else None
    excluded = 0
    obsolete = 0
    for i, point in enumerate(formulas):
        if i % GRID[0] == 0:
            _guard(spec)
        if xy[i, 1]*adapt[1]*units < side["support_top_mm"]:
            excluded += 1
            continue
        first = ray(point, direction, 250./units, 500./units)
        if first is None or first[2] != expected:
            continue
        viewed = ray(first[0], oblique, 180./units, 360./units)
        if (viewed is None or viewed[2] != expected or
                np.linalg.norm(first[0]-viewed[0])*units > FIRST_HIT_TOL_MM):
            obsolete += 1
            continue
        depth[i] = float((first[0]-origin) @ direction)*units
    return depth, expected, {"known_samples": int(np.isfinite(depth).sum()),
                             "outside_public_skin_read_domain": excluded,
                             "missing_oblique_same_point": obsolete, "total_sample_sites": len(depth)}


def _damage_sensor_depths(spec, ray, frame, direction, units, sample_mm, component=None):
    scale = .5 * np.array([frame["width_mm"], frame["height_mm"]])
    # Continue to require the original first material and an independent
    # oblique hit. Wider *read* support does not enter the writable brush.
    observation = {**frame, "support_top_mm": min(-6., frame["support_top_mm"])}
    return _read_grid(spec, ray, observation, direction, units, sample_mm/scale, component)


def _damage_request(spec, scope, settings, ray, reference_ray, candidates, unit_mm, component):
    from .local_refine_eye_damage import detect_basin

    position = np.linspace(-9., 9., 37)
    sample_mm = np.column_stack([axis.ravel() for axis in np.meshgrid(position, position)])
    direction = scope["direction"]
    depth, _, coverage = _damage_sensor_depths(spec, ray, settings["target"], direction, unit_mm,
                                               sample_mm, component)
    opposite, _, ref_coverage = _damage_sensor_depths(spec, reference_ray, settings["reference"],
                                                      direction, unit_mm, sample_mm)
    center, axis, _ = _read_frame(settings["target"], direction, unit_mm)
    query_mm = (scope["original"].world[candidates]-center) @ axis.T * unit_mm
    request, assessment = detect_basin(sample_mm, depth, opposite, query_mm)
    return request, {"damage_discrimination": {**assessment, "grid_step_mm": .5, "read_only": True},
                     "coverage": {"target": coverage, "reference": ref_coverage},
                     "source_material_registration": [settings["material"],
                         settings.get("reference_material", settings["material"])]}


def limited_field(distance_mm, weights, edges, lengths_mm, amount_mm, gradient_cap):
    """Use the original per-point, total and adjacent vertex bounds for either target."""
    distance_mm = np.asarray(distance_mm, dtype=np.float64).copy()
    distance_mm[weights <= 0] = 0
    dose = float(distance_mm.sum())
    peak = float(np.max(distance_mm))
    a, b = edges.T
    gradient = float(np.max(np.abs(distance_mm[a]-distance_mm[b])/np.maximum(lengths_mm, 1e-9)))
    # Keep a small shared allowance for float32 shape-key readback at native scale.
    factor = min(1., .98*amount_mm/max(peak, 1e-9), .98*amount_mm*weights.sum()/max(dose, 1e-9),
                 .98*gradient_cap/max(gradient, 1e-9))
    return distance_mm*factor, {"common_bound_multiplier": float(factor), "prelimit_total_mm": dose,
                                "prelimit_peak_mm": peak, "prelimit_edge_gradient": gradient}


def reconstruct_delta(spec, scope, obj, amount):
    settings = spec["eye_surface"]
    validate_eye_surface(settings)
    original = scope["original"]
    direction = scope["direction"]
    world = original.world
    unit_mm = 1000*scope["metres"]
    target = settings["target"]
    origin, axes, adapt = _read_frame(target, direction, unit_mm)
    local = (world-origin) @ axes.T/adapt
    radial = np.linalg.norm(local, axis=1)
    candidates = np.flatnonzero((scope["weights"] > 0) & (radial < .98))
    diagnostic = {"result_kind": "estimated_target_from_current_registered_skin",
                  "protected_context_remains_read_only": True, "authorized_write_candidates": len(candidates),
                  "target_surface_normal_units": "mm_per_registered_front_axis"}
    if len(candidates) < 4:
        return None, {**diagnostic, "status": "insufficient_evidence",
                      "reason": "insufficient_vertices_in_protected_eye_brush"}
    discriminate = spec.get("eye_damage_discrimination") is True
    xy = _grid()
    ray, writable, reference_slot = _ray_access(spec, obj, original, settings["material"],
                                                settings.get("support_materials", ()),
                                                settings.get("reference_material", settings["material"]), direction)
    # Use the current registered material point as the island identity; material
    # equality alone cannot prove continuous skin in a region of layered lids.
    anchor_hit = ray(scope["anchor"], direction, 250./unit_mm, 500./unit_mm)
    if anchor_hit is None or anchor_hit[3] != writable:
        return None, {**diagnostic, "status": "insufficient_evidence", "reason": "registered_eye_anchor_layer_unknown"}
    def reference_ray(position, ray_direction, offset, length):
        first = ray(position, ray_direction, offset, length)
        return first if first is not None and first[3] == reference_slot else None
    key = anchor_hit[2]
    if discriminate:
        request, receipt = _damage_request(spec, scope, settings, ray, reference_ray, candidates, unit_mm, key)
        diagnostic.update(receipt)
        if request is None:
            return None, {**diagnostic, "status": "insufficient_evidence",
                          "reason": receipt["damage_discrimination"].get("reason", "damage_basin_not_verified")}
        demand = np.asarray(request, dtype=np.float64)
        if demand.shape != (len(candidates),) or not np.isfinite(demand).all() or np.any(demand < 0):
            raise ValueError("local_refine_eye_damage_nonfinite_or_outside_query")
        request = demand
    else:
        depth, _, target_coverage = _read_grid(spec, ray, target, direction, unit_mm, xy, key)
        opposite, _, opposite_coverage = _read_grid(spec, reference_ray, settings["reference"], direction, unit_mm, xy)
        diagnostic.update(coverage={"target": target_coverage, "reference": opposite_coverage})
        target_depth, fit = fit_eye_surface(xy, depth, opposite, local[candidates], target["canthal_width_mm"],
                                            learned=settings.get("learned"))
        diagnostic.update(fit=fit)
        if target_depth is None:
            return None, {**diagnostic, "status": "insufficient_evidence", "reason": fit["reason"]}
        actual_depth = (world[candidates]-origin) @ direction * unit_mm
        demand = target_depth-actual_depth
        if not np.isfinite(demand).all():
            return None, {**diagnostic, "status": "insufficient_evidence", "reason": "target_depth_not_finite"}
        # Zero-order and first-order fade at the ellipse rim.
        taper = np.square(np.maximum(0., 1.-radial[candidates]**2))
        request = np.maximum(0., demand-.015)*taper
    oblique = .965925826*direction+.258819045*axes[0]
    proposals = np.zeros(len(world), dtype=np.float64)
    point_unknown = 0
    for i, vertex in enumerate(candidates):
        if request[i] < MOTION_FLOOR_MM:
            continue
        _guard(spec)
        point = world[vertex]
        front = ray(point, direction, 250./unit_mm, 500./unit_mm)
        angle = ray(point, oblique, 180./unit_mm, 360./unit_mm)
        if (front is None or angle is None or front[2] != key or angle[2] != key
                or front[3] != writable or angle[3] != writable
                or max(np.linalg.norm(front[0]-point), np.linalg.norm(angle[0]-point))*unit_mm > FIRST_HIT_TOL_MM
                or vertex not in obj.data.polygons[front[1]].vertices
                or vertex not in obj.data.polygons[angle[1]].vertices):
            point_unknown += 1
            continue
        proposals[vertex] = request[i]
    diagnostic["visibility_withheld_vertices"] = point_unknown
    diagnostic["before_limits_significant_positive_vertices"] = int((request >= MOTION_FLOOR_MM).sum())
    limited, bounds = limited_field(proposals, scope["weights"], scope["edges"], scope["lengths"]*1000.,
                                    amount*1000., .55)
    diagnostic.update(bounds)
    if discriminate:
        diagnostic.update(considered_native_vertices=candidates.tolist(),
                          proposed_native_vertices=np.flatnonzero(limited).tolist(),
                          preserved_native_edges="unproved_or_outside_support_and_registered_hard_regions")
    if np.count_nonzero(limited > MOTION_FLOOR_MM) < 4:
        return None, {**diagnostic, "status": "unchanged",
                      "reason": "visible_same_layer_shape_gain_below_safe_motion_floor"}
    diagnostic.update(status="proposed", proposed_total_mm=float(limited.sum()), proposed_peak_mm=float(limited.max()),
                      proposed_vertices=int(np.count_nonzero(limited)),
                      requested_center_outward_mm=float(demand[np.argmin(radial[candidates])]))
    return limited[:, None] * direction / unit_mm, diagnostic
