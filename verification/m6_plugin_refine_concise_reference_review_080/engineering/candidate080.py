"""Qualify concise original delivery and actual local-refine changes in public workflows."""
from pathlib import Path
from shutil import copyfile
import sys

import numpy as np

from check080 import (ROOT, VERIFY, boxes, denied, ensure, follow, host, invoke, pin, prior, put, read,
                      selection)
from candidate079 import native_arrays, with_foreground
from score078 import draft_score


sys.path.insert(0, str(VERIFY / "m6_plugin_eye_surface_reconstruction_066"))
from fixture066 import worker


def original_certificate(leaf, label, value, sources, expected):
    receipt = read(leaf / (label + ".json"))
    images = {row["content_index"]: row for row in receipt["images"]}
    order = [(row["source"], row["role"]) for row in value["originals"]]
    ensure(len(order) == len(set(order)) and set(order) == set(expected), value["originals"])
    checked = []
    for row in value["originals"]:
        source = sources[row["source"]]["views"][row["role"]]
        real = pin(Path(row["original_link"]))
        ensure(real == source["file"] and row["sha256"] == real["sha256"] and row["size"] == [1440, 1440]
               and row["image_ref"] == source["image_ref"], row)
        index = row["content_index"]
        if index is not None:
            wire = images.pop(index)
            ensure(wire["sha256"] == real["sha256"] and wire["bytes"] == real["bytes"] and
                   wire["mime_type"] == "image/png", wire)
        checked.append({"source": row["source"], "role": row["role"], "image": real, "content_index": index})
    ensure(not images and value["image_bytes"] == sum(row["image"]["bytes"] for row in checked
                                                     if row["content_index"] is not None), receipt)
    return checked


def summary(rpc, leaf, label, args):
    value = invoke(rpc, leaf, label, args)
    ensure(value["status"] == "regional_reference_compared" and value["writes"] == 0 and
           value["geometry_edit_authorized"] is False and "relation_ref" not in value, value)
    ensure("preview" not in value.get("next_actions", {}) and "assess" not in value.get("next_actions", {}), value)
    return value


def cold(rpc, leaf, session, case, sources, *, exact_ids=False):
    tag = "COLD_REF_IDS" if exact_ids else "COLD_REF_ALIASES"
    args = boxes(session, case, sources if exact_ids else None)
    raw = summary(rpc, leaf, tag, args)
    angle = "front" if case == "artec" else "oblique"
    evidence = original_certificate(leaf, tag, raw, sources,
                                    [("current", angle), ("historical", angle)])
    ensure(all(row["content_index"] is not None for row in evidence), evidence)
    actual = read(leaf / (tag + ".json"))["text_utf8_bytes"]
    if case == "artec":
        target, reference = raw["target"], raw["reference"]
        ensure(target["coverage"]["paired_same_material_location"] == 56 and
               target["same_location_history"]["within_repeatability"] == 56 and
               reference["coverage"]["paired_same_material_location"] == 81 and
               reference["same_location_history"]["inward"] == 3, raw)
    else:
        ensure(all(raw[side]["coverage"]["paired_same_material_location"] == 0 and
                   raw[side]["same_location_history"]["status"] == "unknown"
                   for side in ("target", "reference")), raw)
        ensure(raw["target"]["section"]["covered"] == 4 and raw["reference"]["section"]["covered"] == 8, raw)
        ensure(raw["repair_direction"]["status"] == "unknown", raw["repair_direction"])
    prior_bytes = read(ROOT / "engineering/a01" / ("A_" + case) / "EXPLICIT_POINTS.json")["text_utf8_bytes"]
    put(leaf / "COLD_SHORT_BUDGET_AND_ORIGINALS.json", {"max_budget_bytes": prior_bytes // 2, "actual_utf8": actual,
          "under_ceiling": actual <= prior_bytes // 2, "cold_receipt": pin(leaf / (tag + ".json")),
          "verified_originals": evidence})
    return args, raw


def measured_detail(rpc, leaf, session, case, sources, args, raw):
    by_id = boxes(session, case, sources)
    explicit = summary(rpc, leaf, "WARM_REF_IDS", by_id)
    labels = [(row["source"], row["role"]) for row in raw["originals"]]
    warm = original_certificate(leaf, "WARM_REF_IDS", explicit, sources, labels)
    ensure(all(row["content_index"] is None for row in warm), warm)
    resent = summary(rpc, leaf, "SAME_SOURCE_EXPLICIT_ORIGINALS", {**args, "include_originals": True})
    resend = original_certificate(leaf, "SAME_SOURCE_EXPLICIT_ORIGINALS", resent, sources, labels)
    ensure(all(row["content_index"] is not None for row in resend), resend)
    detailed = summary(rpc, leaf, "EXPLICIT_POINTS", {**by_id, "measurement_detail": "points"})
    a = read(ROOT / "engineering/a01" / ("A_" + case) / "EXPLICIT_POINTS.json")["value"]
    for side in ("target", "reference"):
        for name in ("sample_grid", "witnesses", "paired_points_columns", "paired_points"):
            if name in a[side]:
                ensure(detailed[side][name] == a[side][name], {"role": side, "field": name})
        ensure(raw[side]["coverage"] == explicit[side]["coverage"] == a[side]["coverage"], {"role": side})


def read_controls(rpc, leaf, session, case, sources, owner, args, raw):
    measured_detail(rpc, leaf, session, case, sources, args, raw)
    denied(rpc, leaf, "WRONG_SESSION", {**args, "session_id": "m6-080-unregistered-session"}, "session")
    invalid = {**args, "target": {**args["target"], "view": "not-a-view"}}
    denied(rpc, leaf, "BAD_VIEW", invalid, "guided_reference")
    unsure = {**args, "target": {key: value for key, value in args["target"].items() if key != "view"}}
    ambiguous = invoke(rpc, leaf, "AMBIGUOUS_CURRENT_VIEW", unsure, expect_error=None)
    ensure(ambiguous["reason"] == "choose_registered_source_view" and ambiguous["writes"] == 0 and
           {row["role"] for row in ambiguous["image_choices"]} == set(sources["current"]["views"]), ambiguous)
    invalid = {**args, "target": {**args["target"], "box": {"x1": 1300, "y1": 320, "x2": 1200, "y2": 750}}}
    denied(rpc, leaf, "REVERSED_CORNERS", invalid, "guided_reference_box_corners_reversed")
    if case == "wind":
        value = invoke(rpc, leaf, "ACTUAL_WRONG_MATERIAL", {
            "op": "compare_reference", "session_id": session,
            "target": {"image_ref": sources["current"]["views"]["front"]["image_ref"], "pixel": [917, 818]},
            "reference": {"image_ref": sources["historical"]["views"]["front"]["image_ref"], "pixel": [917, 839]},
            "preserve": prior.PRESERVE, "feature": "horizontal_relief"}, expect_error=True)
        ensure("read_exact_original_images_first" in value["error"], value)
        front_ids = [sources[version]["views"]["front"]["image_ref"] for version in ("current", "historical")]
        invoke(rpc, leaf, "WIND_EXPLICIT_FRONT_ORIGINALS", {"op": "reference_gallery", "session_id": session,
                "image_refs": front_ids})
        req = read(leaf / "ACTUAL_WRONG_MATERIAL.json")["request"]
        wrong = invoke(rpc, leaf, "WIND_WRONG_LAYER_CONFIRMED", req)
        ensure(wrong["target"]["reason"] == "first_hit_not_registered_skin" and wrong["transfer"] == "unknown", wrong)
        denied(rpc, leaf, "WIND_WRITE_BOUNDARY", {"op": "preview", "session_id": session, "scope_ref": "invalid-wind",
               "edit": "reconstruct_eye", "strength": "moderate"}, "read_only")
        return
    reversed_roles = summary(rpc, leaf, "ARTEC_REVERSED", {**args, "target": args["reference"], "reference": args["target"]})
    for label, other in (("target", "reference"), ("reference", "target")):
        ensure(raw[label]["same_location_history"] == reversed_roles[other]["same_location_history"], reversed_roles)
    offset = selection("current", "front", (402, 331, 640, 745))
    summary(rpc, leaf, "ARTEC_SHIFTED_BOX", {**args, "target": offset})
    history = selection("historical", "front", (825, 370, 1180, 680))
    archive = summary(rpc, leaf, "ARTEC_EXPLICIT_OLD_DONOR", {**args, "reference": history})
    ensure(archive["reference"]["source"] == "historical", archive["reference"])
    frame, subframe = sources["current"]["frame"]
    host.base.gui_qa(owner, "CHANGE_ACTUAL_FRAME", f"import bpy; bpy.context.scene.frame_set({frame+1}); print(bpy.context.scene.frame_current)", leaf)
    try:
        denied(rpc, leaf, "COLD_REQUEST_AFTER_FRAME_CHANGED", args, "guided_reference_current_source_changed")
    finally:
        host.base.gui_qa(owner, "RESTORE_ACTUAL_FRAME", f"import bpy; bpy.context.scene.frame_set({frame}, subframe={subframe}); print(bpy.context.scene.frame_current)", leaf)


def stage_trial(rpc, leaf, session, owner, subject, before, action):
    first = follow(rpc, leaf, "EXPLICIT_POINT_SELECTION", action)
    ensure(first["transfer"] == "supported" and first["writes"] == 0, first)
    located = follow(rpc, leaf, "LOCATE_SELECTED_CURRENT_MATERIAL", first["next_actions"]["locate"])
    region = follow(rpc, leaf, "ORDINARY_SOURCE_PERMISSION", located["next_read"])
    scope = follow(rpc, leaf, "BIND_SELECTED_CURRENT_SCOPE", region["next_actions"]["bind_reconstruct_eye"])
    ensure(scope["status"] == "bound" and located["source_triangle"] == first["target"]["triangle"], scope)
    assess_old = {"op": "assess_eye_damage", "session_id": session, "scope_ref": scope["scope_ref"],
                  "strength": "moderate", "relation_ref": first["relation_ref"]}
    denied(rpc, leaf, "PRE_BIND_POINT_CREDENTIAL_REFUSED", assess_old,
           "guided_reference_repeat_selected_point_comparison_after_binding")
    next_pick = scope["next_actions"]["recompare_selected_points"]
    ensure(next_pick["arguments"] == action["arguments"], next_pick)
    selected = follow(rpc, leaf, "RECOMPARE_AFTER_BIND_SAME_POINTS", next_pick)
    ensure(selected["relation_ref"] != first["relation_ref"], selected)
    estimate = follow(rpc, leaf, "ASSESS_SELECTED_REFERENCE_IN_CURRENT_SCOPE", selected["next_actions"]["assess"])
    readiness = estimate["trial_readiness"]
    ensure(estimate["writes"] == 0 and readiness["moved_vertex_count"] == 0 and
           readiness["trial_attempts_remaining"] == 1 and readiness["can_start_reversible_preview"], estimate)
    ensure(host.base.probe(owner, leaf, "AFTER_READS_BEFORE_PREVIEW", subject) == before, "Read changed native state")
    zero = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_BEFORE")
    preview = estimate["next_actions"]["preview"]
    ensure(preview["arguments"]["relation_ref"] == selected["relation_ref"], preview)
    result = follow(rpc, leaf, "TRIAL_VIA_EXACT_RETURNED_ACTION", preview)
    ensure(result["status"] == "previewed" and
           result["surface_estimate"]["same_side_history"]["guided_reference_relation_ref"] == selected["relation_ref"], result)
    return result, zero, {"prebind_relation": first["relation_ref"], "postbind_relation": selected["relation_ref"],
                          "scope_ref": scope["scope_ref"], "remaining_before_trial": readiness["trial_attempts_remaining"]}


def selected_save(rpc, leaf, session, owner, subject, before, active, preview, review):
    commit = review.get("next_actions", {}).get("save_if_selected")
    if commit is None:
        commit = {"tool": "human_eye_local_refine", "arguments": {"op": "commit", "session_id": session,
            **host.base.commit_request(preview, review, "concise-reference-artec-save-080")}}
    saved = follow(rpc, leaf, "ACTUAL_SELECT_AND_SAVE", commit)
    file = Path(saved["path"])
    ensure(saved["status"] == "saved" and file.parent == leaf / "delivery" and
           saved["saved_sha256"] == pin(file)["sha256"] and saved["preview_ref"] == preview["preview_ref"] and
           saved["evaluated_geometry_sha256"] == preview["evaluated_geometry_sha256"], saved)
    verified = invoke(rpc, leaf, "VERIFY_DELIVERY", {"op": "verify_delivery", "session_id": session,
                      "operation_id": saved["operation_id"]})
    ensure(verified["status"] == "verified" and verified["verified"] and not verified["save_reapplied"], verified)
    process, stamp = [verified["verification"][key] for key in ("process", "readback")]
    ensure(process["pid"] == stamp["pid"] != owner.pid and process["process_reaped"] and
           stamp["evaluated_geometry_sha256"] == preview["evaluated_geometry_sha256"] and
           stamp["base_geometry_sha256_from_zero_weight"] == preview["base_geometry_sha256"] and
           all(stamp["checks"].values()), verified)
    native, cold_process = worker(leaf / "native_evaluation", file, "capture", object_name=subject,
                                  editable_key=saved["layer"])
    ensure(native["pid"] not in (owner.pid, process["pid"]) and native["native_point_sha"] == active["evaluated"] and
           native["keys"]["disabled_native_sha"] == before["evaluated"] and native["keys"]["toggle_restored_exact"], native)
    return {"delivery": pin(file), "verify_delivery": verified, "independent_native": native,
            "independent_native_process": cold_process, "selected_live_state": active, "live_native": active}


def complete_trial(rpc, leaf, session, owner, subject, before, action, raw_args, save):
    preview, zero, result = stage_trial(rpc, leaf, session, owner, subject, before, action)
    ref = preview["preview_ref"]
    saved = False
    try:
        actual = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_PREVIEW")
        combined = leaf / "ACTUAL_NATIVE_PAIR.npz"
        with np.load(zero, allow_pickle=False) as initial, np.load(actual, allow_pickle=False) as active_rows:
            ensure(np.array_equal(initial["faces"], active_rows["faces"]), "Topology changed")
            np.savez_compressed(combined, faces=initial["faces"], zero_mm=initial["world_mm"], world_mm=active_rows["world_mm"])
        score = draft_score(combined, leaf / "BIND_SELECTED_CURRENT_SCOPE.json")
        put(leaf / "UNALTERED_524_FACES_SCORE.json", score)
        active = host.base.probe(owner, leaf, "ACTUAL_ACTIVE_DRAFT", subject)
        ensure(active["evaluated"] != before["evaluated"] and active["keys"] != before["keys"], active)
        denied(rpc, leaf, "ACTIVE_ORIGINALS_EXPIRED", raw_args, "guided_reference_original_image_expired_after_geometry_change")
        png = invoke(rpc, leaf, "SAME_DRAFT_NEUTRAL_ORIGINALS", {"op": "view_preview", "session_id": session,
                     "preview_ref": ref, "view_set": "decision"})
        ensure(png["status"] == "preview_view" and png["preview_ref"] == ref and len(png["images"]) == 8, png)
        review = invoke(rpc, leaf, "ACTUAL_PROTECTION_AND_REVIEW", {"op": "review", "session_id": session,
                        "preview_ref": ref})
        ensure(review["preview_ref"] == ref and review["checks"]["status"] == "pass" and
               review["checks"]["contact_and_face_orientation"]["status"] == "pass", review)
        ensure(active == host.base.probe(owner, leaf, "UNCHANGED_AFTER_REVIEW", subject), "Review changed native state")
        result.update(preview_ref=ref, score=score, originals_delivery=png["originals_delivery"], checks=review["checks"])
        if save:
            result.update(selected_save(rpc, leaf, session, owner, subject, before, active, preview, review))
            saved = True
    finally:
        if not saved and not list((leaf / "delivery").glob("*.blend")):
            rollback = invoke(rpc, leaf, "ACTUAL_ROLLBACK", {"op": "revert", "session_id": session, "preview_ref": ref})
            ensure(rollback["base_evaluated_geometry_exact"], rollback)
            restored = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_RESTORED")
            with np.load(zero, allow_pickle=False) as original, np.load(restored, allow_pickle=False) as final:
                ensure(all(np.array_equal(original[key], final[key]) for key in ("world_mm", "faces")), rollback)
            result["exact_rollback"] = True
    return result


def damaged_original(rpc, leaf, session, case, private, original):
    args = boxes(session, case)
    denied(rpc, leaf, "DAMAGED_REQUIRED_ORIGINAL_REFUSED", args, "guided_reference_source_changed")
    ensure(read(leaf / "DAMAGED_REQUIRED_ORIGINAL_REFUSED.json")["image_count"] == 0,
           "The failed original path issued partial images")
    copyfile(original, private)
    isolated = read(leaf / "PRIVATE_ORIGINAL_MANIFEST.json")["cases"][case]["sources"]
    _, value = cold(rpc, leaf, session, case, isolated, exact_ids=True)
    return {"recovery_originals": value["originals"], "damaged_original_failed_without_partial_delivery": True}


def exercise(rpc, leaf, session, case, sources, owner, subject, before, *, save):
    args, raw = cold(rpc, leaf, session, case, sources)
    if not save:
        read_controls(rpc, leaf, session, case, sources, owner, args, raw)
    if case == "wind":
        return {"read_only": True, "repair_direction": raw["repair_direction"]}
    action = raw["next_actions"]["inspect_changed_reference_material_point"]["compare_these_points_if_selected"]
    if not save:
        qualified = follow(rpc, leaf, "ACTUAL_POINT_BEFORE_NARROW_FOREGROUND", action)
        narrow = {**args, "target": args["reference"]}
        with_foreground(rpc, leaf, owner, sources, qualified["target"], action["arguments"], narrow)
    return complete_trial(rpc, leaf, session, owner, subject, before, action, args, save)
