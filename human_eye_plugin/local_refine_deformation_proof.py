"""Bind the finite visibility check to the actual draft and its source."""

import numpy as np

from . import local_refine_occlusion as occlusion


def deformation_endpoint(spec, scope, obj, live, snapshot, moving, **work):
    from .local_refine_native import guard_deadline, unit, POSITION_TOLERANCE_M

    if snapshot is None:
        return {"status": "unknown", "reason": "current_deformation_scene_snapshot_unavailable"}
    identity = ("object", obj.name_full)
    subject = snapshot.get("meshes", {}).get(identity)
    if subject is None or not all(np.array_equal(subject[key], values) for key, values in (
            ("points", live.points), ("matrix", live.matrix), ("triangles", live.faces),
            ("loops", live.loops), ("polygons", live.polygons))):
        return {"status": "unknown", "reason": "deformation_scene_source_identity_unproven"}
    ray = spec["registration"]["visibility_ray"]
    return occlusion.check(snapshot, identity, moving, origin=ray["origin_world"],
                           direction=unit(ray["direction_world"]), reach=ray["max_distance_world"],
                           tolerance=POSITION_TOLERANCE_M / scope["metres"],
                           metres=scope["metres"], guard=lambda: guard_deadline(spec), **work)


def deformation_receipt(spec, scope, phase, count, before, after=None):
    from .local_refine_native import fingerprint

    proof = spec["registration"]
    status = before["status"] if before["status"] != "clear" or after is None else after["status"]
    return {"status": status, "phase": phase, "scope_ref": scope["ref"],
            "basis_preview_ref": scope["active"], "moved_vertex_count": int(count),
            "registered_source": {"object": scope["obj_name"], "triangle": proof["source_triangle"],
                                  "frame": proof["frame"], "visibility_ray": proof["visibility_ray"]},
            "registration_sha256": fingerprint(proof),
            "before": before, **({"after": after} if after is not None else {})}


def deformation_refusal(scope, receipt, *, rolled_back=False):
    return {"status": "no_repair", "reason": "local_refine_deformation_visibility_" + receipt["status"],
            "scope_ref": scope["ref"], "existing_preview_ref": scope["active"],
            "base_geometry_sha256": scope["original"].geometry(), "wrote_shape_key": False,
            "selected_draft_restored_exactly": True, "transiently_written": rolled_back,
            "deformation_visibility": receipt}


def current_deformation_proof(spec, scope, live):
    from .local_refine_native import fingerprint

    proof = scope.get("deformation_visibility", {})
    if (proof.get("status") == "clear" and proof["scope_ref"] == scope["ref"]
            and proof["preview_ref"] == scope["active"] and proof["evaluated_geometry_sha256"] == live.geometry()
            and proof["registration_sha256"] == fingerprint(spec["registration"])):
        return proof
    return {"status": "unknown", "reason": "current_preview_has_no_bound_deformation_visibility_proof"}


def needs_deformation_proof(spec, scope):
    return scope["goal"] in {"lift_dent", "reconstruct_eye"} or "transition_guide" in spec
