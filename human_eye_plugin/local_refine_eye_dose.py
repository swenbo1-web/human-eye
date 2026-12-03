"""Check one reconstruction dose in registered scene units and physical metres."""

import numpy as np

from . import local_refine_occlusion as occlusion
from .local_refine_eye_surface import reconstruct_delta


def dose(scope, delta, metres_distance, amount, inward_tolerance_m=0.):
    total = float(metres_distance.sum())
    cap = float(amount * scope["weights"].sum())
    if (not np.isfinite(metres_distance).all() or total > cap or
            np.min(delta @ scope["direction"]) * scope["metres"] < -inward_tolerance_m):
        raise ValueError("local_refine_eye_surface_outside_allowed_outward_dose")
    return {"actual_total_displacement_mm": total * 1000, "actual_total_dose_limit_mm": cap * 1000}


def propose(spec, scope, obj, live, amount):
    from . import local_refine_native as native
    from .local_refine_visible_trial import unchanged_basis

    native.require(scope["active"] is None and "eye_surface" in spec,
                   "local_refine_eye_surface_requires_original_live_scope")
    work = {"allowance": occlusion._Allowance(), "prefilter": True}
    if "expression_repair" in spec:
        from .local_refine_expression_native import estimate_delta,oblique_check

        work["secondary_view"] = oblique_check(spec)
        delta, estimate = estimate_delta(spec,scope,obj,live,amount)
    elif "eye_transition_guide" in spec:
        from .local_refine_eye_guide import reconstruct_guided_delta

        delta, estimate = reconstruct_guided_delta(spec, scope, obj, amount)
    else:
        delta, estimate = reconstruct_delta(spec, scope, obj, amount)
    if delta is None:
        return delta, estimate, work, None
    scale = scope["metres"]
    dose(scope, delta, np.linalg.norm(delta, axis=1)*scale, amount)
    if not spec.get("eye_surface_visible_only"):
        return delta, estimate, work, None

    def unavailable(reason):
        return None, {**estimate, "status": "insufficient_evidence", "reason": reason}, work, None

    root = native.sparse_forecast_key(scope, obj)
    if root is None:
        return unavailable("local_refine_eye_surface_visible_only_original_mix_unverified")
    forecast = native.shape_key_write_coordinates(root, delta, live.matrix)
    registration = spec["registration"]
    ray = registration["visibility_ray"]
    proof, subset, _ = occlusion.visible_plan(
        scope["before_contact"], ("object", obj.name_full), forecast,
        writable=scope["eligible"], hard=scope["hard"], registered_row=registration["source_triangle"],
        origin=ray["origin_world"], direction=native.unit(ray["direction_world"]),
        reach=ray["max_distance_world"], tolerance=native.POSITION_TOLERANCE_M/scale, metres=scale,
        guard=lambda: native.guard_deadline(spec), **work)
    estimate["optional_visible_support"] = proof
    if proof["status"] == "unneeded":
        return delta, estimate, work, proof["before"]
    if subset is None or not unchanged_basis(scope, root, live, subset):
        return unavailable(proof["reason"] or "local_refine_eye_surface_retained_geometry_unverified")
    fixed = np.asarray(proof["fixed_vertices"], dtype=np.intp)
    delta = delta.copy()
    delta[fixed] = 0.
    check = native.shape_key_write_coordinates(root, delta, live.matrix)
    if not np.array_equal(check, subset):
        return unavailable("local_refine_eye_surface_retained_rounded_coordinates_unverified")
    active = np.any(check != root, axis=1)
    if np.count_nonzero(active) < 4:
        return unavailable("local_refine_eye_surface_retained_support_too_small")
    rows = delta[scope["edges"]]
    slope = np.max(np.linalg.norm(rows[:, 0]-rows[:, 1], axis=1)*scale / np.maximum(scope["lengths"], 1e-12))
    if slope > native.MAX_SLOPE:
        return unavailable("local_refine_eye_surface_retained_support_over_slope_limit")
    return delta, estimate, work, proof["before"]


def assess(spec):
    """Return the bound proposal and non-writing reasons before an explicit trial."""
    import bpy
    from . import local_refine_native as native

    native.isolated_file(spec)
    state = bpy.app.driver_namespace.get(native.STORE, {"scope": None})
    scope, obj = native.bound_scope(state, spec)
    armed = ("eye_transition_guide" in spec if spec["op"] == "assess_eye_transition"
             else spec.get("eye_damage_discrimination") is True)
    native.require(armed and scope["goal"] == "reconstruct_eye"
                   and scope["ref"] == spec["scope_ref"] and scope["active"] is None,
                   "local_refine_eye_assessment_requires_current_original_scope")
    strength = spec["strength"]
    limits = spec.get("trial_limits", {"strengths": native.STRENGTH_FRACTIONS})
    native.require(strength in limits["strengths"] and strength in native.STRENGTH_FRACTIONS,
                   "local_refine_eye_damage_requested_strength_not_authorized")
    live = native.verify_unchanged_context(scope, obj, spec)
    delta, evidence, _, proof = propose(spec, scope, obj, live, native.STRENGTH_FRACTIONS[strength]*scope["radius"])
    native.verify_unchanged_context(scope, obj, spec)
    return {"status": "assessed", "reads": "registered_current_skin", "writes": 0, "read_only": True,
            "strength": strength, "scope_ref": scope["ref"], "object": obj.name,
            "native_source_triangle": spec["registration"]["source_triangle"],
            "evaluated_geometry_sha256": live.geometry(), "surface_estimate": evidence,
            "visible_support": proof, "draft_eligibility": "proposal_only" if delta is not None else "keep_original"}
