"""Screened native transition for sparse, explicitly registered eye-shape references."""
from __future__ import annotations

from time import perf_counter_ns

import numpy as np


HEIGHT_ERROR_MM = .003
FIXED_SOLVER_ITERATIONS = 280
SLOPE_LIMIT_FOR_FORECAST = .539
ROUNDED_CAP_RESERVE = .002


def validate_eye_guide(guide):
    fields = {"axis_direction", "material", "guide_points", "center_index", "match_total_mm", "fixed_vertices"}
    if (type(guide) is not dict or guide.keys() != fields or guide["axis_direction"] != "outward"
            or type(guide["material"]) is not str or not 1 <= len(guide["material"]) <= 100
            or type(guide["guide_points"]) is not list or not 3 <= len(guide["guide_points"]) <= 9
            or type(guide["center_index"]) is not int or not 0 <= guide["center_index"] < len(guide["guide_points"])):
        raise ValueError("local_refine_eye_guide_registration_invalid")
    fixed = guide["fixed_vertices"]
    if (type(fixed) is not list or len(fixed) > 32 or any(type(item) is not int or item < 0 for item in fixed)
            or len(set(fixed)) != len(fixed)):
        raise ValueError("local_refine_eye_guide_fixed_native_vertices_invalid")
    total = guide["match_total_mm"]
    if total is not None and (type(total) not in (int,float) or not 0. <= total <= 35.):
        raise ValueError("local_refine_eye_guide_dose_target_invalid")
    seen = set()
    for point in guide["guide_points"]:
        if (type(point) is not dict or point.keys() != {"triangle","barycentric","target_depth_mm"}
                or type(point["triangle"]) is not int or point["triangle"] < 0
                or type(point["barycentric"]) is not list or len(point["barycentric"]) != 3
                or any(type(value) not in (int,float) or not 0. <= value <= 1. for value in point["barycentric"])
                or abs(sum(point["barycentric"])-1.) > 1e-6
                or type(point["target_depth_mm"]) not in (int,float)
                or not -10000. <= point["target_depth_mm"] <= 10000.):
            raise ValueError("local_refine_eye_guide_material_point_invalid")
        identity = point["triangle"], tuple(point["barycentric"])
        if identity in seen:
            raise ValueError("local_refine_eye_guide_duplicate_material_point")
        seen.add(identity)
    return guide


def _guard(spec):
    if perf_counter_ns() >= spec["deadline_ns"]:
        raise ValueError("local_refine_eye_guide_deadline")


def _constraints(incidence, edge_limits, peak_limit, total_limit, match_total):
    before = len(incidence)
    identity = np.eye(incidence.shape[1])
    rows = np.vstack([identity, incidence])
    low = np.r_[np.zeros(len(identity)), -edge_limits]
    high = np.r_[np.full(len(identity),peak_limit),edge_limits]
    if not match_total:
        # Scale the sum constraint so it is measured in per-vertex-length units.
        average = np.ones(len(identity))/len(identity)
        rows = np.vstack((rows,average))
        low = np.r_[low,0.]
        high = np.r_[high,total_limit/len(identity)]
    return rows, low, high


def _bounded_solution(H, goal, rows, low, high, fixed, wanted, guard):
    """Small deterministic equality-constrained quadratic program with box projections."""
    rho = 7.
    core = H + rho*(rows.T @ rows)
    core_inv = np.linalg.solve(core,np.eye(len(core)))
    equality_map = core_inv @ fixed.T @ np.linalg.inv(fixed @ core_inv @ fixed.T)
    primal_map = core_inv @ (rho*rows.T)
    start = core_inv @ goal
    dual = np.zeros(len(rows))
    clipped = np.zeros_like(dual)
    for i in range(FIXED_SOLVER_ITERATIONS):
        if i % 24 == 0:
            guard()
        value = start + primal_map @ (clipped-dual)
        value += equality_map @ (wanted-fixed @ value)
        represented = rows @ value
        clipped = np.clip(represented+dual,low,high)
        dual += represented-clipped
        if i >= 24 and np.max(np.abs(represented-clipped)) < .00002 and np.max(np.abs(dual)) < 2e3:
            break
    error = float(np.max(np.maximum(low-represented,represented-high)))
    if error > .0005:
        return None, i+1, error
    value = np.clip(value,low[:len(value)],high[:len(value)])
    value[value < .00004] = 0.
    return value,i+1,error


def guided_field(weights, edges, lengths_mm, picks, guides, demand_mm, center_index, amount_mm,
                 total_match, allowed, guard):
    """Calculate the whole field from sparse guide values on an unchanged native graph."""
    ids = np.flatnonzero(allowed)
    if not 4 <= len(ids) <= 256:
        return None, {"reason":"eye_guide_original_authorized_graph_unavailable"}
    index = np.full(len(allowed),-1,dtype=np.int32)
    index[ids] = np.arange(len(ids))
    enabled = allowed[edges].any(axis=1)
    local_edges = index[edges[enabled]]
    lengths = np.maximum(lengths_mm[enabled], .025)
    G = np.zeros((len(local_edges),len(ids)))
    for side in (0,1):
        permitted = local_edges[:,side] >= 0
        G[np.flatnonzero(permitted),local_edges[permitted,side]] = 1.-2.*side
    assignments = index[picks]
    P = np.zeros((len(guides),len(ids)))
    for ii,(row,coeff) in enumerate(zip(assignments,guides,strict=True)):
        valid = row >= 0
        P[ii,row[valid]] = coeff[valid]
    if demand_mm[center_index] <= HEIGHT_ERROR_MM:
        if float(np.max(demand_mm)) <= HEIGHT_ERROR_MM:
            return None, {"reason":"eye_guide_current_surface_already_within_sparse_reference_error"}
        return None, {"reason":"eye_guide_registered_center_has_no_authorized_positive_change"}
    peak_limit = amount_mm-ROUNDED_CAP_RESERVE
    total_limit = amount_mm*float(weights.sum()) - .004
    center = P[center_index]
    minimum_center_dose = float(demand_mm[center_index] / max(center.max(),1e-9))
    if center.sum()*peak_limit + HEIGHT_ERROR_MM < demand_mm[center_index] or minimum_center_dose > total_limit:
        return None, {"reason":"eye_guide_center_not_reachable_under_original_limits"}
    if peak_limit <= 0. or total_limit <= 0.:
        return None, {"reason":"eye_guide_no_original_step_allowance"}
    # Squared-gradient and screened harmonic interpolation while preserving
    # existing authored geometry. At fixed skin edges the displacement is zero.
    differences = G / np.maximum(lengths[:,None], .33)
    degree = np.maximum(np.abs(G).sum(axis=0),1.)
    laplacian = G.T @ differences / degree[:,None]
    stiffness = .075/(.08 + weights[ids]/max(weights[ids].max(),1e-10))
    H = np.diag(stiffness) + 2.2*(differences.T @ differences) + 4.0*(laplacian.T @ laplacian)
    H += 8.*(P.T @ P)
    target = 8.*(P.T @ demand_mm)
    chosen = None
    attempts = []
    for match in ([True,False] if total_match is not None else [False]):
        if match and not (minimum_center_dose <= total_match <= total_limit):
            attempts.append({"matched_dose_equality":True,"reason":"target_total_outside_original_limits"})
            continue
        B,low,high = _constraints(G,SLOPE_LIMIT_FOR_FORECAST*lengths,peak_limit,total_limit,match)
        equality = center[None,:]
        values = np.array([demand_mm[center_index]])
        if match:
            equality = np.vstack([equality,np.ones(len(center))/len(center)])
            values = np.r_[values,total_match/len(center)]
        try:
            step, iterations, error = _bounded_solution(H,target,B,low,high,equality,values,guard)
        except np.linalg.LinAlgError:
            attempts.append({"matched_dose_equality":match,"reason":"original_graph_system_not_solvable"})
            continue
        attempts.append({"matched_dose_equality":match,"iterations":iterations,"bound_residual_mm":error})
        if step is None:
            continue
        forecast_center = float(center @ step)
        max_gradient = float(np.max(np.abs(G @ step)/lengths))
        if (abs(forecast_center-demand_mm[center_index]) > HEIGHT_ERROR_MM
                or step.sum() > total_limit + .001 or max_gradient > .543):
            continue
        chosen = step
        break
    if chosen is None:
        return None, {"reason":"eye_guide_kept_original_no_admissible_center_and_transition","attempts":attempts}
    result = np.zeros(len(weights))
    result[ids] = chosen
    attained = P @ chosen
    return result, {"considered_native_vertices":ids.tolist(),"proposed_native_vertices":np.flatnonzero(result).tolist(),
                    "requested_center_outward_mm":float(demand_mm[center_index]),
                    "estimated_center_outward_mm":float(attained[center_index]),
                    "reference_total_mm":total_match,"estimated_total_mm":float(result.sum()),
                    "estimated_peak_mm":float(result.max()),
                    "guide_requested_outward_mm":demand_mm.tolist(),"guide_estimated_outward_mm":attained.tolist(),
                    "preflight_maximum_gradient":float(np.max(np.abs(G @ chosen)/lengths)),"attempts":attempts}


def reconstruct_guided_delta(spec, scope, obj, amount):
    from .local_refine_eye_surface import _ray_access, _read_frame

    guide = validate_eye_guide(spec["eye_transition_guide"])
    origin = scope["original"]
    direction = scope["direction"]
    units = 1000.*scope["metres"]
    authored_material = spec["eye_surface"]["material"]
    if guide["material"] != authored_material:
        raise ValueError("local_refine_eye_guide_material_does_not_match_registered_write_layer")
    base, axes, _ = _read_frame(spec["eye_surface"]["target"],direction,units)
    ray, slot, _ = _ray_access(spec,obj,origin,authored_material,(),authored_material,direction)
    first = ray(scope["anchor"],direction,250./units,500./units)
    if first is None or first[3] != slot:
        return None, {"status":"insufficient_evidence","reason":"eye_guide_live_anchor_is_not_original_visible_skin"}
    angles = [direction,.965925826*direction+.258819045*axes[0]]
    choices = []
    barycentric_rows = []
    depths = []
    witnesses = []
    world = origin.world
    for point in guide["guide_points"]:
        triangle = point["triangle"]
        if triangle >= len(origin.faces):
            raise ValueError("local_refine_eye_guide_native_triangle_expired")
        vertices = origin.faces[triangle]
        bary = np.asarray(point["barycentric"],dtype=np.float64)
        where = bary @ world[vertices]
        distance_mm = float(np.linalg.norm((where-base) @ axes.T)*units)
        rays = [ray(where,angle,250./units,500./units) for angle in angles]
        if (distance_mm > 8.5 or any(item is None or item[2] != first[2] or item[3] != slot
                                    or np.linalg.norm(item[0]-where)*units > .025 for item in rays)
                or not any(item[1] == int(origin.polygons[triangle]) for item in rays)):
            return None, {"status":"insufficient_evidence","reason":"eye_guide_live_two_view_material_point_unproven",
                          "first_unproven_triangle":triangle,"verified_guide_points":witnesses}
        depth_mm = float(where @ direction)*units
        choices.append(vertices)
        barycentric_rows.append(bary)
        depths.append(max(0.,point["target_depth_mm"]-depth_mm))
        witnesses.append({"triangle":triangle,"polygon":int(origin.polygons[triangle]),
                          "xy_mm":((where-base) @ axes.T * units).tolist(),
                          "native_vertices":vertices.tolist(),"barycentric":bary.tolist(),
                          "before_depth_mm":depth_mm,"reference_depth_mm":point["target_depth_mm"]})
        _guard(spec)
    if guide["guide_points"][guide["center_index"]]["triangle"] != spec["registration"]["source_triangle"]:
        return None, {"status":"insufficient_evidence","reason":"eye_guide_center_is_not_original_registered_triangle"}
    allowed = scope["weights"] > 0.
    fixed = guide["fixed_vertices"]
    if any(index >= len(allowed) for index in fixed):
        raise ValueError("local_refine_eye_guide_fixed_native_index_expired")
    allowed[fixed] = False
    field, receipt = guided_field(scope["weights"],scope["edges"],scope["lengths"]*1000.,
                                  np.array(choices),np.array(barycentric_rows),np.array(depths),
                                  guide["center_index"],amount*1000.,guide["match_total_mm"],
                                  allowed,lambda: _guard(spec))
    receipt.update(eye_transition_guide=True,guide_points_verified=witnesses,
                   registered_fixed_visible_boundary_vertices=fixed,
                   readonly_reference_is_edit_permission=False)
    if field is None:
        return None, {"status":"unchanged",**receipt}
    if np.count_nonzero(field > .005) < 4:
        return None, {"status":"unchanged",**receipt,"reason":"eye_guide_admissible_effect_below_original_motion_floor"}
    return field[:,None] * direction/units, {"status":"proposed",**receipt}
