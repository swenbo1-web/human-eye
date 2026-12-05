"""Exercise the actual caller-selected action and its read boundaries in production stdio."""
from pathlib import Path

import numpy as np

from check083 import OP, ensure, host, invoke, load_originals, pin, put, read, request
from candidate081 import fail
from paired082 import m4


def configure(leaf, template, routes):
    config = read(template)
    config["local_refine"]["point_reinspection"] = {"command": routes["m4"]["downstream"], "source_sha256": m4.SOURCE}
    output = leaf / "ARMED_M4_POINT_REINSPECTION.json"
    put(output, config)
    return output


def action(session, target):
    return {"op": OP, "session_id": session, "target": target}


def checked_caller_point(leaf, label, body, case):
    receipt = read(leaf / (label + ".json"))
    ensure(body["requested_original"] == case["addresses"]["current"] and body["writes"] == 0 and
           body["geometry_edit_authorized"] is False and body["historical_relation"] == "not_measured", body)
    original = body.get("original", {})
    frozen = case["source_pick"]
    ensure(original["triangle"] == frozen["face"] and original["ordered_vertices"] == frozen["ordered_vertices"] and
           np.linalg.norm(np.array(original["world_m"])-frozen["world_m"])*1000 < .008, body)
    ensure(len(body["work"]["observer_requests"]) == 3 and all(step["returned"] for step in body["work"]["observer_requests"]), body)
    ensure(body["work"]["observer_close"]["exit_code"] == 0 and body["work"]["observer_close"]["reader_closed"] and
           not body["work"]["observer_close"]["forced"], body)
    view = body["oblique"]
    ensure(len(receipt["images"]) == 1 and receipt["images"][0]["content_index"] == view["image_content_index"], receipt)
    metadata = view["original_png"]
    data = pin(Path(metadata["path"]))
    ensure(data["sha256"] == receipt["images"][0]["sha256"] == view["frame"]["image_sha256"] and
           data["bytes"] == receipt["images"][0]["bytes"], receipt)
    ensure(view["frame"] != body["observer_front"]["frame"], body)
    if body["status"] == "point_reinspected":
        ensure(body["current_address"] == case["addresses"]["current"] and
               view["native_validation"]["exact_original_visible_in_child"] and
               view["original_continuous_ray"]["triangle"] == original["triangle"], body)
    else:
        ensure(body["status"] == "unknown" and "current_address" not in body and
               not view["native_validation"]["exact_original_visible_in_child"], body)
    return data


def source_controls(rpc, leaf, session, sources, owner, subject, before, approved):
    historic = sources["historical"]["views"]["front"]["image_ref"]
    args = action(session, approved["addresses"]["current"])
    fail(rpc, leaf, "FOREIGN_OR_HISTORICAL_IMAGE_REF_REJECTED", action(session, {"image_ref": historic,
         "pixel": approved["original_xy"]}), "point_reinspection_image_is_not_the_current_front_original")
    fail(rpc, leaf, "STALE_IMAGE_REF_REJECTED", action(session, {"image_ref": "reference-image:" + "0" * 64,
         "pixel": approved["original_xy"]}), "point_reinspection_image_is_not_the_current_front_original")
    fail(rpc, leaf, "OTHER_SESSION_REJECTED", {**args, "session_id": "083-unrelated"},
         "point_reinspection_requires_current_session_and_selected_point")

    m4_config = read(leaf / "m4_runtime/CONNECTOR.json")
    stock_audit = Path(m4_config["audit_file"])
    prior_observer = pin(stock_audit)
    host.base.gui_qa(owner, "ACTUAL_EXTERNAL_TRANSFORM_BEGIN", f"""import bpy
o=bpy.context.scene.objects[{subject!r}]
bpy.app.driver_namespace['he083_orig_location']=tuple(o.location)
o.location.x+=.00021
bpy.context.view_layer.update()
print(list(o.location))
""", leaf)
    try:
        result = fail(rpc, leaf, "CURRENT_REFERENCE_REJECTED_AFTER_ACTUAL_EXTERNAL_EDIT", args,
                      "guided_reference_original_image_expired_after_geometry_change")
        after_observer = pin(stock_audit)
        ensure(result["status"] in ("unknown", "error") and not result.get("work", {}).get("observer_requests") and
               prior_observer == after_observer and
               read(leaf / "CURRENT_REFERENCE_REJECTED_AFTER_ACTUAL_EXTERNAL_EDIT.json")["image_count"] == 0, result)
        put(leaf / "STALE_GEOMETRY_NO_OBSERVER_BUSINESS.json", {"before": prior_observer, "after": after_observer,
            "physical_edit_refused": True, "actual_png_blocks": 0})
    finally:
        host.base.gui_qa(owner, "ACTUAL_EXTERNAL_TRANSFORM_RESTORE", f"""import bpy
o=bpy.context.scene.objects[{subject!r}]
o.location=bpy.app.driver_namespace.pop('he083_orig_location')
bpy.context.view_layer.update()
print(list(o.location))
""", leaf)
    ensure(host.base.probe(owner, leaf, "EXACT_STATE_AFTER_RESTORED_FOREIGN_EDIT", subject) == before,
           "Physical source was not restored")
    return result


def candidate(rpc, leaf, session, sources, routes, cases, owner, subject, before, *, third_only=False):
    explicit = cases["artec_A/explicit_first"]
    old_model_box = {"image_ref": explicit["addresses"]["current"]["image_ref"],
                     "box": {"x1":390, "y1":320, "x2":590, "y2":710}}
    exact_second = cases["artec_B/explicit_second"]
    dispatch = (("A_EXPLICIT_FIRST", "artec_A/explicit_first", explicit["addresses"]["current"]),
                ("B_ORIGINAL_FIRST_BOX", "artec_B/first_box_midpoint", old_model_box),
                ("B_EXPLICIT_SECOND_UNIQUE_CURRENT_FRONT", "artec_B/explicit_second", {"pixel":exact_second["original_xy"]}))
    if third_only:
        dispatch = dispatch[-1:]
    historical = sources["historical"]["views"]["front"]
    # Give the comparator only the history bytes, so its later refusal can be
    # attributed to the fact the caller's front was not emitted by reinspection.
    known = invoke(rpc, leaf, "HISTORICAL_ONLY_ORIGINAL_DELIVERED", {"op":"reference_gallery", "session_id":session,
                   "image_refs":[historical["image_ref"]]})
    ensure(known["images"][0]["sha256"] == historical["file"]["sha256"] and
           read(leaf / "HISTORICAL_ONLY_ORIGINAL_DELIVERED.json")["image_count"] == 1, known)
    outputs = {}
    for label, case_id, target in dispatch:
        with m4.route_call(routes["m4"], m4=True):
            result = invoke(rpc, leaf, label, action(session, target), expect_error=None)
        outputs[case_id] = {"receipt": pin(leaf / (label + ".json")), "status": result["status"],
                            "oblique": checked_caller_point(leaf, label, result, cases[case_id])}
        if label == "B_ORIGINAL_FIRST_BOX":
            ensure(result["selection_convention"] == "center_of_caller_selected_box" and
                   result["original"]["license"] == "protected_or_outside_original_license", result)
        if label == "B_EXPLICIT_SECOND_UNIQUE_CURRENT_FRONT":
            ensure(result["status"] == "point_reinspected" and result["original"]["license"] == "within_registered_domain", result)
            carried = result["current_address"]
            ensure(carried == exact_second["addresses"]["current"], result)
            exact_second["addresses"]["current"] = carried

    pending_delivery = fail(rpc, leaf, "REINSPECTION_DID_NOT_ISSUE_UNSENT_M6_FRONT_ORIGINAL",
                            request(session, exact_second["addresses"]), "guided_reference_read_exact_original_images_first")
    load_originals(rpc, leaf, session, sources, ("front",))

    if not third_only:
        left = cases["artec_B/first_box_midpoint"]
        comparison = request(session, left["addresses"])
        ordinary = invoke(rpc, leaf, "OUTSIDE_ORIGINAL_PERMISSION_HISTORICAL_COMPARISON", comparison)
        ensure(ordinary.get("transfer") != "supported" and ordinary["writes"] == 0 and
               "assess" not in ordinary["next_actions"], ordinary)
        fail(rpc, leaf, "OUTSIDE_ORIGINAL_PERMISSION_PREPARATION_REJECTED",
             {**comparison, "op": "prepare_reference_trial", "strength": "moderate"})
    stale = source_controls(rpc, leaf, session, sources, owner, subject, before, exact_second)
    return {"caller_points": outputs, "same_original_selected_for_trial": exact_second["addresses"]["current"],
            "stale_original_real_external_edit": stale, "comparison_refusal_until_actual_front_received": pending_delivery}
