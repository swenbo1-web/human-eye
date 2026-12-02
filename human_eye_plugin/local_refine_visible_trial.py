"""One-shot, scoped confirmation for a fixed lift on the proved visible support."""
from __future__ import annotations

import numpy as np

from . import local_refine_occlusion as occlusion


def same_points(left, right):
    left = np.asarray(left, dtype=np.float32)
    right = np.asarray(right, dtype=np.float32)
    return np.array_equal(left.view(np.uint32), right.view(np.uint32))


def refusal(scope, reason, evidence=None):
    return {"status": "no_repair", "reason": reason, "scope_ref": scope["ref"],
            "existing_preview_ref": scope["active"], "base_geometry_sha256": scope["original"].geometry(),
            "wrote_shape_key": False, "read_only": True, "trial_attempt_consumed": False,
            **({"visible_support": public(evidence)} if evidence is not None else {})}


def public(proof, detail=False):
    if detail:
        return proof
    result = {key: proof[key] for key in (
        "status", "reason", "fixed_vertices", "suppressed_vertices", "retained_moved_vertex_count",
        "retained_face_count", "registered_center", "target_depth_mm", "support_geometry_sha256",
        "plan_ref", "scope_ref", "basis_preview_ref", "strength", "preview_ref",
        "before_geometry_sha256", "evaluated_geometry_sha256") if key in proof}
    if "frozen_pairs" in proof:
        result["frozen_pair_count"] = len(proof["frozen_pairs"])
    for endpoint in ("before", "forecast", "selected_basis"):
        item = proof.get(endpoint)
        if item is not None:
            result[endpoint] = {k: item[k] for k in ("status", "reason", "coverage", "work", "wall_ns")
                                if k in item}
    return result


def unchanged_basis(scope, root, live, desired):
    fixed = np.flatnonzero(~np.any(desired != root, axis=1))
    return same_points(live.points[fixed], root[fixed])


def plan(spec, scope, obj):
    from . import local_refine_native as n

    strength = spec["strength"]
    n.require(spec["scope_ref"] == scope["ref"] and scope["goal"] == "lift_dent"
              and strength in n.STRENGTH_FRACTIONS and "regional_selected" not in scope,
              "local_refine_visible_lift_requires_current_fixed_lift_scope")
    live = n.verify_unchanged_context(scope, obj, spec)
    scope.pop("visible_lift_plan", None)
    limits = spec.get("trial_limits")
    n.require(limits is None or (strength in limits["strengths"]
              and scope.get("bounded_trial_attempts", 0) < limits["attempts"]),
              "local_refine_visible_lift_outside_authorized_attempt_or_strength")
    if "visible_lift_previous" in scope:
        return refusal(scope, "local_refine_revert_visible_lift_before_another_layer")
    scale, radius = scope["metres"], scope["radius"]
    delta = scope["weights"][:, None] * scope["direction"] * (n.STRENGTH_FRACTIONS[strength] * radius / scale)
    root = n.sparse_forecast_key(scope, obj)
    if root is None:
        return refusal(scope, "local_refine_visible_lift_original_key_mix_unverified")
    original = scope["original"]
    subject = ("object", obj.name_full)
    ray = spec["registration"]["visibility_ray"]
    row = spec["registration"]["source_triangle"]
    full = n.shape_key_write_coordinates(root, delta, original.matrix)
    proof, masked, allowance = occlusion.visible_plan(
        scope["before_contact"], subject, full, writable=scope["eligible"], hard=scope["hard"],
        registered_row=row, origin=ray["origin_world"], direction=n.unit(ray["direction_world"]),
        reach=ray["max_distance_world"], tolerance=n.POSITION_TOLERANCE_M / scale, metres=scale,
        guard=lambda: n.guard_deadline(spec))
    if masked is None:
        return refusal(scope, proof["reason"], proof)
    if not unchanged_basis(scope, root, live, masked):
        return refusal(scope, "local_refine_visible_lift_selected_draft_fixed_vertices_differ", proof)
    moving = np.any(masked != root, axis=1)
    selected = scope["active"] is not None
    if selected:
        current = n.current_deformation_proof(spec, scope, live)
        covered = scope.get("deformation_mask")
        if current.get("status") != "clear" or covered is None or (moving & ~covered).any():
            return refusal(scope, "local_refine_visible_lift_selected_draft_support_unverified", proof)
        proof["selected_basis"] = current["after"]
    delta[np.asarray(proof["fixed_vertices"], dtype=np.intp)] = 0
    a, b = scope["edges"].T
    slope = float(np.max(np.linalg.norm(delta[a]-delta[b], axis=1) * scale / np.maximum(scope["lengths"], 1e-12)))
    if slope > n.MAX_SLOPE:
        return refusal(scope, "local_refine_visible_lift_mask_exceeds_original_slope_limit", proof)
    weights = np.asarray(spec["registration"]["barycentric"], dtype=np.float64)
    anchor_vertices = original.faces[row]
    applied_mm = ((weights @ (masked[anchor_vertices] - root[anchor_vertices])) @ original.matrix[:3, :3].T
                  * scale * 1000)
    token = n.token("visible-lift-plan")
    proof.update(plan_ref=token, scope_ref=scope["ref"], basis_preview_ref=scope["active"], strength=strength,
                 before_geometry_sha256=live.geometry(), support_geometry_sha256=n.arrays_digest(masked),
                 retained_moved_vertex_count=int(moving.sum()),
                 retained_face_count=int(np.count_nonzero(moving[original.faces].any(axis=1))),
                 registered_center={"source_triangle":row, "displacement_mm":float(np.linalg.norm(applied_mm))},
                 target_depth_mm=None)
    n.guard_deadline(spec)
    scope["visible_lift_plan"] = {"proof":proof, "delta":delta, "forecast":masked, "root":root, "moving":moving,
                                  "allowance":allowance, "registration":n.fingerprint(spec["registration"])}
    return {"status":"visible_lift_plan", "plan_ref":token, "scope_ref":scope["ref"], "strength":strength,
            "read_only":True, "wrote_shape_key":False, "trial_attempt_consumed":False, "writes":0,
            "visible_support":public(proof, spec.get("support_detail")=="faces")}


def claim(spec, scope, live):
    from . import local_refine_native as n

    reference = spec.get("visible_lift_plan_ref")
    proposal = scope.get("visible_lift_plan")
    if reference is None:
        scope.pop("visible_lift_plan", None)
        return None
    n.require(spec["edit"] == "lift_dent" and proposal is not None,
              "local_refine_visible_lift_plan_expired")
    proof = proposal["proof"]
    n.require((reference, spec["scope_ref"], spec["strength"], scope["active"], live.geometry(),
               n.fingerprint(spec["registration"])) == (proof["plan_ref"], proof["scope_ref"], proof["strength"],
               proof["basis_preview_ref"], proof["before_geometry_sha256"], proposal["registration"]),
              "local_refine_visible_lift_plan_expired")
    return scope.pop("visible_lift_plan")


def endpoint(proposal):
    proof = proposal["proof"]
    return proof["selected_basis"] if "selected_basis" in proof else proof["before"]


def actual_matches(proposal, after):
    return same_points(after.points, proposal["forecast"])


def record(scope, proposal, previous, old_coordinates):
    scope.pop("visible_lift_support", None)
    scope.pop("visible_lift_previous", None)
    if proposal is None:
        return {}
    accepted = {**proposal["proof"], "preview_ref":scope["active"],
                "evaluated_geometry_sha256":scope["evaluated"]}
    scope["visible_lift_support"] = accepted
    if previous is not None:
        scope["visible_lift_previous"] = (previous, old_coordinates)
    return {"visible_support":public(accepted)}


def prior_state(scope):
    if scope["active"] is None:
        return None
    return {key: scope[key] for key in (
        "active", "write_digest", "evaluated", "strength", "stroke_mode",
        "deformation_visibility", "deformation_contact_snapshot", "deformation_mask", "visible_lift_support")
            if key in scope}


def revert_previous(spec, scope, obj):
    from . import local_refine_native as n

    saved, target = scope["visible_lift_previous"]
    live = n.verify_unchanged_context(scope, obj, spec)
    key = n.owned_key_live(scope, obj)
    current = n.coordinates(key.data, "co", 3, np.float32)
    def write(values):
        n.mutation_update(scope, obj, lambda: key.data.foreach_set("co", values.ravel()))

    try:
        write(target)
        restored = n.mesh_read(obj)
        exact = (restored.geometry() == saved["evaluated"]
                 and same_points(n.coordinates(key.data, "co", 3, np.float32), target))
        n.require(exact, "local_refine_visible_lift_prior_restore_unverified")
        n.guard_deadline(spec)
    except Exception:
        try:
            write(current)
            n.require(n.verify_unchanged_context(scope, obj, spec, check_deadline=False).geometry() == live.geometry(),
                      "local_refine_visible_lift_prior_restore_rollback_unverified")
        except Exception:
            scope["dirty"] = True
            raise RuntimeError("local_refine_visible_lift_prior_restore_rollback_unverified")
        raise

    scope.update(saved, review=None)
    scope.pop("visible_lift_previous")
    scope.pop("visible_lift_plan", None)
    if "visible_lift_support" not in saved:
        scope.pop("visible_lift_support", None)
    return {"status":"reverted", "preview_ref":spec["preview_ref"], "owned_key_removed":False,
            "restored_selected_preview_ref":scope["active"], "selected_draft_restored_exactly":True,
            "scope_ref":scope["ref"],
            "base_evaluated_geometry_exact":False, "evaluated_geometry_sha256":scope["evaluated"],
            "shape_key_coordinate_sha256":scope["write_digest"]}