"""Verify read-only region evidence and explicitly select a new native point for one trial."""
from pathlib import Path
import sys

import numpy as np

from check079 import (VERIFY, addressed, ensure, follow, host, inputs, invoke, put, read, request)
from candidate078 import route_scope
from audit078 import audit as audit_pictures


sys.path.insert(0, str(VERIFY / "m6_plugin_bound_reference_to_preview_078/scoring"))
from score078 import draft_score


def compare(rpc, leaf, label, args):
    value = invoke(rpc, leaf, label, args)
    ensure(value["writes"] == 0 and value["geometry_edit_authorized"] is False, value)
    return value


def regional(rpc, leaf, label, args):
    value = compare(rpc, leaf, label, args)
    ensure(value["status"] == "regional_reference_compared" and "relation_ref" not in value, value)
    actions = value.get("next_actions", {})
    ensure("preview" not in actions and "assess" not in actions, value)
    for role in ("target", "reference"):
        actual = value[role]
        ensure(actual.get("coverage") is not None and actual.get("same_location_history") is not None, actual)
        ensure(len(actual.get("witnesses", [])) <= 3, actual)
    return value


def original_req(session, views, case):
    left, right = inputs(case)["B_TWO_BOXES"]
    return request(session, addressed(views, *left), addressed(views, *right),
                   "cheekward_slope" if case == "wind" else "horizontal_relief")


def native_arrays(leaf, owner, subject, name):
    destination = leaf / (name + ".npz")
    host.base.gui_qa(owner, "READ_" + name, f"""import bpy, numpy as np
obj=bpy.context.scene.objects[{subject!r}].evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh=obj.data
mesh.calc_loop_triangles()
points=np.empty(len(mesh.vertices)*3,dtype=np.float32)
faces=np.empty(len(mesh.loop_triangles)*3,dtype=np.int32)
mesh.vertices.foreach_get('co',points)
mesh.loop_triangles.foreach_get('vertices',faces)
world=np.asarray(obj.matrix_world,dtype=np.float64)
points=points.reshape(-1,3).astype(np.float64)@world[:3,:3].T+world[:3,3]
np.savez_compressed({str(destination)!r},world_mm=points*1000*bpy.context.scene.unit_settings.scale_length,
    faces=faces.reshape(-1,3))
print(len(points))
""", leaf)
    return destination


def with_foreground(rpc, leaf, owner, sources, point, point_args, region_args):
    direction = np.array(sources["current"]["views"][point["view_role"]]["world_camera"], dtype=float)[:3, 2]
    # Put a real evaluated surface directly in front of this material point along its visible ray.
    location = (np.array(point["world"]) + .005 * direction).tolist()
    host.base.gui_qa(owner, "REAL_NARROW_FOREGROUND_PLACEMENT", f"""import bpy
bpy.ops.mesh.primitive_cube_add(size=.0003, location={location!r})
o=bpy.context.object
o.name='M6 079 Owned Foreground'
print((o.name,list(o.location),list(o.dimensions)))
""", leaf)
    try:
        blocked = compare(rpc, leaf, "REAL_NARROW_OCCLUSION_POINT", point_args)
        ensure(blocked["target"]["reason"] == "other_object_is_first_in_view" and
               blocked.get("transfer") == "unknown", blocked)
        box = regional(rpc, leaf, "REAL_NARROW_OCCLUSION_BOX", region_args)
        ensure(all(box[role]["coverage"]["unverified_reasons"].get("other_object_is_first_in_view", 0) == 1
                   for role in ("target", "reference")), box)
        return box
    finally:
        host.base.gui_qa(owner, "REMOVE_OWNED_FOREGROUND", """import bpy
o=bpy.data.objects['M6 079 Owned Foreground']
bpy.data.objects.remove(o,do_unlink=True)
print('removed owned foreground')
""", leaf)


def chosen_trial(rpc, leaf, owner, subject, session, before, selected, original):
    scope = route_scope(rpc, leaf, "EXPLICIT_CLEAR_SOURCE", selected, selected["target"]["triangle"])
    # Comparison from this bound source confirms no implicit change from the regional read.
    chosen = compare(rpc, leaf, "REBIND_EXPLICIT_POINT_COMPARISON", original)
    ensure(chosen["transfer"] == "supported" and chosen["target"]["triangle"] == selected["target"]["triangle"], chosen)
    assessment = follow(rpc, leaf, "ASSESS_SELECTED_REFERENCE_IN_CURRENT_SCOPE", chosen["next_actions"]["assess"])
    readiness = assessment["trial_readiness"]
    ensure(assessment["writes"] == 0 and readiness["moved_vertex_count"] == 0 and
           readiness["trial_attempts_remaining"] == 1 and readiness["can_start_reversible_preview"] is True, assessment)
    ensure(before == host.base.probe(owner, leaf, "AFTER_READS_BEFORE_PREVIEW", subject), "Read changed native state")
    zero = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_BEFORE")
    action = assessment["next_actions"]["preview"]
    ensure(action["arguments"]["relation_ref"] == chosen["relation_ref"] and
           action["arguments"]["scope_ref"] == scope["scope_ref"], action)
    draft = follow(rpc, leaf, "TRIAL_VIA_EXACT_RETURNED_ACTION", action)
    ensure(draft["status"] == "previewed", draft)
    ref = draft["preview_ref"]
    try:
        evidence = draft["surface_estimate"]["same_side_history"]
        ensure(evidence["guided_reference_relation_ref"] == chosen["relation_ref"], evidence)
        actual = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_PREVIEW")
        combined = leaf / "ACTUAL_NATIVE_PAIR.npz"
        with np.load(zero, allow_pickle=False) as before_rows, np.load(actual, allow_pickle=False) as after_rows:
            ensure(np.array_equal(before_rows["faces"], after_rows["faces"]), "Preview changed the native topology")
            np.savez_compressed(combined, zero_mm=before_rows["world_mm"], world_mm=after_rows["world_mm"],
                                faces=after_rows["faces"])
        score = draft_score(combined, leaf / "EXPLICIT_CLEAR_SOURCE_BIND.json")
        put(leaf / "UNALTERED_524_FACES_SCORE.json", score)
        active = host.base.probe(owner, leaf, "ACTUAL_ACTIVE_DRAFT", subject)
        ensure(active["evaluated"] != before["evaluated"] and active["keys"] != before["keys"], active)
        invalid = invoke(rpc, leaf, "ACTIVE_CATALOGUE_IMAGE_EXPIRED", original, expect_error=True)
        ensure(invalid["error"].endswith("guided_reference_original_image_expired_after_geometry_change") and
               invalid["host_mutation_started"] is False, invalid)
        png = invoke(rpc, leaf, "SAME_DRAFT_NEUTRAL_ORIGINALS", {"op": "view_preview", "session_id": session,
                     "preview_ref": ref, "view_set": "decision"})
        ensure(png["status"] == "preview_view" and png["preview_ref"] == ref and len(png["images"]) >= 4, png)
        review = invoke(rpc, leaf, "ACTUAL_PROTECTION_AND_REVIEW", {"op": "review", "session_id": session,
                        "preview_ref": ref})
        ensure(review["preview_ref"] == ref and review["checks"]["status"] == "pass", review)
        ensure(active == host.base.probe(owner, leaf, "UNCHANGED_AFTER_REVIEW", subject), "Review changed native state")
    finally:
        rollback = invoke(rpc, leaf, "ACTUAL_ROLLBACK", {"op": "revert", "session_id": session, "preview_ref": ref})
        ensure(rollback["base_evaluated_geometry_exact"], rollback)
        ensure(before == host.base.probe(owner, leaf, "AFTER_ROLLBACK", subject), "Rollback changed native state")
        restored = native_arrays(leaf, owner, subject, "ACTUAL_NATIVE_RESTORED")
        with np.load(zero, allow_pickle=False) as original_rows, np.load(restored, allow_pickle=False) as restored_rows:
            ensure(all(np.array_equal(original_rows[key], restored_rows[key]) for key in ("world_mm", "faces")),
                   "Independent rollback capture differs from the original")
    reread = compare(rpc, leaf, "ORIGINAL_POINT_READABLE_AFTER_ROLLBACK", original)
    ensure(reread["selection_context"]["trial_attempts_remaining"] == 0, reread)
    return {"bound": scope["scope_ref"], "selected": chosen["relation_ref"], "real_trial": ref,
            "score": score, "contact": review["checks"]["contact_and_face_orientation"],
            "originals_delivery": png["originals_delivery"], "rolled_back": True}


def artec(rpc, leaf, session, views):
    query = original_req(session, views, "artec")
    active = read(leaf / "REPLAY_B_TWO_BOXES.json")["value"]
    fixed = {
        "ARTEC_REVERSED": {**query, "target": query["reference"], "reference": query["target"]},
        "ARTEC_SHIFTED_BOX": {**query, "target": addressed(views, "current", "front", (402, 331, 640, 745))},
        "ARTEC_SAME_CURRENT_BOX": {**query, "target": query["reference"]},
        "ARTEC_OLD_DONOR": {**query, "reference": addressed(views, "historical", "front", (825, 370, 1180, 680))},
        "ARTEC_POINTS_DETAIL": {**query, "measurement_detail": "points"},
    }
    controls = {tag: regional(rpc, leaf, tag, args) for tag, args in fixed.items()}
    for label, coordinates, marker in (
        ("TOO_WIDE", (400, 400, 1300, 730), "guided_reference_box_requires_9_to_512_inclusive_pixels_per_side"),
        ("REVERSED_CORNERS", (610, 400, 400, 730), "guided_reference_box_corners_reversed"),
        ("OUTSIDE_IMAGE", (400, 400, 640, 1440), "guided_reference_box_requires_original_image_integer_pixels"),
    ):
        invalid = invoke(rpc, leaf, "ARTEC_" + label,
                         {**query, "target": addressed(views, "current", "front", coordinates)}, expect_error=True)
        ensure(invalid["error"] == marker and invalid["host_mutation_started"] is False, invalid)
    foreign_image = {**query, "target": {**query["target"], "image_ref": "reference-image:" + "0" * 64}}
    invalid = invoke(rpc, leaf, "ARTEC_UNAVAILABLE_IMAGE", foreign_image, expect_error=True)
    ensure(invalid["host_mutation_started"] is False and "image" in invalid["error"], invalid)
    return active, controls


def wind(rpc, leaf, session, views):
    query = original_req(session, views, "wind")
    lateral = regional(rpc, leaf, "WIND_LATERAL", {**query, "feature": "horizontal_relief"})
    old = invoke(rpc, leaf, "WIND_ORIGINAL_LONGITUDINAL",
                 {"op": "measure_same_side_surface", "session_id": session})
    ensure(old["transfer_status"] == "unknown", old)
    visible = compare(rpc, leaf, "WIND_LEGACY_CONFIRMED_HORIZONTAL", request(session,
        addressed(views, "current", "front", (917, 839)), addressed(views, "historical", "front", (917, 839))))
    ensure(visible["target"]["section"]["covered"] == 15 and visible["transfer"] == "unknown", visible)
    wrong = compare(rpc, leaf, "WIND_ACTUAL_WRONG_MATERIAL", request(session,
        addressed(views, "current", "front", (917, 818)), addressed(views, "historical", "front", (917, 839))))
    ensure(wrong["target"]["reason"] == "first_hit_not_registered_skin", wrong)
    refused = invoke(rpc, leaf, "WIND_PHYSICAL_WRITE_REQUEST_REFUSED", {"op": "preview", "session_id": session,
                     "scope_ref": "invalid-wind", "edit": "reconstruct_eye", "strength": "moderate"}, expect_error=True)
    ensure("write" in str(refused) or "read_only" in str(refused), refused)
    return {"lateral": lateral, "longitudinal": old, "legacy_lateral": visible, "wrong_material": wrong}


def exercise(rpc, leaf, session, case, sources, summary, owner, subject, before, views, *, trial_only=False):
    if case == "wind":
        summary.update(wind(rpc, leaf, session, views))
        return
    if trial_only:
        active = regional(rpc, leaf, "REPLAY_B_TWO_BOXES", original_req(session, views, "artec"))
    else:
        active, controls = artec(rpc, leaf, session, views)
        summary["rechecked_regions"] = list(controls)
    alternatives = active["next_actions"]["inspect_changed_reference_material_point"]
    follow(rpc, leaf, "EXPLICIT_CHOICE_OPEN_EXACT_ORIGINALS", alternatives["open_exact_originals"])
    choice = alternatives["compare_these_points_if_selected"]
    args = choice["arguments"]
    ensure("box" not in args["target"] and "box" not in args["reference"], choice)
    ensure(args["target"]["image_ref"] == views["current", "front"] and
           args["reference"]["image_ref"] == views["historical", "front"], choice)
    selection = compare(rpc, leaf, "EXPLICIT_CHOICE_AFTER_REGION_READ", args)
    if trial_only:
        ensure(selection["transfer"] == "supported", selection)
        summary["chosen_trial"] = chosen_trial(rpc, leaf, owner, subject, session, before, selection, args)
        return
    self_pick = {**args, "reference": args["target"]}
    unchanged = compare(rpc, leaf, "EXPLICIT_CONTROL_CURRENT_SELF", self_pick)
    ensure(unchanged["transfer"] == "unchanged" and "locate" not in unchanged["next_actions"], unchanged)
    fail = compare(rpc, leaf, "EXPLICIT_CONTROL_OTHER_CURRENT_SIDE", {**args,
        "reference": addressed(views, "current", "front", (515, 525))})
    ensure(fail["transfer"] == "unknown" and "locate" not in fail["next_actions"], fail)
    ensure(selection["target"]["status"] == "observed", selection)
    with_foreground(rpc, leaf, owner, sources, selection["target"], args,
        {**original_req(session, views, "artec"), "target": original_req(session, views, "artec")["reference"]})
    refreshed = compare(rpc, leaf, "EXPLICIT_CHOICE_AFTER_FOREGROUND_REMOVED", args)
    ensure(refreshed["transfer"] == "supported" and "locate" in refreshed["next_actions"], refreshed)
    summary["chosen_trial"] = chosen_trial(rpc, leaf, owner, subject, session, before, refreshed, args)


if __name__ == "__main__":
    audit_pictures(Path(sys.argv[1]))
