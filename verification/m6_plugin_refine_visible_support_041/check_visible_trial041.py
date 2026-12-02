"""Injected endpoint proofs exercise actual native one-shot authorization and rollback."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_occluded_face_040"))
from check_transaction040 import capture, coordinates_identity, mesh, native, state


def must_fail(call, reason):
    try:
        call()
    except ValueError as exc:
        assert reason in str(exc), str(exc)
        return str(exc)
    raise AssertionError("Expected safe refusal")


def exercises():
    obj, scope, spec = state()
    scope["weights"] = np.array([1., .7, 0.])
    scope["eligible"] = np.array([True, True, False])
    scope["hard"] = {"guard": np.array([False, False, True])}
    spec["registration"]["barycentric"] = [1., 0., 0.]
    plan_args = {**spec,"op":"plan_visible_lift"}
    vis = native.visible_trial
    target = ["clear"]
    call_counts = {"planners":0,"after_proofs":0,"actual_captures":0}

    def pretend_plan(snapshot, subject, forecast_points, **kw):
        call_counts["planners"] += 1
        orig = snapshot["meshes"][subject]["points"]
        assert forecast_points[1,2] > orig[1,2]
        reduced = forecast_points.copy()
        reduced[1] = orig[1]
        certainty = {"status":"clear","coverage":{"changed_faces":1}}
        return ({"status":"qualified","reason":None,"frozen_pairs":[{"target_row":9,"blocker_row":10}],
                 "fixed_vertices":[1],"suppressed_vertices":[1],"before":certainty,"forecast":certainty},
                reduced, object())

    def context(saved_scope, target_obj, stage, **kv):
        live = mesh(target_obj)
        assert live.geometry() == (saved_scope["original"].geometry()
                                  if saved_scope["active"] is None else saved_scope["evaluated"])
        if kv.get("check_deadline", True):
            native.guard_deadline(stage)
        return live

    def setter(saved_scope, target_obj, action):
        target_obj.writes += 1
        action()

    def capture_current():
        call_counts["actual_captures"] += 1
        return capture(obj)

    def after_proof(spec, scope, obj, live, snapshot, opening, **work):
        assert "allowance" in work
        call_counts["after_proofs"] += 1
        return {"status":target[0],"reason":"injected_only"}

    with ExitStack() as stack:
        for hook in (
            patch.object(native.occlusion, "visible_plan", pretend_plan),
            patch.object(native, "deformation_endpoint", after_proof),
            patch.object(native, "verify_unchanged_context", context),
            patch.object(native, "mutation_update", setter),
            patch.object(native, "owned_key_live", lambda scope,obj:scope["key"]),
            patch.object(native, "mesh_read", mesh),
            patch.object(native, "capture_contact", capture_current)):
            stack.enter_context(hook)
        first = vis.plan(plan_args,scope,obj)
        second = vis.plan(plan_args,scope,obj)
        assert first["plan_ref"] != second["plan_ref"]
        assert obj.writes == call_counts["actual_captures"] == scope.get("bounded_trial_attempts",0) == 0
        assert not coordinates_identity(obj)

        def preview(token, strength="subtle"):
            return native.preview({**spec,"strength":strength,"visible_lift_plan_ref":token},scope,obj)

        stale = must_fail(lambda:preview(first["plan_ref"]), "plan_expired")
        wrong_strength = must_fail(lambda:preview(second["plan_ref"],"light"), "plan_expired")
        assert obj.writes == scope.get("bounded_trial_attempts",0) == 0
        accepted = preview(second["plan_ref"])
        assert accepted["status"] == "previewed" and accepted["visible_support"]["suppressed_vertices"]==[1]
        assert np.array_equal(mesh(obj).points[1:],scope["original"].points[1:])
        assert scope["bounded_trial_attempts"]==1
        original_records = coordinates_identity(obj), scope["active"], scope["deformation_visibility"]
        duplicate = must_fail(lambda:preview(second["plan_ref"]), "plan_expired")
        assert obj.writes==1 and scope["bounded_trial_attempts"]==1
        old_key = scope["key"]
        next_plan = vis.plan({**plan_args,"strength":"light"},scope,obj)
        target[0]="unknown"
        denied = preview(next_plan["plan_ref"],"light")
        assert denied["status"]=="no_repair" and denied["transiently_written"]
        assert denied["existing_preview_ref"] == original_records[1] and scope["key"] is old_key
        assert original_records == (coordinates_identity(obj),scope["active"],scope["deformation_visibility"])
        assert scope["bounded_trial_attempts"]==2
        rejected_retry = must_fail(lambda:preview(next_plan["plan_ref"],"light"), "plan_expired")
        light_plan = vis.plan({**plan_args,"strength":"light"},scope,obj)
        target[0]="clear"
        light = preview(light_plan["plan_ref"],"light")
        assert light["status"]=="previewed" and scope["key"] is old_key and scope["bounded_trial_attempts"]==3
        reverted = native.revert({**spec,"preview_ref":light["preview_ref"]},scope,obj)
        assert reverted["restored_selected_preview_ref"]==accepted["preview_ref"]
        assert original_records == (coordinates_identity(obj),scope["active"],scope["deformation_visibility"])
        assert scope["bounded_trial_attempts"]==3
        assert call_counts=={"planners":4,"after_proofs":3,"actual_captures":3}
    return {"status":"pass","scope":"simulated Blender key storage with injected geometry outcomes",
            "pure_calls":call_counts,"no_write_no_attempt_for_plan":True,"subtle_preview":accepted["preview_ref"],
            "safety_refusals":[stale,wrong_strength,duplicate,rejected_retry],
            "write_then_rollback_restored_exact_prior":denied["selected_draft_restored_exactly"],
            "actual_old_preview_ref_restored":reverted["restored_selected_preview_ref"],
            "final_trial_attempts":scope["bounded_trial_attempts"],"native_writes_including_rollback":obj.writes}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    out = p.parse_args().output
    with out.open("x",encoding="utf8") as f:
        json.dump(exercises(),f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")
