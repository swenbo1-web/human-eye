"""Verify bounded prepare, recovery, and both selected trial endings through ordinary Blender."""
from pathlib import Path
from shutil import copyfile

import numpy as np

from check081 import ACTION, ensure, follow, host, invoke, pin, prior, put, read, selected
from check080 import boxes
from candidate079 import native_arrays
from candidate080 import selected_save
from score078 import draft_score


ARCHIVE_080 = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080")
ALTERNATE_078 = Path("D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078") / (
    "engineering/p05/candidate_artec/REBOUND_SCOPE_READY_FOR_ASSESSMENT.json")


def prepare_args(point):
    return {**point, "op": ACTION, "strength": "moderate"}


def fail(rpc, leaf, label, args, marker=None):
    value = invoke(rpc, leaf, label, args, expect_error=None)
    ensure(value.get("status") != "prepared" and "preview" not in value.get("next_actions", {}) and
           not value.get("host_mutation_started", False) and not value.get("writes", 0), value)
    if marker is not None:
        ensure(marker in str(value), value)
    return value


def prepare(rpc, leaf, label, args):
    value = invoke(rpc, leaf, label, args)
    receipt = read(leaf / (label + ".json"))
    ensure(value["status"] == "prepared" and receipt["image_count"] == 0 and value["writes"] == 0 and
           value["moved_vertex_count"] == 0 and value["trial_attempts_remaining"] == 1 and
           value["next_actions"]["preview"]["arguments"]["op"] == "preview", value)
    return value


def real_partial_failure(rpc, leaf, args, old_choice, solver, owner, subject, before):
    pick = old_choice["compare_these_points_if_selected"]
    old = follow(rpc, leaf, "PRE_FAILURE_LEGAL_POINT", pick)
    ensure(old["transfer"] == "supported" and old["selection_context"]["bound_scope_ref"] is None, old)
    locate = old["next_actions"]["locate"]
    located = follow(rpc, leaf, "PRE_FAILURE_LEGAL_LOCATION", locate)
    ensure(located["source_triangle"] == old["target"]["triangle"], located)
    private, frozen = solver
    pin_before = pin(private)
    with private.open("r+b") as stream:
        stream.truncate(pin_before["bytes"] - 4096)
    put(leaf / "ACTUAL_SOLVER_INPUT_DAMAGE.json", {"valid": pin_before, "damaged": pin(private), "unchanged_source": pin(frozen)})
    try:
        failed = fail(rpc, leaf, "PARTIAL_PREPARATION_REAL_SOLVER_FAILURE", args,
                      "local_refine_expression_donor_bytes_changed")
        ensure(failed["failed_stage"] == "assess", failed)
        ensure(host.base.probe(owner, leaf, "SOURCE_AFTER_PARTIAL_FAILURE", subject) == before,
               "Real partial failure touched geometry or keys")
    finally:
        copyfile(frozen, private)
        ensure(pin(private) == pin_before, "Private solver bytes did not restore exactly")
    still = follow(rpc, leaf, "OLD_LEGAL_CREDENTIAL_WORKS_AFTER_FAILURE", locate)
    ensure(still["source_triangle"] == located["source_triangle"] and still["next_read"] == located["next_read"], still)
    state = follow(rpc, leaf, "NO_EXTRA_SCOPE_AFTER_FAILED_PREPARATION", pick)
    ensure(state["selection_context"]["bound_scope_ref"] is None and
           state["relation_phase"] == "locate_only", state)
    return {"native_failure": failed, "existing_location_credential_reusable": True, "original_bound_scope": None,
            "rollback_without_native_geometry_change": True}


def narrow_foreground(rpc, leaf, args, old_choice, owner, sources):
    picked = follow(rpc, leaf, "MEASURE_ACTUAL_POINT_FOR_FOREGROUND_CONTROL",
                    old_choice["compare_these_points_if_selected"])
    target = picked["target"]
    direction = np.array(sources["current"]["views"][target["view_role"]]["world_camera"], dtype=float)[:3, 2]
    origin = (np.array(target["world"]) + .005 * direction).tolist()
    host.base.gui_qa(owner, "REAL_NARROW_FOREGROUND_PLACEMENT", f"""import bpy
bpy.ops.mesh.primitive_cube_add(size=0.0003,location={origin!r})
bpy.context.object.name='M6 081 Private Foreground'
print(bpy.context.object.name)
""", leaf)
    try:
        return fail(rpc, leaf, "PREPARATION_ACTUAL_OCCLUDED_POINT", args, "other_object_is_first_in_view")
    finally:
        host.base.gui_qa(owner, "REMOVE_OWNED_FOREGROUND", """import bpy
bpy.data.objects.remove(bpy.data.objects['M6 081 Private Foreground'],do_unlink=True)
print('removed')
""", leaf)


def controls(rpc, leaf, args, choice, owner, subject, before, sources, solver):
    for field in ("strength", "preserve"):
        fail(rpc, leaf, "MISSING_" + field.upper(), {k: v for k, v in args.items() if k != field})
    fail(rpc, leaf, "CLIENT_WRONG_SESSION", {**args, "session_id": "m6-081-other-session"}, "session")
    fail(rpc, leaf, "UNISSUED_ORIGINAL", {**args, "target": {**args["target"],
         "image_ref": "reference-image:" + "0" * 64}})
    fail(rpc, leaf, "PROTECTED_SOURCE_POINT", {**args, "target": {**args["target"], "pixel": [420, 470]}})
    self_point = {**choice["compare_these_points_if_selected"]["arguments"], "reference": args["target"]}
    observed = invoke(rpc, leaf, "READ_CURRENT_ITSELF_WITH_NO_MOVEMENT", self_point)
    ensure(observed["transfer"] == "unchanged" and
           observed["reason"] == "same_current_material_point_no_resolvable_difference", observed)
    own = fail(rpc, leaf, "CURRENT_ITSELF_WITH_NO_MOVEMENT", {**args, "reference": args["target"]},
               "guided_reference_prepare_requires_current_and_selected_historical_originals")
    frame, subframe = sources["current"]["frame"]
    host.base.gui_qa(owner, "CHANGE_ACTUAL_FRAME", f"import bpy; bpy.context.scene.frame_set({frame+1}); print(bpy.context.scene.frame_current)", leaf)
    try:
        fail(rpc, leaf, "POINT_PREPARATION_AFTER_REAL_FRAME_CHANGE", args, "guided_reference_current_source_changed")
    finally:
        host.base.gui_qa(owner, "RESTORE_ACTUAL_FRAME", f"import bpy; bpy.context.scene.frame_set({frame},subframe={subframe}); print(bpy.context.scene.frame_current)", leaf)
    occluded = narrow_foreground(rpc, leaf, args, choice, owner, sources)
    partial = real_partial_failure(rpc, leaf, args, choice, solver, owner, subject, before)
    ensure(host.base.probe(owner, leaf, "NATIVE_AFTER_ALL_NEGATIVE_CONTROLS", subject) == before,
           "Negative controls touched live geometry or keys")
    return {"same_point_no_change": own, "real_foreground": occluded, "partial_failure": partial}


def held_wind(rpc, leaf, session, sources):
    cold = invoke(rpc, leaf, "WIND_REGIONAL_ORIGINALS", boxes(session, "wind"))
    ensure(cold["repair_direction"]["status"] == "unknown" and all(
           cold[role]["coverage"]["paired_same_material_location"] == 0 for role in ("target", "reference")), cold)
    point = {"op": "compare_reference", "session_id": session, "feature": "cheekward_slope", "preserve": prior.PRESERVE,
             "target": {"image_ref": sources["current"]["views"]["oblique"]["image_ref"], "pixel": [800, 825]},
             "reference": {"image_ref": sources["historical"]["views"]["oblique"]["image_ref"], "pixel": [770, 805]}}
    answer = invoke(rpc, leaf, "WIND_MATCH_NOT_ESTABLISHED", point)
    ensure(answer["transfer"] == "unknown" and answer["geometry_edit_authorized"] is False, answer)
    no = fail(rpc, leaf, "WIND_READONLY_REFUSES_PREPARATION", prepare_args(point))
    return {"two_regions": cold, "point_review": answer, "read_only_refusal": no}


def score_trial(leaf, owner, subject):
    actual = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_PREVIEW")
    zero = leaf / "ACTUAL_NATIVE_BEFORE.npz"
    combined = leaf / "ACTUAL_NATIVE_PAIR.npz"
    with np.load(zero, allow_pickle=False) as initial, np.load(actual, allow_pickle=False) as active:
        ensure(np.array_equal(initial["faces"], active["faces"]), "Preview changed real topology")
        np.savez_compressed(combined, faces=initial["faces"], zero_mm=initial["world_mm"], world_mm=active["world_mm"])
    score = draft_score(combined)
    put(leaf / "UNALTERED_524_FACES_SCORE.json", score)
    return score


def preview_finish(rpc, leaf, session, owner, subject, before, args, prepared, save):
    initial = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_BEFORE")
    action = prepared["next_actions"]["preview"]
    ensure(before == host.base.probe(owner, leaf, "PREPARATION_HAS_ZERO_NATIVE_MOVEMENT", subject) and
           not list((leaf / "delivery").iterdir()), "Preparation created a draft, photo or delivery")
    preview = follow(rpc, leaf, "TRIAL_VIA_EXACT_RETURNED_ACTION", action)
    ensure(preview["status"] == "previewed" and preview["surface_estimate"]["same_side_history"]
           ["guided_reference_relation_ref"] == action["arguments"]["relation_ref"], preview)
    ref = preview["preview_ref"]
    saved = False
    result = {"preparation": prepared, "preview_ref": ref}
    try:
        score = score_trial(leaf, owner, subject)
        active = host.base.probe(owner, leaf, "ACTUAL_ACTIVE_DRAFT", subject)
        ensure(active["evaluated"] != before["evaluated"] and active["keys"] != before["keys"], active)
        if not save:
            fail(rpc, leaf, "PREPARE_WITH_EXISTING_UNREVIEWED_DRAFT", args)
            ensure(host.base.probe(owner, leaf, "UNREVIEWED_DRAFT_UNCHANGED", subject) == active,
                   "Conflicting preparation changed the existing draft")
        png = invoke(rpc, leaf, "SAME_DRAFT_NEUTRAL_ORIGINALS", {"op": "view_preview", "session_id": session,
                     "preview_ref": ref, "view_set": "decision"})
        ensure(png["status"] == "preview_view" and png["preview_ref"] == ref and len(png["images"]) == 8, png)
        review = invoke(rpc, leaf, "ACTUAL_PROTECTION_AND_REVIEW", {"op": "review", "session_id": session,
                        "preview_ref": ref})
        ensure(review["preview_ref"] == ref and review["checks"]["status"] == "pass" and
               review["checks"]["contact_and_face_orientation"]["status"] == "pass", review)
        if not save:
            fail(rpc, leaf, "PREPARE_WITH_REVIEWED_DRAFT_AWAITING_SELECTION", args)
            ensure(host.base.probe(owner, leaf, "REVIEWED_DRAFT_UNCHANGED", subject) == active,
                   "Conflicting preparation changed a reviewed draft")
        result.update(score=score, review=review, originals_delivery=png["originals_delivery"])
        if save:
            exact_save = {**review, "next_actions": {"save_if_selected": {"tool": "human_eye_local_refine",
                "arguments": {"op": "commit", "session_id": session,
                              **host.base.commit_request(preview, review, "prepared-selection-081")}}}}
            result.update(selected_save(rpc, leaf, session, owner, subject, before, active, preview, exact_save))
            saved = True
    finally:
        if not saved and not list((leaf / "delivery").glob("*.blend")):
            rollback = invoke(rpc, leaf, "ACTUAL_ROLLBACK", {"op": "revert", "session_id": session, "preview_ref": ref})
            ensure(rollback["base_evaluated_geometry_exact"], rollback)
            restored = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_RESTORED")
            with np.load(initial, allow_pickle=False) as orig, np.load(restored, allow_pickle=False) as now:
                ensure(all(np.array_equal(orig[key], now[key]) for key in ("world_mm", "faces")), rollback)
            result["exact_rollback"] = True
    if not save:
        exhausted = fail(rpc, leaf, "PREPARATION_REFUSED_AFTER_ATTEMPT_SPENT", args, "trial_attempt_limit_reached")
        result["used_trial_preserved"] = exhausted
    return result


def exercise(rpc, leaf, session, case, sources, owner, subject, before, solver, *, save, reuse_controls):
    if case == "wind":
        return held_wind(rpc, leaf, session, sources)
    previous_receipt = ARCHIVE_080 / "engineering/b02/B_artec/EXPLICIT_POINT_SELECTION.json"
    previous = read(previous_receipt)["request"]
    if not save and reuse_controls is None:
        fail(rpc, leaf, "NO_ORIGINALS_PREPARATION_BLOCKED", prepare_args(previous),
             "guided_reference_read_exact_original_images_first")
    choice = selected(leaf, rpc, session)
    pick = choice["compare_these_points_if_selected"]["arguments"]
    ensure(pick == previous, "Round 080's actual public material pair has changed")
    put(leaf / "POINT_PAIR_PROVENANCE.json", {"current_reply": pin(leaf / "TWO_BOX_ORIGINALS.json"),
          "previous_engineering_chosen_reply": pin(previous_receipt), "exact_selected_pair": pick,
          "strength_explicitly_chosen_by_operator_this_round": "moderate"})
    args = prepare_args(pick)
    earlier = None
    if reuse_controls is not None:
        prior_run = read(reuse_controls)
        ensure(prior_run["status"] == "passed" and prior_run["source_unchanged"], prior_run)
        blocked = prior_run["engineering"]["controls"]
        ensure(blocked["partial_failure"]["existing_location_credential_reusable"], blocked)
        earlier = pin(reuse_controls)
    else:
        blocked = controls(rpc, leaf, args, choice, owner, subject, before, sources, solver) if not save else None
    ready = prepare(rpc, leaf, "ONE_REAL_PREPARATION", args)
    additional = {}
    if not save:
        # The actual first service reply remains in the witness wire. Treat its
        # payload as lost to the exercise's client, which must act only on retry.
        first_delivery = pin(leaf / "ONE_REAL_PREPARATION.json")
        del ready
        ensure(host.base.probe(owner, leaf, "NATIVE_WHILE_FIRST_REPLY_SIMULATED_LOST", subject) == before,
               "A reply that the client has not acted on changed native geometry")
        ready = prepare(rpc, leaf, "RETRY_SAME_APPROVED_PREPARATION", args)
        saved_first = read(first_delivery["path"])["value"]
        ensure(ready["preparation_reused"] and ready["scope_ref"] == saved_first["scope_ref"] and
               ready["next_actions"]["preview"] == saved_first["next_actions"]["preview"], ready)
        put(leaf / "APPLICATION_REPLY_LOSS_SIMULATION.json", {"kind": "client deliberately ignored valid first payload",
              "first_actual_wire_reply": first_delivery, "second_actual_wire_reply": pin(leaf / "RETRY_SAME_APPROVED_PREPARATION.json"),
              "no_transport_connection_drop": True, "preview_used_only_retrieved_credential": True,
              "native_state_unchanged_before_client_retry": True})
        alternate = read(ALTERNATE_078)
        ensure(alternate["value"]["transfer"] == "supported" and alternate["request"]["target"] != pick["target"], alternate)
        additional["different_scope_rejected"] = fail(rpc, leaf, "PRESERVE_ORIGINAL_SCOPE_ON_DIFFERENT_PICK",
                                                     prepare_args(alternate["request"]))
        additional["original_legal_alternate_evidence"] = pin(ALTERNATE_078)
        additional["retry_same_prepared_credential"] = True
    result = preview_finish(rpc, leaf, session, owner, subject, before, args, ready, save)
    return {**result, **additional, "controls": blocked, "earlier_control_receipt": earlier}
