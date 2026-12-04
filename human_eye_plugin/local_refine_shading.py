"""Transactional, pose-bound review and selective shading in the ordinary Blender host."""
import json
import os
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

import bpy
from mathutils import Vector
import numpy as np

from . import local_refine_native as native
from . import local_refine_occlusion as occlusion
from . import local_refine_shading_native as layer
from . import local_refine_visual as visual
from .local_refine_shading_config import AMOUNTS, DECISION_PICTURES, chord_reading


def _action(spec, op, **args):
    return {"op": op, "session_id": spec["session_id"], **args}


def _keep(reason, **facts):
    return {"status": "kept", "reason": reason, "writes": 0, "geometry_repaired": False, **facts}


def _lights(scene):
    return native.fingerprint([(
        obj.name_full, obj.hide_render, obj.hide_get(), [list(row) for row in obj.matrix_world],
        obj.data.type, obj.data.energy, tuple(obj.data.color), obj.data.use_nodes)
        for obj in sorted(scene.objects, key=lambda obj: obj.name_full) if obj.type == "LIGHT"])


def _snapshot_context(obj, reading=None):
    state = layer.signature(obj) if reading is None else reading
    scene = bpy.context.scene
    _, appearance, _ = visual.context(scene, obj, state["state_sha256"], verified_shading=True)
    return state, appearance, _lights(scene)


def _frame(spec):
    scene = bpy.context.scene
    proof = spec["registration"]
    native.require([scene.frame_current, scene.frame_subframe] == proof["frame"]
                   and scene.unit_settings.scale_length == proof["units_m"],
                   "local_refine_shading_registered_pose_or_units_changed")


def _first(scene, graph, point, outward, reach):
    return scene.ray_cast(graph, Vector(point + outward * reach), Vector(-outward), distance=reach * 2)


def _anchor_views(spec, obj, anchor, polygon):
    scene, graph = bpy.context.scene, bpy.context.evaluated_depsgraph_get()
    reach = float(spec["registration"]["visibility_ray"]["max_distance_world"])
    epsilon = native.POSITION_TOLERANCE_M / spec["registration"]["units_m"]
    findings = {}
    for view in ("front", "target_angle"):
        direction = native.unit(spec["visual"]["views"][view]["back"])
        hit, position, normal, first_polygon, owner, _ = _first(scene, graph, anchor, direction, reach)
        valid = bool(hit and owner.original == obj and first_polygon == polygon
                     and np.linalg.norm(np.asarray(position) - anchor) <= epsilon
                     and np.asarray(normal) @ direction >= .2)
        findings[view] = {"first_layer": "same_registered_skin" if valid else "unknown",
                          "first_native_polygon": int(first_polygon) if hit else None,
                          "first_object": owner.name if hit else None}
    native.guard_deadline(spec)
    return findings


def _depth(spec, obj, patch, anchor):
    """Measure the explicit two endpoints and center without extrapolating the skin between rays."""
    direction = native.unit(spec["visual"]["views"]["front"]["back"])
    tangent = native.unit(patch["geometry_axis"])
    if abs(tangent @ direction) > 1e-4:
        return chord_reading({"status": "unknown", "reason": "section_axis_unverified", "target_depth_mm": None})
    scene, graph = bpy.context.scene, bpy.context.evaluated_depsgraph_get()
    scale = spec["registration"]["units_m"] * 1000
    half = patch["geometry_halfspan_mm"]
    reach = float(spec["registration"]["visibility_ray"]["max_distance_world"])
    coordinates = []
    for step in (-half, 0., half):
        hit, point, normal, polygon, owner, _ = _first(scene, graph, anchor + tangent * (step / scale),
                                                       direction, reach)
        if (not hit or owner.original != obj or not 0 <= polygon < len(obj.data.polygons)
                or obj.data.polygons[polygon].material_index != patch["material_slot"]
                or np.asarray(normal) @ direction < .2
                or (step == 0. and polygon != patch["polygon"])):
            return chord_reading({"status": "unknown", "reason": "section_sample_first_skin_unverified",
                                  "samples": coordinates, "target_depth_mm": None})
        coordinates.append({"lateral_mm": step, "outward_mm": float((np.asarray(point) - anchor) @ direction * scale),
                            "source_polygon": int(polygon)})
    sag = .5 * (coordinates[0]["outward_mm"] + coordinates[2]["outward_mm"]) - coordinates[1]["outward_mm"]
    return chord_reading({"status": "measured", "center_recess_mm": sag, "samples": coordinates, "target_depth_mm": None,
                          "basis": "center relative to the endpoint chord, three real skin samples, continuous interval unverified"})


def _bounded_surface(spec, obj, data, loops, anchor):
    row_mask = np.isin(data["triangle_loops"], loops).any(axis=1)
    rows = np.flatnonzero(row_mask).tolist()
    snapshot = native.capture_contact()
    item = snapshot.get("meshes", {}).get(("object", obj.name_full))
    if item is None or not (np.array_equal(item["points"], data["points"])
                            and np.array_equal(item["triangles"], data["triangles"])
                            and np.array_equal(item["loops"], data["triangle_loops"])):
        return {"status": "unknown", "reason": "shading_surface_source_mismatch"}
    ray = spec["registration"]["visibility_ray"]
    units_m = spec["registration"]["units_m"]
    findings = {}
    for view in ("front", "target_angle"):
        outward = native.unit(spec["visual"]["views"][view]["back"])
        reach = float(ray["max_distance_world"])
        findings[view] = occlusion.check(snapshot, ("object", obj.name_full),
            np.zeros(len(data["points"]), dtype=bool), origin=(anchor + outward * reach).tolist(),
            direction=-outward, reach=reach * 2., tolerance=native.POSITION_TOLERANCE_M / units_m,
            metres=units_m, guard=lambda: native.guard_deadline(spec), prefilter=True, surface_rows=rows)
    status = "clear" if all(value["status"] == "clear" for value in findings.values()) else "unknown"
    return {"status": status, "source_triangle_rows": rows, "views": findings}


def _verify_registration(spec, host, patch, obj, data):
    region = spec["region_ref"]
    capture = native.ref_target(region, host, spec["capture_revision"])
    face = patch["triangle"]
    matrix = np.asarray(obj.matrix_world, dtype=np.float64)
    points = data["points"] @ matrix[:3, :3].T + matrix[:3, 3]
    native.require(capture["name"] == obj.name and obj.visible_get() and face < len(data["triangles"])
                   and data["triangles"][face].tolist() == patch["corners"]
                   and data["triangle_loops"][face].tolist() == patch["anchor_loops"]
                   and int(data["polygon_map"][face]) == patch["polygon"]
                   and data["corner_material"][patch["anchor_loops"]].tolist() == [patch["material_slot"]] * 3
                   and np.array_equal(data["triangles"], np.asarray(capture["faces"]))
                   and tuple(np.shape(capture["vertices"])) == points.shape
                   and np.max(np.abs(points * spec["registration"]["units_m"] - capture["vertices"]))
                   <= native.POSITION_TOLERANCE_M, "local_refine_shading_registration_or_native_mapping_unverified")
    return np.asarray(patch["barycentric"], dtype=float) @ points[patch["corners"]]


def _automatic(spec, store, obj, data):
    from .local_refine_corner_localize import discover

    scene = bpy.context.scene
    automatic = spec["eye_shading"]["automatic"]
    native.require(automatic["object_name"] == spec["registration"]["object_name"]
                   and automatic["frame"] == spec["registration"]["frame"]
                   and automatic["units_m"] == spec["registration"]["units_m"],
                   "local_refine_shading_automatic_subject_mismatch")
    context = native.fingerprint([data["state_sha256"],_snapshot_context(obj),native.frame_identity(scene),
                                   native.scene_manifest(scene),spec["registration"],spec["eye_shading"]])
    cached = store.get("automatic")
    if cached is None or cached[0] != context:
        result = discover(spec,obj,data)
        store["automatic"] = context,result
        return result
    return cached[1]


def _automatic_visual(spec, patch, anchor):
    from .local_refine_coarse_eye_native import Camera

    front = Camera(spec["eye_shading"]["automatic"]["cameras"]["front"])
    side = Camera(spec["eye_shading"]["automatic"]["cameras"]["oblique"])
    projected = side.origin(side.pixels(anchor))
    points = {"triangle":patch["triangle"],"polygon":patch["polygon"],"vertices":patch["corners"],
              "corner_loops":patch["anchor_loops"],"barycentric":patch["barycentric"]}
    closeup = {"center_triangle":patch["triangle"],"target":anchor.tolist(),"position":projected.tolist(),
               "scale":min(.025/spec["registration"]["units_m"],spec["visual"]["views"]["target_angle"]["scale"]*.55),
               "markers":[points],"outward":front.back.tolist()}
    return visual.validate({**spec["visual"],"closeup":closeup})


def _assess(spec, host, store, original):
    if store.get("active") is not None:
        native.require("region_ref" not in spec, "local_refine_shading_existing_draft_review_or_revert_first")
        return _read_active(spec, store["active"])
    store.pop("assessment", None)
    _frame(spec)
    native.require(native.file_hash(original) == spec["expected_input_sha256"], "local_refine_input_file_changed")
    automatic = "automatic" in spec["eye_shading"]
    if not automatic and "region_ref" not in spec:
        selection = []
        subject = spec["registration"]["object_name"]
        for patch in spec["eye_shading"]["patches"]:
            observe = {"session_id": spec["session_id"], "response_detail": "full", "include_image": False,
                       "query": {"mode": "source_region", "region": {"object": {"name": subject},
                                 "source_triangle_indices": [patch["triangle"]]},
                                 "reference": {"name": subject}, "requested_facts": ["surface_proximity"]}}
            selection.append({"tool": "human_eye_scene_observe", "arguments": observe,
                              "role": "shading_patch" if patch["permission"] else "protected_observation"})
        return _keep("registered_material_surface_observation_required", next_observations=selection)
    obj = bpy.context.scene.objects.get(spec["registration"]["object_name"])
    native.require(obj is not None and not obj.modifiers, "local_refine_shading_unqualified_current_skin")
    baseline = layer.snapshot(obj)
    if automatic:
        report, patches = _automatic(spec,store,obj,baseline)
        selection = spec.get("region_ref",{}).get("source_triangle_indices",[])
        if not selection:
            known = [row for row in report["nominations"] if row["source_triangle"] in patches]
            return {**_keep("bind_current_native_corner_evidence" if known else "no_safe_local_shading_proposal"),
                    "corner_evidence":report,"next_observations":[row["native_source_read"] for row in known],
                    "picture_request":_action(spec,"diagnose_visible_seam",pictures="overview")}
        patch = patches.get(selection[0]) if len(selection)==1 else None
        evidence = next((row for row in report["nominations"] if selection==[row["source_triangle"]]),None)
        if patch is None:
            return _keep("native_corner_evidence_does_not_authorize_this_scope",corner_evidence=evidence)
    else:
        selected = spec["region_ref"]["source_triangle_indices"]
        patch = next((row for row in spec["eye_shading"]["patches"] if selected == [row["triangle"]]), None)
        if patch is None:
            return _keep("choose_one_registered_skin_patch")
    anchor = _verify_registration(spec, host, patch, obj, baseline)
    visible = _anchor_views(spec, obj, anchor, patch["polygon"])
    common = {"source_triangle": patch["triangle"], "source_polygon": patch["polygon"],
              "pose_frame": spec["registration"]["frame"], "read_only": True, "writes": 0,
              "anchor_visibility": visible, "geometry_repaired": False, "material_slot": patch["material_slot"],
              "authorized_shading_corners": len(patch["permission"]["loops"]) if patch["permission"] else 0}
    if automatic:
        common["corner_evidence"] = evidence
    if not all(row["first_layer"] == "same_registered_skin" for row in visible.values()):
        return _keep("registered_skin_covered_or_unverified", **common,
                     shape=chord_reading({"status": "unknown", "target_depth_mm": None}),
                     shading={"status": "unknown"})
    shape = _depth(spec, obj, patch, anchor)
    ref, permission = patch["reference"], patch["permission"]
    directions = {} if ref is None else {row["loop"]: row["normal"] for row in ref["directions"]}
    if not directions or max(directions) >= len(baseline["normals"]):
        return _keep("same_skin_appearance_reference_missing", **common, shape=shape, shading={"status": "unknown"})
    current = baseline["normals"][list(directions)]
    assigned = np.asarray(list(directions.values()))
    assigned /= np.linalg.norm(assigned, axis=1)[:, None]
    angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(current, assigned), axis=1),
                                   np.einsum("ij,ij->i", current, assigned)))
    shading = {"status": "normal_difference_measured", "registered_directions": len(angles),
               "reference_kind": ref["kind"], "reference_id": ref["id"], "reference_source_sha256": ref["source_sha256"],
               "angular_error_median_deg": float(np.median(angles)), "angular_error_max_deg": float(angles.max()),
               "lighting_cause": "unknown_from_current_shape_and_direction_alone"}
    if permission is None:
        return _keep("protection_allows_observation_only", **common, shape=shape, shading=shading)
    if angles.max() <= .1:
        return _keep("registered_shading_already_matches_reference", **common, shape=shape, shading=shading)
    protection = spec["registration"]["hard_regions"]
    hard = sorted(set().union(*protection.values()))
    try:
        plans = {name: layer.plan(obj, patch["triangle"], directions, spec["registration"]["transition_vertices"], hard,
                                  [patch["material_slot"]], allowed_loops=permission["loops"], baseline=baseline, dose=dose)
                 for name, dose in AMOUNTS.items()}
    except ValueError as error:
        return _keep(str(error), **common, shape=shape, shading=shading)
    coverage = _bounded_surface(spec, obj, baseline, tuple(sorted({corner for plan in plans.values()
                                                                  for corner in plan["loops"]})), anchor)
    if coverage["status"] != "clear":
        return _keep("authorized_surface_not_visible_in_both_registered_views", **common, shape=shape,
                     shading=shading, surface_visibility=coverage)
    identity = _snapshot_context(obj)
    assessment = native.token("shading-assessment")
    store["assessment"] = {"ref": assessment, "patch": patch, "plans": plans, "baseline": baseline, "context": identity,
                           "obj": obj.name, "obj_uid": str(obj.session_uid), "anchor": anchor, "shape": shape,
                           "shading": shading, "visual": _automatic_visual(spec,patch,anchor) if automatic else spec["visual"]}
    return {"status": "assessed", **common, "shape": shape, "shading": shading, "assessment_ref": assessment,
            "base_sha256": identity[0]["state_sha256"],
            "surface_visibility": coverage, "safe_to_preview": True,
            "available_amounts": list(plans),
            "next_requests": {"try_shading": _action(spec, "preview_shading", assessment_ref=assessment,
                                                     reference_id=ref["id"])}}


def _capture_views(spec, obj, checked, directory, roles):
    identity, appearance, _ = checked
    directory.mkdir()
    return visual._owned_snapshot(visual.validate(spec["visual"]), bpy.context.scene, obj, identity["state_sha256"],
                                  appearance, directory, roles, spec["deadline_ns"],
                                  native_identity={"local_shading": identity})


def _current(spec, obj, checked, receipt, active):
    _frame(spec)
    native.require(receipt == _snapshot_context(obj) and str(obj.session_uid) == checked["obj_uid"],
                   "local_refine_shading_scene_or_draft_changed_reobserve_or_revert")
    baseline = layer.snapshot(obj)
    coverage = _bounded_surface(spec, obj, baseline, checked["plan"]["loops"], checked["anchor"])
    native.require(coverage["status"] == "clear", "local_refine_shading_current_surface_visibility_unverified")
    if active:
        proof = layer.verify(obj, checked["baseline"], checked["plan"], active=True)
        native.require(proof["status"] == "pass", "local_refine_shading_active_protection_unverified")
    return coverage


def _draft_actions(spec, ref):
    actions = {"look": _action(spec, "view_preview", preview_ref=ref, view_set="complete"),
               "look_close": _action(spec, "view_preview", preview_ref=ref, view_set="closeup"),
               "review": _action(spec, "review", preview_ref=ref),
               "revert": _action(spec, "revert", preview_ref=ref)}
    if "automatic" in spec["eye_shading"]:
        return {"look_for_decision": _action(spec, "view_preview", preview_ref=ref, view_set="decision"), **actions}
    return actions


def _decision_facts(draft, checks):
    source = draft["source"]
    chord = source["shape"]["chord_comparison"]
    return {"skin": {"object": source["obj"], "material_slot": source["patch"]["material_slot"],
                     "source_triangle": source["patch"]["triangle"]},
            "center_relative_to_observed_same_skin_endpoint_chord": chord["direction"],
            "center_magnitude_mm": chord["magnitude_mm"], "three_sample_coverage": chord["coverage"],
            "ideal_depth": "unknown", "center_geometry_changed": False,
            "selected_shading_corners": checks["changed_evaluated_inside"],
            "other_corners_exact": checks["unchanged_corners_outside"],
            "protected_encoding_and_evaluation_exact": checks["protected_encoding_and_evaluation_exact"],
            "geometry_and_original_keys_exact": checks["geometry_and_original_keys_exact"],
            "boundary_appearance": "Compare the actual pictures; preserved geometry does not establish visual continuity."}


def _angles_to_approved(data, rows):
    ids = [row["loop"] for row in rows]
    target = np.asarray([row["normal"] for row in rows], dtype=float)
    normal = data["normals"][ids].astype(float)
    angles = np.degrees(np.arctan2(np.linalg.norm(np.cross(normal, target), axis=1),
                                   np.einsum("ij,ij->i", normal, target)))
    return {"median_deg": float(np.median(angles)), "maximum_deg": float(angles.max()), "source_corners": len(ids)}


def _read_active(spec, draft):
    source = draft["source"]
    obj = bpy.context.scene.objects.get(source["obj"])
    native.require(obj is not None, "local_refine_shading_subject_unavailable")
    _current(spec, obj, source, draft["identity"], True)
    proof = layer.verify(obj, source["baseline"], source["plan"], active=True)
    return {"status": "current_shading_trial", "preview_ref": draft["ref"], "amount": draft["amount"],
            "source_triangle": source["patch"]["triangle"], "read_only": True, "writes": 0,
            "pose_frame": spec["registration"]["frame"], "geometry_repaired": False,
            "shape": source["shape"], "shading": {**source["shading"], "selected_preview": proof,
                "current_error_to_approved_reference": _angles_to_approved(
                    layer.snapshot(obj), source["patch"]["reference"]["directions"]),
                "preview_target_is_interpolated": draft["amount"] == "half"},
            "base_sha256": source["context"][0]["state_sha256"],
            "current_shading_sha256": draft["identity"][0]["state_sha256"],
            "next_requests": _draft_actions(spec, draft["ref"])}


def _preview(spec, store, original, root):
    checked = store.get("assessment")
    native.require(checked is not None and checked["ref"] == spec["assessment_ref"]
                   and checked["patch"]["reference"]["id"] == spec["reference_id"] and store.get("active") is None,
                   "local_refine_shading_assessment_expired_or_unauthorized")
    amount = spec.get("amount", "full")
    checked = {**checked, "plan": checked["plans"][amount]}
    spec = {**spec,"visual":checked["visual"]}
    obj = bpy.context.scene.objects.get(checked["obj"])
    native.require(obj is not None, "local_refine_shading_subject_unavailable")
    _current(spec, obj, checked, checked["context"], False)
    native.require(native.file_hash(original) == spec["expected_input_sha256"], "local_refine_input_file_changed")
    directory = visual._visual_root(root)
    roles = ("front", "target_angle", "portrait", "closeup")
    before, worker = _capture_views(spec, obj, checked["context"], directory / "before", roles)
    native.guard_deadline(spec)
    installed = layer.install(obj, checked["plan"])
    try:
        identity = _snapshot_context(obj)
        coverage = _current(spec, obj, checked, identity, True)
        proof = layer.verify(obj, checked["baseline"], checked["plan"], active=True)
        native.guard_deadline(spec)
    except BaseException:
        layer.remove(obj, installed.name)
        native.require(_snapshot_context(obj) == checked["context"], "local_refine_shading_rollback_unverified")
        raise
    ref = native.token("shading-preview")
    store["active"] = {"ref": ref, "source": checked, "layer": installed.name, "identity": identity, "root": directory,
                       "amount": amount, "checks": proof,
                       "review": None, "before": before, "before_worker": worker, "photos": {}}
    return {"status": "previewed", "preview_ref": ref, "layer": installed.name, "amount": amount, "shape": checked["shape"],
            "geometry_repaired": False, "checks": proof, "surface_visibility": coverage,
            "next_requests": _draft_actions(spec, ref)}


def _look(spec, obj, draft):
    spec = {**spec,"visual":draft["source"]["visual"]}
    config = spec["visual"]
    decision = spec["view_set"] == "decision"
    if decision:
        roles = tuple(dict.fromkeys(role for role, _ in DECISION_PICTURES))
        slots = DECISION_PICTURES
    else:
        roles = visual.VIEW_SETS[spec["view_set"]]
        slots = tuple((role, state) for role in roles for state in ("before", "preview"))
    initial = not draft["photos"]
    needed = tuple(role for role in roles if role not in draft["photos"])
    worker = None
    if needed:
        frames, worker = _capture_views(spec, obj, draft["identity"], draft["root"] / uuid4().hex, needed)
        draft["photos"].update(frames)
    images = []
    for role in roles:
        native.require(draft["before"][role]["camera"] == draft["photos"][role]["camera"],
                       "local_refine_shading_decision_camera_changed")
    before, current = draft["source"]["context"], draft["identity"]
    for role, state in slots:
        frames, identity = (draft["before"], before) if state == "before" else (draft["photos"], current)
        image = frames[role]
        native.require(all(image[key] == value for key, value in visual.image_pin(Path(image["path"])).items()),
                       "local_refine_shading_original_pixels_changed")
        images.append({**image, "view": role, "state": state, "role": f"{role}_{state}", "preview_ref": draft["ref"],
                       "evaluated_geometry_sha256": identity[0]["state_sha256"]})
    value = {"status": "preview_view", "preview_ref": draft["ref"], "scope_ref": draft["source"]["ref"],
            "view_set": spec["view_set"], "initial_view": initial, "images": images,
            "base_geometry_sha256": draft["source"]["context"][0]["state_sha256"],
            "evaluated_geometry_sha256": draft["identity"][0]["state_sha256"], "geometry_repaired": False,
            "shape_unchanged_by_shading": True, "shape": draft["source"]["shape"], "amount": draft["amount"],
            "preview_render_state_sha256": native.fingerprint(draft["identity"]),
            "side_guide": config.get("sides", {}), "render_process": worker}
    if decision:
        value["decision_evidence"] = _decision_facts(draft, draft["checks"])
    return value


def _commit(spec, store, obj, draft, root, original, path, receipt):
    native.require(draft["review"] is not None and spec["review_ref"] == draft["review"],
                   "local_refine_shading_review_for_exact_preview_required")
    shown = spec.get("shading_published")
    native.require(type(shown) is dict and shown["tag"] == [draft["ref"], native.fingerprint(draft["identity"])]
                   and {"target_angle", "closeup"} <= set(shown["views"]),
                   "local_refine_shading_reviewed_oblique_and_closeup_not_delivered")
    native.require(native.file_hash(original) == spec["expected_input_sha256"], "local_refine_input_file_changed")
    stage = root / ("." + uuid4().hex + ".blend")
    stage_receipt = stage.with_suffix(".json")
    identity = native.result_identity(spec)
    try:
        native.guard_deadline(spec)
        native.save_staged_blend(stage, original)
        selected = draft["identity"][0]
        baseline = draft["source"]["context"][0]
        result = {"status": "saved", "preview_ref": draft["ref"], "review_ref": draft["review"],
                  "operation_id": spec["operation_id"], "layer": draft["layer"], "object": obj.name,
                  "saved_host_pid": os.getpid(), "path": str(path), "saved_sha256": native.file_hash(stage),
                  "bytes": stage.stat().st_size, "reopen": "verification_pending",
                  "base_geometry_sha256": baseline["state_sha256"], "evaluated_geometry_sha256": selected["state_sha256"],
                  "shape_key_coordinate_sha256": selected["shape_key_sha256"], "native_setter_reapplied_on_commit": False,
                  "shading_delivery": {"baseline": baseline, "selected": selected, "mechanism": "authored_corner_rows",
                                       "amount": draft["amount"],
                                       "loops": list(draft["source"]["plan"]["loops"])},
                  "next_requests": {"verify_saved": _action(spec, "verify_delivery", operation_id=spec["operation_id"])}}
        with stage_receipt.open("x", encoding="utf-8") as stream:
            json.dump({"identity": identity, "result": result}, stream, allow_nan=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        native.guard_deadline(spec)
        os.link(stage, path)
        try:
            os.link(stage_receipt, receipt)
        except OSError:
            if path.samefile(stage):
                path.unlink()
            raise
        store["commits"][spec["operation_id"]] = (identity, result)
        store.update(active=None, assessment=None)
        return result
    finally:
        stage.unlink(missing_ok=True)
        stage_receipt.unlink(missing_ok=True)


def dispatch(spec, host):
    native.guard_deadline(spec)
    original, root = native.isolated_file(spec)
    storage = bpy.app.driver_namespace.setdefault("human_eye_shading_transaction_v1", {})
    store = storage.setdefault(spec["session_id"], {"commits": {}})
    op = spec["op"]
    if op == "diagnose_visible_seam" and "automatic" in spec["eye_shading"]:
        from .local_refine_visible_seam_native import dispatch as read_seam

        read = read_seam({**spec,"coarse_eye":spec["eye_shading"]["automatic"]})
        if not read["candidates"] and store.get("active") is None and not spec.get("pixel"):
            obj = bpy.context.scene.objects.get(spec["registration"]["object_name"])
            if obj is not None and not obj.modifiers:
                report,_ = _automatic(spec,store,obj,layer.snapshot(obj))
                read["native_corner_followup"] = [row for row in report["nominations"] if row["proposed_readonly_corners"]]
                read["assess_normal_directions"] = _action(spec,"assess_shading")
        return read
    if op == "assess_shading":
        return _assess(spec, host, store, original)
    if op == "preview_shading":
        return _preview(spec, store, original, root)
    if op == "commit":
        path, receipt, returned = native.prior_commit(store, spec, root)
        if returned is not None:
            return returned
    draft = store.get("active")
    native.require(draft is not None and spec.get("preview_ref") == draft["ref"], "local_refine_shading_preview_expired")
    checked = draft["source"]
    obj = bpy.context.scene.objects.get(checked["obj"])
    native.require(obj is not None and str(obj.session_uid) == checked["obj_uid"],
                   "local_refine_shading_subject_unavailable")
    if op == "revert":
        layer.remove(obj, draft["layer"])
        restored = _snapshot_context(obj) == checked["context"]
        store["active"] = None
        if not restored:
            store["assessment"] = None
        return {"status": "reverted", "preview_ref": draft["ref"], "exact_baseline_restored": restored,
                "external_reobserve_required": not restored, "geometry_repaired": False}
    coverage = _current(spec, obj, checked, draft["identity"], True)
    if op == "view_preview":
        return _look(spec, obj, draft)
    if op == "review":
        draft["review"] = native.token("shading-review")
        proof = layer.verify(obj, checked["baseline"], checked["plan"], active=True)
        value = {"status": "reviewed", "preview_ref": draft["ref"], "review_ref": draft["review"], "checks": proof,
                 "shape": checked["shape"], "geometry_repaired": False, "surface_visibility": coverage}
        if "automatic" in spec["eye_shading"]:
            actions = _draft_actions(spec, draft["ref"])
            published = spec.get("shading_published") or {}
            can_select = (published.get("tag") == [draft["ref"], native.fingerprint(draft["identity"])]
                          and published.get("decision_originals") is True)
            next_requests = {"look_for_decision": actions["look_for_decision"], "revert": actions["revert"]}
            if can_select and proof["status"] == "pass":
                next_requests["save_if_selected"] = _action(spec, "commit", preview_ref=draft["ref"],
                    review_ref=draft["review"], operation_id="shading-" + draft["ref"].split(":")[1],
                    delivery="save_copy_and_reopen")
            value.update(decision_evidence=_decision_facts(draft, proof), next_requests=next_requests)
        return value
    if op == "commit":
        return _commit(spec, store, obj, draft, root, original, path, receipt)
    raise ValueError("local_refine_shading_operation_invalid")
