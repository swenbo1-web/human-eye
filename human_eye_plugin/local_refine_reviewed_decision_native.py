"""Execute a reviewed draft decision inside the existing private Blender transaction."""
from time import perf_counter_ns

import bpy
import numpy as np

from . import local_refine_native as native
from . import local_refine_visual as visual


def dispatch(spec, host=None):
    """Apply one explicit decision using the existing native review/save or revert."""
    started = perf_counter_ns()
    native.guard_deadline(spec)
    original, root = native.isolated_file(spec)
    state = native.state_for()
    native.require(spec.get("guided_reference", {}).get("reviewed_draft_decision") is True,
            "local_refine_reviewed_decision_not_configured")
    scope, obj = native.bound_scope(state, spec)
    native.require(spec["preview_ref"] == scope["active"], "local_refine_preview_reference_expired")
    live = native.verify_unchanged_context(scope, obj, spec)
    _, _, signal = visual.context(bpy.context.scene, obj, live.geometry())
    native.require(spec["decision_visual"] == [live.geometry(), signal],
            "local_refine_reviewed_decision_visual_state_changed")
    if spec["op"] == "check_reviewed_draft":
        native.require(native.file_hash(original) == spec["expected_input_sha256"], "local_refine_input_file_changed")
        native.guard_deadline(spec)
        return {"status": "current_reviewed_draft", "preview_ref": spec["preview_ref"],
                "evaluated_geometry_sha256": live.geometry(), "preview_render_state_sha256": signal,
                "writes": 0, "native_wall_ns": perf_counter_ns() - started}
    stages = {"revalidate": {"wall_ns": perf_counter_ns() - started}}
    result = {"preview_ref": spec["preview_ref"], "operation_id": spec["operation_id"], "native_stages": stages}
    if spec["decision"] == "revert":
        began = perf_counter_ns()
        reverted = native.revert({**spec, "op": "revert"}, scope, obj)
        restored = native.verify_unchanged_context(scope, obj, spec, check_deadline=False)
        exact = (restored.geometry() == reverted["evaluated_geometry_sha256"] and
                 (reverted.get("base_evaluated_geometry_exact") or reverted.get("selected_draft_restored_exactly")))
        stages["revert_and_verify"] = {"wall_ns": perf_counter_ns() - began}
        return {**result, **reverted, "status": "reverted" if exact else "verification_failed",
                "current_state": {"preview_ref": scope["active"], "evaluated_geometry_sha256": restored.geometry(),
                                  "shape_keys_sha256": native.fingerprint(native.key_state(obj)), "exact": bool(exact),
                                  "trial_attempts_used": scope.get("bounded_trial_attempts", 0)}}
    native.require(spec["decision"] == "retain", "local_refine_reviewed_decision_invalid")
    began = perf_counter_ns()
    reviewed = native.review({**spec, "op": "review"}, scope, obj)
    stages["review"] = {"wall_ns": perf_counter_ns() - began}
    if reviewed["checks"]["status"] != "pass":
        return {**result, "status": "rejected", "saved": False, "review": reviewed,
                "reason": "local_refine_required_checks_" + reviewed["checks"]["status"]}
    save = {**spec, "op": "commit", "review_ref": reviewed["review_ref"], "delivery": "save_copy_and_reopen",
            "visible_lift_visual_confirmed": [scope["active"], live.geometry()]}
    began = perf_counter_ns()
    path, receipt, existing = native.prior_commit(state, save, root)
    saved = existing if existing is not None else native.commit(state, save, path, receipt, original)
    stages["save_copy"] = {"wall_ns": perf_counter_ns() - began, "reused": existing is not None}
    return {**result, "status": saved["status"], "review": reviewed, "save": saved}


def reviewed_center_gap(scope, live):
    evidence = scope.get("reviewed_history_center")
    if evidence is None:
        return {"status": "unknown", "reason": "verified_same_material_history_center_unavailable"}
    corners = live.faces[evidence["triangle"]]
    barycentric = np.asarray(evidence["barycentric"])
    current = barycentric @ live.world[corners]
    reference, outward = (np.asarray(evidence[key]) for key in ("reference_point", "axis_outward"))
    factor = scope["metres"] * 1000.
    return {"status": "measured", "native_triangle": evidence["triangle"],
            "historical_source_sha256": evidence["source_sha256"], "historical_image_ref": evidence["image_ref"],
            "before_mm": float((reference - evidence["original_point"]) @ outward * factor),
            "remaining_mm": float((reference - current) @ outward * factor),
            "definition": "historical minus this draft along the registered frontal axis at the same material point",
            "scope": "one material point; this does not establish a healthy target or whole-region completion"}
