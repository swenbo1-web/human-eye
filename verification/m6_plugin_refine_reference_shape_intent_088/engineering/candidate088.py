"""Run the candidate's read-only section and actual scene controls."""
import sys

import numpy as np

from check079 import invoke
from prepare088 import VERIFY, ensure, host, pin, put, read

sys.path.insert(0, str(VERIFY / "m6_plugin_bound_reference_to_preview_078/scoring"))
from score078 import score_selection


def check_intent(reply, expected=None):
    shape = reply["shape_evidence"]
    intent = shape["shape_intent"]
    for role, old in zip(("target", "reference"), shape["sections_in_source_order"]):
        row = intent["separate_sections"][role]
        section = old["section"]
        trace = section.get("trace_mm", [])
        ensure(row["source"] == old["source"] and row["image_ref"] == old["image_ref"] and
               row["axis"] == section.get("axis") and row["anchor_pixel"] == section.get("anchor_pixel") and
               row["anchor_triangle"] == section.get("anchor_triangle") and
               row["covered_stations"] == sum(height is not None for _, height in trace), row)
        if expected is not None:
            fixed = expected[old["source"]]
            ensure(row["runs"] == fixed["same_source_groups"] and
                   row["skin_material_registered"] == fixed["skin_material_registered"] and
                   row["missing_station_reasons"] == fixed["missing_reasons"], row)
    restoration, pref = intent["restoration"], intent["preference_comparison"]
    cross = shape["cross_draft_same_material"]
    ensure(restoration["status"] == cross["status"] and restoration["material_pair_coverage"] == cross["coverage"] and
           all(restoration[key] is None for key in ("restoration_direction", "target_surface", "displacement_mm")) and
           not pref["geometry_edit_authorized"], intent)
    return intent


def refusal(rpc, leaf, label, args, reason=None):
    body = invoke(rpc, leaf, label, args, expect_error=True)
    ensure(not body.get("host_mutation_started") and not body.get("writes", 0) and
           (reason is None or reason in str(body)), body)
    return body


def wind_boundary(rpc, leaf, owner, sources, frozen, full, compared):
    args = frozen["toward_cheek"]["request"]
    reversed_args = {**args, "target": args["reference"], "reference": args["target"], "include_originals": True}
    reverse = compared(rpc, leaf, "REVERSED_REQUEST_ROLES_KEEP_TRUE_SOURCE", reversed_args)
    original = read(leaf / "TRUE_087_TOWARD_CHEEK.json")["value"]
    ensure(reverse["target"] == original["reference"] and reverse["reference"] == original["target"], reverse)
    original_intent = check_intent(original)
    reverse_intent = check_intent(reverse)
    ensure(reverse_intent["separate_sections"]["target"] == original_intent["separate_sections"]["reference"] and
           reverse_intent["separate_sections"]["reference"] == original_intent["separate_sections"]["target"] and
           reverse_intent["preference_comparison"]["current_selection_role"] == "reference", reverse_intent)
    refusal(rpc, leaf, "FOREIGN_SESSION_REFUSED", {**args, "session_id": "engineering-owner-088-unrelated"}, "session")
    refusal(rpc, leaf, "OUTSIDE_ORIGINAL_REFUSED", {**args, "target": {**args["target"], "box": {
        **args["target"]["box"], "x2": 1440}}}, "guided_reference_box_requires_original_image_integer_pixels")
    refusal(rpc, leaf, "UNKNOWN_ORIGINAL_CREDENTIAL_REFUSED", {**args, "target": {**args["target"],
        "image_ref": "reference-image:" + "0" * 64}}, "guided_reference_unknown_or_expired_image")
    refusal(rpc, leaf, "READ_ONLY_SCENE_REFUSES_PREVIEW", {"op": "preview", "session_id": args["session_id"],
        "scope_ref": "local-refine-scope:"+"0"*32, "edit":"reconstruct_eye", "strength":"moderate"})

    choice = full["request"]["target"]
    views = {(alias, key): (view, src) for alias, src in sources.items() for key, view in src["views"].items()}
    native = score_selection(choice, views)
    ensure(native["triangle"] == 50661 and native["other_view"]["same_frozen_visible_first_surface"], native)
    inverse = np.asarray(sources["current"]["views"]["oblique"]["world_camera"], dtype=float)[:3, 2]
    cube_center = (np.asarray(native["world"]) + .005 * inverse).tolist()
    put(leaf / "OCCLUDER_LOCATION_FROZEN.json", {"independent_original_point": native, "new_foreground_center": cube_center,
        "cube_width_m": .0004, "control_intent": "block one known otherwise-visible exact current anchor"})
    name = "M6 088 Private Occlusion Witness"
    host.base.gui_qa(owner, "ADD_REAL_PRIVATE_OBLIQUE_OCCLUSION", f"""import bpy
bpy.ops.mesh.primitive_cube_add(size=.0004,location={cube_center!r})
bpy.context.object.name={name!r}
bpy.context.view_layer.update()
print(bpy.context.object.name,tuple(bpy.context.object.location),tuple(bpy.context.object.dimensions))
""", leaf)
    try:
        blocked = compared(rpc, leaf, "TRUE_OCCLUSION_UNKNOWN_CURRENT_SECTION", full["request"])
        blocked_intent = check_intent(blocked)
        target, history = (blocked_intent["separate_sections"][role] for role in ("target", "reference"))
        ensure(blocked["target"]["coverage"]["unverified_reasons"].get("other_object_is_first_in_view") == 1 and
               target["covered_stations"] == 0 and target["runs"] == [] and
               target["anchor_failure"] == "no_two_view_selected_surface" and
               history["covered_stations"] == 15, blocked)
    finally:
        host.base.gui_qa(owner, "REMOVE_ONLY_OWNED_OCCLUSION", f"""import bpy
bpy.data.objects.remove(bpy.data.objects[{name!r}],do_unlink=True)
bpy.context.view_layer.update()
print('removed')
""", leaf)
    recovered = compared(rpc, leaf, "ACTUAL_RESTORED_FULL_HORIZONTAL", full["request"])
    keep = read(leaf / "FULL_HORIZONTAL_PROFILES_DISTINCT_TISSUE.json")["value"]
    ensure(recovered["shape_evidence"] == keep["shape_evidence"] and
           recovered["target"] == keep["target"] and recovered["reference"] == keep["reference"], recovered)
    return {key: pin(leaf / (tag + ".json")) for key, tag in {
        "reverse": "REVERSED_REQUEST_ROLES_KEEP_TRUE_SOURCE", "no_motion": "READ_ONLY_SCENE_REFUSES_PREVIEW",
        "actual_occlusion": "TRUE_OCCLUSION_UNKNOWN_CURRENT_SECTION", "after_occlusion": "ACTUAL_RESTORED_FULL_HORIZONTAL",
        "out_of_bounds":"OUTSIDE_ORIGINAL_REFUSED", "wrong_session":"FOREIGN_SESSION_REFUSED",
        "unknown_ref":"UNKNOWN_ORIGINAL_CREDENTIAL_REFUSED"}.items()}

def verify_review_images(leaf, view, preview):
    from PIL import Image
    recorded = read(leaf / "SAME_DRAFT_NEUTRAL_ORIGINALS.json")
    ensure(view["status"] == "preview_view" and view["preview_ref"] == preview and
           recorded["image_count"] == 8, view)
    blocks = {x["content_index"]: x for x in recorded["images"]}
    declared = {x["role"]: x for x in view["images"]}
    paths = {}
    for row in view["originals_delivery"]["files"]:
        role = row["role"]
        exact = pin(row["path"])
        image = declared[role]
        block = blocks[image["content_index"]]
        ensure(exact["sha256"] == row["sha256"] == image["sha256"] == block["sha256"] and
               exact["bytes"] == block["bytes"], row)
        with Image.open(exact["path"]) as png:
            png.load()
            ensure(png.format == "PNG" and png.size == (1440, 1440), row)
        paths[role] = exact
    required = ("closeup_before", "closeup_preview", "portrait_before", "portrait_preview")
    ensure(all(key in paths for key in required) and
           len({paths[key]["sha256"] for key in required}) == 4, paths)
    result = {key: paths[key] for key in required}
    put(leaf / "FOUR_OPENABLE_DECISION_ORIGINALS.json", result)
    return result


def artec(rpc, leaf, session, owner, subject, before, compared):
    from candidate081 import native_arrays, score_trial
    from candidate086 import a_real_preview, actual_revert
    from check079 import follow
    from prepare088 import BOOK, LOCKED, PAST

    fixed = read(BOOK)["artec_operator_positive_and_normal"]
    expected = fixed["existing_trial"]
    frozen = read(LOCKED)["artec"]
    result = {}
    replies = {}
    for label in ("changed", "unchanged"):
        tag = "TRUE_087_ARTEC_" + label.upper()
        old = frozen[label]
        ensure(old["request"]["session_id"] == session, old["request"])
        reply = compared(rpc, leaf, tag, old["request"])
        check_intent(reply)
        for role in ("target", "reference"):
            before_role, current = old["body"][role], reply[role]
            ensure(current == before_role and
                   current["coverage"]["paired_same_material_location"] == fixed[label]["paired"] and
                   current["same_location_history"]["inward"] == fixed[label]["inward"] and
                   current["same_location_history"]["within_repeatability"] == fixed[label]["within_repeatability"],
                   current)
        ensure([x["sha256"] for x in read(leaf / (tag+".json"))["images"]] == old["images"], tag)
        replies[label] = reply
        result[label] = pin(leaf / (tag + ".json"))
    stable = replies["unchanged"]
    args = frozen["unchanged"]["request"]
    self_compare = compared(rpc, leaf, "REAL_SAME_DRAFT_SELF_MEASUREMENT",
                            {**args, "reference":args["target"]})
    ensure(self_compare["target"] == self_compare["reference"] and
           self_compare["target"]["same_location_history"]["within_repeatability"] == 81 and
           self_compare["feature_comparison"]["target_minus_reference"] == 0.0 and
           not stable["observation_to_trial"]["candidates"], self_compare)
    choices = replies["changed"]["observation_to_trial"]["candidates"]
    actual = [row for row in choices if row["target_triangle"] == row["reference_triangle"] == expected["selected_face"]
              and row["selection"]["target"]["pixel"] == expected["selected_pixel"]]
    ensure(len(actual) == 1 and actual[0]["next_request"] and actual[0]["transfer"] == "supported", choices)
    selected = actual[0]
    observed = selected["next_request"]
    ensure(expected["trial_strength"] in observed["choose_strength"], observed)
    prep = invoke(rpc, leaf, "CURRENT_SELECTED_POINT_MODERATE_PREPARATION",
                  {**observed["arguments"], "strength": expected["trial_strength"]})
    old_pinned = PAST / "consumer/formal_001/AUDITED_087_FINAL.json"
    ensure(pin(old_pinned)["sha256"] == "0fdf7e734968ca3388745c0c5e8575b4b5a4cea65d5c0b4443f1f260fb496e8f", old_pinned)
    old = read(old_pinned)["formal_slots"]["artec_full_B"]
    old_choice = old["actual_final_preview_binding"][0]["prepared_or_bound_to_actual_scope"][0]
    ensure(prep["status"] == "prepared" and prep["writes"] == 0 and prep["moved_vertex_count"] == 0 and
           prep["selection"]["strength"] == expected["trial_strength"] and
           prep["selection"]["target"] == old_choice["tool_original_target"] and
           prep["selection"]["reference"] == old_choice["reference"], prep)
    preview, score, active = a_real_preview(rpc, leaf, owner, subject, before, prep)
    ref = preview["preview_ref"]
    view = invoke(rpc, leaf, "SAME_DRAFT_NEUTRAL_ORIGINALS",
                  {"op":"view_preview", "session_id":session, "preview_ref":ref, "view_set":"decision"})
    visual = verify_review_images(leaf, view, ref)
    review = invoke(rpc, leaf, "ACTUAL_REVIEW_PROTECTION_AND_CONTACT",
                    {"op":"review", "session_id":session, "preview_ref":ref})
    ensure(review["checks"]["status"] == "pass" and
           review["checks"]["contact_and_face_orientation"]["status"] == "pass", review)
    denial = refusal(rpc, leaf, "GENUINE_GALLERY_EXPIRED_BY_ACTIVE_GEOMETRY",
                     {"op":"reference_gallery", "session_id":session},
                     "guided_reference_original_image_expired_after_geometry_change")
    ensure(host.base.probe(owner, leaf, "NO_MOVEMENT_AFTER_READ_AND_ACTIVE_GALLERY_REFUSAL", subject) == active,
           "Read-only calls modified active trial")
    rollback = actual_revert(rpc, leaf, session, owner, subject, before, active, preview, view["reviewed_draft"])

    old_render = old["native_and_save_proof"]["cold_file_or_snapshot_read"]
    old_mesh = pin(old_render["full_score"]["input_npz"]["path"])
    ensure(old_mesh == old_render["full_score"]["input_npz"] and
           pin(old_render["source"]["path"]) == old_render["source"], old_render)
    exact_fields = ("world_mm", "zero_mm", "faces")
    with np.load(leaf / "ACTUAL_NATIVE_PAIR.npz", allow_pickle=False) as now, \
         np.load(old_mesh["path"], allow_pickle=False) as prior:
        geometry = {key: np.array_equal(now[key], prior[key]) for key in exact_fields}
    ensure(all(geometry.values()), ("Ordinary 088 preview disagrees with prior independent cold file", geometry, score))
    ensure(not list((leaf / "delivery").glob("*.blend")), "Reference-only engineering wrote a new delivery")
    return {**result, "same_draft": pin(leaf / "REAL_SAME_DRAFT_SELF_MEASUREMENT.json"), "active_stale": denial,
            "selection": prep["selection"], "ordinary_review": pin(leaf / "ACTUAL_REVIEW_PROTECTION_AND_CONTACT.json"),
            "four_originals": visual, "score": score, "old_independent_mesh": old_mesh,
            "old_independent_delivery": old_render["source"], "arrays_equal_to_087": geometry,
            "rollback": rollback, "actual_delivery_count": 0}
