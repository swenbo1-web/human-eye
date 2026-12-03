"""Bind the two real earlier lifts to a reduced, prospective visible lift."""

import bpy
import numpy as np

from . import local_refine_occlusion as occlusion
from .local_refine_live_opposite_eye import _same_context
from .local_refine_opposite_eye_registration import validate_live_scope
from .local_refine_profile_context import material_receipt, native_endpoint
from .local_refine_visible_trial import same_points


def comparison_draft(scope, live, previous):
    proof = scope.get("visible_lift_support", {})
    old = previous.get("visible_lift_support", {})
    if (scope["strength"] == "light" and previous.get("strength") == "subtle"
            and "center_nose_balance" not in proof and "center_nose_balance" not in old
            and proof.get("preview_ref") == scope["active"]
            and proof.get("basis_preview_ref") == previous["active"]
            and proof.get("evaluated_geometry_sha256") == live.geometry()):
        return {"preview_ref": scope["active"], "basis": previous["active"], "native": live,
                "snapshot": scope["deformation_contact_snapshot"], "fixed_vertices": proof["fixed_vertices"]}
    return None


def balance_offer(spec, scope, obj, live, light_delta, root, light_forecast, proof, allowance):
    from . import local_refine_native as n
    from .local_refine_center_nose_balance import solve, verify_candidate

    retired = scope.get("retired_center_draft")
    n.require(spec.get("center_nose_balance") is True and spec["strength"] == "light"
              and scope.get("strength") == "subtle" and retired is not None
              and retired["preview_ref"] == spec["center_preview_ref"]
              and retired["basis"] == scope["active"] == spec["nose_preview_ref"],
              "local_refine_center_nose_balance_requires_restored_subtle_and_retired_light")
    n.require(same_points(retired["native"].points, light_forecast)
              and retired["fixed_vertices"] == proof["fixed_vertices"],
              "local_refine_center_nose_balance_light_support_changed")
    reference = spec["opposite_eye"]
    validate_live_scope(reference, spec, bpy.context.scene, obj, scope)
    material = material_receipt(obj, live)
    before = native_endpoint(scope["before_contact"], obj, scope["original"], material)
    snapshot = n.capture_contact()
    subtle = native_endpoint(snapshot, obj, live, material)
    light = native_endpoint(retired["snapshot"], obj, retired["native"], material)
    n.require(_same_context(before, subtle) and _same_context(before, light),
              "local_refine_center_nose_balance_scene_or_layer_changed")

    movable = np.any(light_forecast != root, axis=1)
    allowed = scope["eligible"]
    hard = np.logical_or.reduce(list(scope["hard"].values()))
    fixed = np.asarray(proof["fixed_vertices"], dtype=np.intp)
    n.require(not (movable & (~allowed | hard)).any() and not movable[fixed].any()
              and same_points(live.points[~movable], root[~movable]),
              "local_refine_center_nose_balance_support_not_verified")
    original = scope["original"]
    light_delta = np.where(movable[:, None], light_delta, 0.)
    n.require(same_points(n.shape_key_write_coordinates(root, light_delta, original.matrix), light_forecast),
              "local_refine_center_nose_balance_rounded_light_support_changed")
    scaled, diagnostics = solve(
        before, subtle, light, spec["registration"], reference, light_delta=light_delta,
        allowed_vertices=allowed, protected_vertices=hard, edges=scope["edges"],
        lengths=scope["lengths"], max_slope=n.MAX_SLOPE, deadline_ns=spec["deadline_ns"])
    n.require(scaled.shape == light_delta.shape and np.isfinite(scaled).all() and not np.any(scaled[~movable]),
              "local_refine_center_nose_balance_solver_outside_support")
    old = light_delta[movable]
    old_square = np.einsum("ij,ij->i", old, old)
    fractions = np.einsum("ij,ij->i", scaled[movable], old) / old_square
    n.require(np.all(fractions >= -1e-12) and np.all(fractions <= 1 + 1e-12)
              and np.allclose(scaled[movable], old * fractions[:, None], rtol=0, atol=1e-12),
              "local_refine_center_nose_balance_solver_exceeds_light_displacement")
    forecast = n.shape_key_write_coordinates(root, scaled, original.matrix)
    changed = np.any(forecast != root, axis=1) | np.any(forecast != live.points, axis=1)
    n.require(np.any(changed) and not (changed & ~movable).any(),
              "local_refine_center_nose_balance_forecast_support_changed")
    world = forecast @ original.matrix[:3, :3].T + original.matrix[:3, 3]
    prospective = {**subtle, "subject": {**subtle["subject"], "world": world}}
    checks = verify_candidate(
        before, subtle, light, prospective, spec["registration"], reference,
        allowed_vertices=allowed, protected_vertices=hard, deadline_ns=spec["deadline_ns"])
    n.require(checks["status"] == "pass", "local_refine_center_nose_balance_rounded_forecast_outside_targets")
    identity = ("object", obj.name_full)
    ray, metres = spec["registration"]["visibility_ray"], scope["metres"]
    predicted = occlusion._forecast_snapshot(snapshot, identity, forecast)
    after = occlusion.check(
        predicted, identity, changed, origin=ray["origin_world"], direction=n.unit(ray["direction_world"]),
        reach=ray["max_distance_world"], tolerance=n.POSITION_TOLERANCE_M / metres, metres=metres,
        guard=lambda: n.guard_deadline(spec), allowance=allowance)
    n.require(after["status"] == "clear", "local_refine_center_nose_balance_forecast_visibility_" + after["status"])
    proof.update(forecast=after, center_nose_balance={
        "center_preview_ref": retired["preview_ref"], "nose_preview_ref": scope["active"],
        "center_geometry_sha256": retired["native"].geometry(), "nose_geometry_sha256": live.geometry(),
        **diagnostics, "rounded_forecast": checks})
    return scaled, forecast
