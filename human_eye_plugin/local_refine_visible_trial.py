"""One-shot, scoped confirmation for a fixed lift on the proved visible support."""
from __future__ import annotations

from math import fsum, isfinite, nextafter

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
        "before_geometry_sha256", "evaluated_geometry_sha256", "center_nose_balance") if key in proof}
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
    if "center_preview_ref" in spec:
        from .local_refine_balance_route import balance_offer

        delta, masked = balance_offer(spec, scope, obj, live, delta, root, masked, proof, allowance)
        moving = np.any(masked != root, axis=1)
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
    scope.pop("visible_lift_measurement", None)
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
        "deformation_visibility", "deformation_contact_snapshot", "deformation_mask", "visible_lift_support",
        "visible_lift_measurement")
            if key in scope}


def revert_previous(spec, scope, obj):
    from . import local_refine_native as n

    saved, target = scope["visible_lift_previous"]
    live = n.verify_unchanged_context(scope, obj, spec)
    retired = None
    if spec.get("center_nose_balance") is True:
        from .local_refine_balance_route import comparison_draft

        retired = comparison_draft(scope, live, saved)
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
    for name in ("visible_lift_support", "visible_lift_measurement"):
        if name not in saved:
            scope.pop(name, None)
    if retired is not None:
        scope["retired_center_draft"] = retired
    return {"status":"reverted", "preview_ref":spec["preview_ref"], "owned_key_removed":False,
            "restored_selected_preview_ref":scope["active"], "selected_draft_restored_exactly":True,
            "scope_ref":scope["ref"],
            "base_evaluated_geometry_exact":False, "evaluated_geometry_sha256":scope["evaluated"],
            "shape_key_coordinate_sha256":scope["write_digest"]}
def section_delta(earlier, later, *, from_original, uncertainty=None, drift_limit=None):
    """Compare actual endpoints on the common registered, original-anchored sightline."""
    unknown = {"status": "unknown", "reason": "section_endpoints_or_material_binding_unverified"}
    if not earlier or not later or earlier.get("status") != "measured" or later.get("status") != "measured":
        return unknown
    before = earlier["before" if from_original else "after"]
    after = later["after"]
    if before.get("status") != "measured" or after.get("status") != "measured":
        return unknown
    if not from_original:
        if (earlier["before"] != later["before"] or earlier["full_width_mm"] != later["full_width_mm"]
                or drift_limit is None):
            return unknown
        drift = [row.get("max_material_tangent_drift_mm") for row in (earlier, later)]
        if not all(value is not None and isfinite(value) and value >= 0 for value in drift):
            return unknown
        upper = nextafter(fsum(nextafter(value, float("inf")) for value in drift), float("inf"))
        if upper > drift_limit:
            return {**unknown, "reason": "combined_material_tangent_drift_exceeds_limit"}
    depth0, depth1 = before.get("center_sag_mm"), after.get("center_sag_mm")
    if uncertainty is None or any(value is None or not isfinite(value) for value in (depth0, depth1)):
        return unknown
    delta = depth0 - depth1
    change = ("within_error" if abs(delta) <= uncertainty else
              "shallower_at_center" if delta > 0 else "deeper_at_center")
    return {"status": "measured", "before_center_sag_mm": depth0, "after_center_sag_mm": depth1,
            "center_sag_decrease_mm": delta, "shape_change": change}


def preview_comparison(spec, scope, obj, live, after, snapshot, previous):
    """Attach read-only comparison evidence to an already accepted native stroke."""
    from . import local_refine_native as n

    profile = n.live_profile_summary(spec, scope, obj, after, snapshot, None)
    registration = spec["registration"]
    if not spec.get("session_id") or "frame" not in registration:
        return {"local_profile": profile}
    original = scope["original"]
    base_sha, current_sha = original.geometry(), after.geometry()
    earlier_ref = previous["active"] if previous is not None else None
    earlier_sha = previous["evaluated"] if previous is not None else base_sha
    source = scope["visible_lift_support"]

    def endpoint(kind, ref, digest):
        return {"kind": kind, "preview_ref": ref, "evaluated_geometry_sha256": digest}

    baseline = endpoint("original", None, base_sha)
    current = endpoint("current_active", scope["active"], current_sha)
    basis = endpoint("previous_active", earlier_ref, earlier_sha) if previous is not None else baseline
    binding = {"session_id": spec["session_id"], "scope_ref": scope["ref"], "object_name": obj.name_full,
               "source_triangle": registration["source_triangle"], "frame": registration["frame"],
               "layer": n.KEY_NAME, "original": baseline, "previous": basis, "current": current}
    stamp = n.fingerprint([registration, spec.get("visual")])
    remembered = previous.get("visible_lift_measurement") if previous else None
    earlier_profile = remembered["profile"] if remembered and remembered["stamp"] == stamp else None

    def bound(measure, ref, digest):
        return measure and measure.get("binding") == {
            "phase": "active_trial", "scope_ref": scope["ref"], "preview_ref": ref, "before_preview_ref": None,
            "before_geometry_sha256": base_sha, "current_geometry_sha256": digest}

    current_profile = profile if bound(profile, scope["active"], current_sha) else {}
    paired = (bound(earlier_profile, earlier_ref, earlier_sha) and all(
        earlier_profile.get(key) == current_profile.get(key) and current_profile.get(key) is not None
        for key in ("registered_triangle", "origin_world", "units_m", "comparison_uncertainty_mm",
                    "depth_uncertainty_mm", "material_drift_limit_mm")))
    uncertainty = current_profile.get("comparison_uncertainty_mm")
    drift_limit = current_profile.get("material_drift_limit_mm")
    sections = {}
    for name, row in current_profile.get("sections", {}).items():
        cumulative = section_delta(row, row, from_original=True, uncertainty=uncertainty)
        incremental = (cumulative if previous is None else section_delta(
            earlier_profile.get("sections", {}).get(name) if paired else None,
            row, from_original=False, uncertainty=uncertainty, drift_limit=drift_limit))
        sections[name] = {"full_width_mm": row["full_width_mm"], "relative_to_previous": incremental,
                          "relative_to_original": cumulative}
    if not sections:
        for axis in ("horizontal", "vertical"):
            for divisor in (4, 2):
                unknown = {"status": "unknown", "reason": "registered_section_unverified"}
                sections[f"{axis}_radius_div_{divisor}"] = {
                    "full_width_mm": 2000 * registration["max_radius_m"] / divisor,
                    "relative_to_previous": unknown, "relative_to_original": unknown}

    proof = n.current_deformation_proof(spec, scope, after)
    before_proof, current_proof = (proof.get(key, {}) for key in ("before", "after"))
    clear = (proof.get("status") == "clear" and before_proof.get("status") == "clear"
             and current_proof.get("status") == "clear")
    basis_bound = (source["basis_preview_ref"] == earlier_ref and source["before_geometry_sha256"] == earlier_sha
                   and live.geometry() == earlier_sha and source["evaluated_geometry_sha256"] == current_sha)
    unknown_center = {"status": "unknown", "reason": "registered_center_or_actual_endpoint_unverified"}
    centers = {"relative_to_previous": unknown_center, "relative_to_original": unknown_center}
    if clear and basis_bound:
        ids = original.faces[registration["source_triangle"]]
        weights = np.asarray(registration["barycentric"], dtype=np.float64)
        weights = weights / weights.sum()
        outward = n.unit(registration["view_direction_outward"])
        for label, start in (("relative_to_previous", live), ("relative_to_original", original)):
            move = weights @ (after.world[ids] - start.world[ids]) * scope["metres"] * 1000
            signed = float(move @ outward)
            centers[label] = {"status": "measured", "outward_mm": signed, "distance_mm": float(np.linalg.norm(move)),
                              "direction": "outward" if signed > 0 else "inward" if signed < 0 else "unchanged"}
    if not basis_bound:
        for row in sections.values():
            row["relative_to_previous"] = {"status": "unknown", "reason": "actual_previous_endpoint_unverified"}
    visible = {"status": "clear" if clear and basis_bound else "unknown",
               "scope": "actual_changed_faces_in_registered_finite_direction",
               "previous_changed_face_count": before_proof.get("coverage", {}).get("changed_faces"),
               "current_changed_face_count": current_proof.get("coverage", {}).get("changed_faces")}
    comparison = {"binding": binding, "center": centers, "sections": sections, "visibility": visible,
                  "section_sightline": "fixed_to_original_registration_for_both_drafts",
                  "section_comparison_uncertainty_mm": uncertainty, "healthy_depth_mm": None, "writes": 0}
    scope["visible_lift_measurement"] = {"stamp": stamp, "profile": profile, "comparison": comparison}
    return {"local_profile": profile, "draft_comparison": comparison}


def review_comparison(scope, digest):
    evidence = scope.get("visible_lift_measurement")
    if evidence is None:
        return {}
    comparison = evidence["comparison"]
    binding = comparison["binding"]
    current = binding["current"]
    if (binding["scope_ref"], current["preview_ref"], current["evaluated_geometry_sha256"]) != (
            scope["ref"], scope["active"], digest):
        return {}
    return {"draft_comparison": comparison}
