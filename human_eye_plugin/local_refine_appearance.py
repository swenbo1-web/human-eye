"""Assess observed skin layers and apply one reversible, material-only restoration."""
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

import bpy
import numpy as np

from . import local_refine_appearance_edit as edit
from . import local_refine_appearance_surface as source
from . import local_refine_colour_render as colour_render
from . import local_refine_colour_selection as selection
from . import local_refine_colour_surround as surround
from . import local_refine_native as native
from . import local_refine_photo_estimate as estimate
from . import local_refine_photo_patch as patch
from . import local_refine_visual as visual
from .local_refine_appearance_surface import require


def action(spec, op, **args):
    return {"op": op, "session_id": spec["session_id"], **args}


def kept(reason, **facts):
    return {"status": "appearance_assessed", "classification": "unknown", "reason": reason,
            "geometry_edit_authorized": False, "colour_edit_authorized": False, "writes": 0, **facts}


def environment(spec, original):
    data = spec["skin_appearance"]
    scene = bpy.context.scene
    require([scene.frame_current, scene.frame_subframe] == data["frame"]
            and scene.unit_settings.scale_length == data["units_m"]
            and native.file_hash(original) == spec["expected_input_sha256"], "registered_file_or_pose_changed")
    subject = scene.objects.get(data["object_name"])
    require(subject is not None and subject.type == "MESH" and subject.visible_get() and not subject.hide_render
            and not subject.modifiers and subject.data.users == 1
            and 0 <= data["material_slot"] < len(subject.material_slots), "registered_visible_skin_unavailable")
    return subject, scene


def snapshot(spec, obj):
    current = source.surface(obj, spec["skin_appearance"]["uv_map"])
    scene = bpy.context.scene
    _, appearance, _ = visual.context(scene, obj, current["geometry_sha"])
    blockers = native.capture_contact()
    require(not blockers.get("issues") and not blockers.get("local_refine_capture_unknown"), "scene_surface_coverage_unverified")
    selection.verify_render_membership(scene, blockers)
    others = [[str(name), source.shading._stamp(row["points"], row["triangles"], row["loops"])]
              for name, row in sorted(blockers["meshes"].items())]
    return current, native.fingerprint([current["protected"], current["shape_keys"], current["geometry_sha"],
                                        appearance, source.light_state(scene), colour_render.render_identity(scene),
                                        others, native.scene_manifest(scene)])


def photos(spec):
    items = {}
    for name, row in spec["skin_appearance"]["photos"].items():
        pin = row["file"]
        image = visual.image_pin(source.source_file(pin))
        require(image["sha256"] == pin["sha256"] and [image["width"], image["height"]] == row["camera"]["full_resolution"],
                "photo_resolution_or_binding_changed")
        picture_ref = native.fingerprint([spec["session_id"], spec["expected_input_sha256"], name, row])
        items[name] = {**image, "camera": row["camera"], "role": name, "state": "current",
                       "picture_ref": "appearance-photo:" + picture_ref}
    return items


def _box_samples(spec, scene, obj, current, by_view, main):
    box = spec["box"]
    low, high = np.array([box["x1"], box["y1"]]), np.array([box["x2"], box["y2"]])
    require(np.all(high <= by_view[main].size) and np.all(high - low <= by_view[main].size * .55),
            "selection_outside_photo_or_too_large")
    graph, slot = bpy.context.evaluated_depsgraph_get(), spec["skin_appearance"]["material_slot"]
    vectors = [(0.5, 0.5), (0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)]
    readings = []
    other = "oblique" if main == "front" else "front"
    for mix in vectors:
        xy = low + (high - low) * mix
        row = source.at_pixel(scene, graph, by_view[main], xy, obj, current, slot)
        test = None
        if row["status"] == "registered_skin":
            xy_other = by_view[other].pixels(row["position_world"])
            if np.all((xy_other >= 0) & (xy_other < by_view[other].size)):
                test = source.at_pixel(scene, graph, by_view[other], xy_other, obj, current, slot)
                if test["status"] == "registered_skin":
                    same = (row["source_polygon"] == test["source_polygon"]
                            and np.linalg.norm(np.subtract(row["position_world"], test["position_world"]))
                            <= native.POSITION_TOLERANCE_M / spec["skin_appearance"]["units_m"])
                    if not same:
                        test["status"] = "first_material_point_differs"
        readings.append({"picture_pixel": xy.tolist(), "source": row, "alternate": test})
    return readings, low, high


def _registered_archive(data, active):
    ref = data["reference"]
    archive = source.read_state(ref["native"], active)
    require(all(np.array_equal(active[key], archive[key]) for key in ("faces", "uv", "world", "materials")),
            "reference_not_same_ordered_material_surface")
    return archive


def _layer_readings(config, current, archive, scope, summary, active_rgba, clean_rgba, samples, spec):
    faces = sorted(set(scope) | {row["source"]["source_polygon"] for row in samples
                                if row["source"]["status"] == "registered_skin"
                                and row["alternate"] is not None
                                and row["alternate"]["status"] == "registered_skin"})
    assessed, _ = source.texels_for_owners(spec, current, faces, active_rgba, clean_rgba)
    height, width = assessed.shape
    for row in samples:
        a = row["source"]
        if a["status"] == "registered_skin" and row["alternate"] and row["alternate"]["status"] == "registered_skin":
            if current["texel_interpolation"] == "Linear":
                for point in (a, row["alternate"]):
                    taps = selection.footprint.linear_taps(point["uv"], width, height)
                    point["linear_taps"] = [
                        {"texel_top_left": [x, height-1-y], "weight": weight,
                         "current_srgb": active_rgba[y, x, :3].tolist(),
                         "reference_srgb": clean_rgba[y, x, :3].tolist()} for (y, x), weight in taps.items()]
                continue
            x, y = np.floor(np.array(a["uv"]) * [width, height]).astype(int)
            if 0 <= x < width and 0 <= y < height:
                a["texel_top_left"] = [int(x), int(height - 1 - y)]
                a["current_srgb"] = active_rgba[y, x, :3].tolist()
                a["reference_srgb"] = clean_rgba[y, x, :3].tolist()
    vertex_rows = np.unique(current["faces"][faces])
    loop_rows = np.unique(current["loops"][faces])
    displacement_mm = np.linalg.norm(current["points"][vertex_rows] - archive["points"][vertex_rows], axis=1)
    displacement_mm *= config["units_m"] * 1000
    left, right = current["normals"][loop_rows].astype(float), archive["normals"][loop_rows].astype(float)
    angle_deg = np.degrees(np.arctan2(np.linalg.norm(np.cross(left, right), axis=1),
                                      np.einsum("ij,ij->i", left, right)))
    colour_changed = bool(assessed.any() or summary["associated_texels"])
    geometry_changed = not np.array_equal(current["points"], archive["points"])
    lights_changed = not np.array_equal(current["lighting"], archive["lighting"])
    normal_changed = angle_deg.max(initial=0.) > .1
    layers = {
        "base_colour": {"status": "changed" if colour_changed else "no_measured_difference",
                       "atlas_differing_texels": summary["atlas_differing_texels"],
                       "available_face_texels_differing": int(assessed.sum()),
                       "proposed_texels": summary["proposed_texels"],
                       "remaining_unassigned_texels": summary["unchanged_atlas_difference_texels"],
                       "basis": ("active named UV, direct sRGB base-colour Map, bilinear CLIP footprint"
                                 if current["texel_interpolation"] == "Linear" else
                                 "active named UV, direct sRGB base-colour Map, nearest CLIP footprint")},
        "geometry": {"status": "changed" if geometry_changed else "same_ordered_positions",
                     "measured_selected_vertices": len(vertex_rows), "max_local_mm": float(displacement_mm.max(initial=0.))},
        "corner_normals": {"status": "also_changed_geometry_contributes" if normal_changed and geometry_changed
                           else "changed" if normal_changed else "no_measured_difference",
                           "measured_selected_corners": len(loop_rows), "max_degree": float(angle_deg.max(initial=0.))},
        "lighting": {"status": "registered_light_inputs_changed" if lights_changed else "same_sampled_light_inputs",
                     "basis": "registered lamp placement, visibility, energy, colour and world colour"},
    }
    changes = [name for name, changed_layer in (("base_colour", colour_changed), ("geometry", geometry_changed),
                                                ("corner_normals", normal_changed and not geometry_changed),
                                                ("lighting", lights_changed)) if changed_layer]
    return (changes[0] if len(changes) == 1 else "multiple_layers" if changes else "no_measured_difference", layers)


def _selection_binding(spec):
    return [spec["picture_ref"], spec["box"]]


def _latch_strict(spec, store, items):
    if spec.get("preserve_outside_photo_pixels") is True and store.get("strict") is None:
        photo = next((row for row in items.values() if row["picture_ref"] == spec["picture_ref"]), None)
        box = spec["box"]
        require(photo and 0 <= box["x1"] < box["x2"] <= photo["width"]
                and 0 <= box["y1"] < box["y2"] <= photo["height"], "strict_photo_binding_unverified")
        store["strict"] = _selection_binding(spec)
        store["assessment"] = None
        if store.get("active"):
            store["active"]["review"] = None
    return store.get("strict")


def _forecast_state(result, measured, items, state, rows=None):
    measured = measured if type(measured) is dict else {"status": "unknown", "reason": measured}
    if rows is None:
        rows = surround.pinned_originals(items)
    result["surround_reference"] = measured
    result["_surround_images"] = rows
    result["surround_image_binding"] = native.fingerprint([state, result.get("selection"), measured.get("reference"),
                                                          [(row["role"], row["sha256"]) for row in rows]])
    return result


def _offer_choices(spec, result, token, measured, options):
    main = token["main_view"]
    outside = measured["views"][main]["regions"]["outside_box"]
    result["protection_choice"] = {
        "selected": None, "trial_started": False, "source": "isolated_render_only",
        "decision": "Use the user's intent after inspecting both effects. Stop if uncertain. "
                    "Only an explicit eligible preview request can start the one live trial.",
        "conditions": options,
        "material_and_improvement": "Preserve surrounding materials and geometry. Accept only a measured "
                                    "improvement with no channel farther from the reference in either view.",
        "exact_photo": "Lock the current selection. Any off-box change under original lighting blocks a trial.",
        "material": measured["material"], "unverified_texels_kept": token["footprint"]["unknown_texels"],
        "original_lighting_outside_box": outside,
        "both_whole_views": {key: row["regions"]["whole"] for key, row in measured["views"].items()},
        "bounds": "Read-only assessment. These counts establish neither the user's permission nor the cause "
                  "of every light change. Only the two measured cameras are covered."}
    if "assessment_ref" not in result:
        return
    args = dict(assessment_ref=result["assessment_ref"], reference_id=token["reference"])
    choices = {"check_strict": action(spec, "preview_skin_colour", protection="exact_photo", **args)}
    if options["material_and_improvement"]["met"]:
        choices["try_colour"] = action(spec, "preview_skin_colour", protection="material_and_improvement", **args)
    result.update(next_requests=choices, reason="choose_colour_protection_after_measurement",
                  colour_edit_authorized=False)


def assess(spec, store, original, root):
    active = store.get("active")
    predict = bool(spec.get("compare_surround_reference"))
    if active:
        if spec.get("preserve_outside_photo_pixels") is True:
            obj, _ = environment(spec, original)
            check_fresh(spec, obj, active["identity"])
            items = photos(spec)
            _latch_strict(spec, store, items)
        return kept("review_or_revert_current_draft", active_preview_ref=active["ref"],
                    strict_photo_constraint=bool(store.get("strict")))
    store["assessment"] = None
    config = spec["skin_appearance"]
    obj, scene = environment(spec, original)
    current, state = snapshot(spec, obj)
    material = obj.material_slots[config["material_slot"]].material
    _, texture, _ = source.route(material, config["uv_map"])
    current["texel_interpolation"] = texture.interpolation
    require(source.exact_source(current, source.read_state(config["current_native"], current)),
            "live_surface_no_longer_matches_registered_photo")
    old_sha = source.packed_sha(texture.image)
    require(old_sha == config["current_texture_sha256"], "active_texture_no_longer_matches_registered_photo")
    items = photos(spec)
    ref = config["reference"]
    photographic = ref is not None and "photos" in ref
    history = []
    reference_info = None
    if photographic:
        history, match = estimate.validate(spec)
        reference_info = {"id": ref["id"], "kind": "registered_photo_pair",
                          "registration_sha256": ref["registration"]["sha256"],
                          "registered_for_restoration": ref["trusted_for_restoration"],
                          "restoration_requested": ref["restoration_requested"], "matching_context": match,
                          "evidence": "Estimated colour correction only. No historical texture. "
                                      "A difference may be intentional. Compare both views before deciding."}
    elif ref:
        reference_info = {"id": ref["id"], "source_blend_sha256": ref["owner_blend_sha256"],
                          "registered_for_restoration": ref["trusted_for_restoration"]}
    require(store.get("gallery_identity", state) == state, "live_state_no_longer_matches_issued_photo")
    if "picture_ref" not in spec:
        store["gallery_identity"] = state
        return {"status": "appearance_gallery", "read_only": True, "writes": 0,
                "texel_interpolation": texture.interpolation,
                "next_assessment": "Select one of these original pictures, a box and a registered reference. "
                                   "Set compare_surround_reference=true, omitting protection fields to compare "
                                   "material preservation and exact photo preservation before any choice.",
                "strict_photo_constraint": bool(store.get("strict")),
                "scope": {"filesystem_sandbox": "not_visible_to_this_service",
                          "blender_session": "registered_private_editor",
                          "trial_unused": not store["attempted"],
                          "editing_requires": "eligible registered footprint, user permission and a separate preview request",
                          "caller_action_policy": "checked separately by the client, not established by this read"},
                "photos": {role: {k: row[k] for k in ("picture_ref", "sha256", "width", "height")}
                           for role, row in items.items()},
                "reference": reference_info,
                "editable_region_registered": bool(config["writable_polygons"]),
                "_appearance_images": [*items.values(), *history], "image_binding": state}
    main = next((key for key, row in items.items() if row["picture_ref"] == spec["picture_ref"]), None)
    require(main is not None and store.get("gallery_identity") == state, "unknown_or_stale_picture_reference")
    strict = _latch_strict(spec, store, items)
    if strict and strict != _selection_binding(spec):
        result = kept("strict_photo_selection_remains_bound", strict_photo_constraint=True)
        return _forecast_state(result, result["reason"], items, state) if predict else result
    by_view = source.cameras(config)
    samples, low, high = _box_samples(spec, scene, obj, current, by_view, main)
    cover = sum(row["source"]["status"] == "registered_skin" and row["alternate"] is not None
                and row["alternate"]["status"] == "registered_skin" for row in samples)
    common = {"read_only": True, "trial_unused": not store["attempted"],
              "selection": {"picture_ref": spec["picture_ref"], "photo_sha256": items[main]["sha256"],
                            "box": spec["box"], "native_probe_samples": samples},
              "coverage": {"paired": cover, "attempted": len(samples)},
              "identity": {"object": obj.name, "material_slot": config["material_slot"], "uv_map": config["uv_map"],
                           "texel_interpolation": texture.interpolation,
                           "current_texture_sha256": old_sha, "frame": config["frame"]},
              "interpretation": "Observed changes relative to this reference. A spot or makeup can be intentional.",
              "strict_photo_constraint": bool(strict)}
    if not (samples[0]["source"]["status"] == "registered_skin" and samples[0]["alternate"]
            and samples[0]["alternate"]["status"] == "registered_skin"):
        result = kept("selected_point_first_same_skin_not_proven_in_both_views", **common)
        return _forecast_state(result, result["reason"], items, state) if predict else result
    if ref is None or spec.get("reference_id") != ref["id"]:
        result = kept("trusted_reference_not_selected_or_available", **common)
        return _forecast_state(result, result["reason"], items, state) if predict else result
    try:
        archive = _registered_archive(config, current)
    except ValueError as exc:
        result = kept(str(exc), **common)
        return _forecast_state(result, result["reason"], items, state) if predict else result
    decode_start = perf_counter_ns()
    before = source.pixels(texture.image)
    if photographic:
        common.update(reference=reference_info, interpretation=reference_info["evidence"])
        different = [k for k, v in archive.items() if not np.array_equal(v, current[k])]
        common["different_fields"] = different
        if not all(match.values()) or different:
            result = kept("photo_context_or_native_layers_differ", **common)
            return _forecast_state(result, result["reason"], items, state) if predict else result
        if not ref["trusted_for_restoration"] or not ref["restoration_requested"]:
            result = kept("no_trusted_photo_or_explicit_restoration_intent", **common)
            return _forecast_state(result, result["reason"], items, state) if predict else result
        if not predict:
            return kept("photo_estimate_requires_same_light_comparison",
                        next_requests={"measure": action(spec, "assess_skin_appearance", picture_ref=spec["picture_ref"],
                                                        reference_id=ref["id"], box=spec["box"],
                                                        compare_surround_reference=True)}, **common)
        mask, data, estimation = estimate.infer(spec, current, obj, scene, by_view, main, before, items)
        clean = before
    else:
        clean = source.archived_pixels(ref["texture"])
    decode_ns = perf_counter_ns() - decode_start
    require(before.shape == clean.shape and (before[:, :, 3] == 255).all() and (clean[:, :, 3] == 255).all(),
            "texture_alignment_or_opaque_decoding_unverified")
    changed, owners, footprint = selection.select(spec, scene, obj, current, by_view, main, low, high, before, clean,
                                                 envelope=mask if photographic else None)
    if photographic and footprint["coverage_complete"] and owners:
        clean, changed, owners = patch.apply(current, before, data, footprint, lambda: native.guard_deadline(spec))
    if "dense_scan" in footprint:
        footprint["dense_scan"].update(atlas_decode_ns=decode_ns, atlas_dimensions=list(before.shape[1::-1]),
                                        decoded_bytes_per_atlas=before.nbytes)
    if photographic:
        classification = "base_colour_estimate" if estimation["consistent_centres"] else "no_concordant_photo_signal"
        layers = {"base_colour": {"status": classification, "true_texture_error": "unknown"},
                  "geometry": {"status": "same_ordered_positions"}, "corner_normals": {"status": "identical"},
                  "lighting": {"status": "same_registered_lighting"}}
        footprint["estimated_changes"] = footprint.pop("atlas_differing_texels")
        footprint["estimates_not_applied"] = footprint.pop("unchanged_atlas_difference_texels")
        result = {**kept("no_qualified_colour_edit", **common), "classification": classification,
                  "layers": layers, "photo_estimate": estimation}
    else:
        classification, layers = _layer_readings(config, current, archive, owners, footprint, before, clean, samples, spec)
        result = {**kept("no_qualified_colour_edit", **common), "classification": classification, "layers": layers,
                  "reference": {"id": ref["id"], "texture_sha256": ref["texture"]["sha256"],
                                "source_blend_sha256": ref["owner_blend_sha256"], "same_ordered_surface": True}}
    result["footprint"] = footprint
    if not footprint["coverage_complete"]:
        reason = "selected_texel_footprint_coverage_unknown"
    elif classification not in ("base_colour", "base_colour_estimate") or not ref["trusted_for_restoration"]:
        reason = "no_qualified_colour_edit"
    elif not owners:
        reason = "no_whole_visible_authorized_texel_inside_selection"
    else:
        reason = None
    if reason:
        result["reason"] = reason
        return _forecast_state(result, reason, items, state) if predict else result
    after = before.copy()
    after[changed] = clean[changed]
    token = {"obj_uid": str(obj.session_uid), "state": state, "before": before, "after": after,
             "texel_interpolation": texture.interpolation,
             "faces": owners, "original_tex": texture.image.name, "reference": ref["id"],
             "texel_count": int(changed.sum()), "geometry": current["protected"], "keys": current["shape_keys"],
             "materials": current["materials"].copy(), "footprint": footprint, "main_view": main,
             "box": spec["box"], "selection_binding": _selection_binding(spec), "strict_photo_constraint": bool(strict)}
    scope = native.fingerprint([state, token["selection_binding"], ref, footprint["proposed"]])
    decisions = store.setdefault("surround_decisions", {})
    if predict and not strict:
        store["choice_required"] = True
    prior = decisions.get(scope)
    if not predict and prior:
        # An old client may tighten the photo constraint after an ordinary
        # forecast without asking to render it again. Apply the known result.
        stop = prior.get("unknown") or prior["reason"] or (prior["strict_reason"] if strict else None)
        if stop:
            return {**result, "reason": stop}
        token["expected_candidate_rgb_sha256"] = prior["candidate"]
    if not predict and store.get("choice_required") and not strict:
        return {**result, "reason": "neutral_comparison_requires_explicit_protection_and_current_ticket"}
    if len(decisions) >= 128 and scope not in decisions:
        return {**result, "reason": "colour_surround_decision_scope_limit"}
    if predict:
        cached = store.get("surround_cache")
        credit = store["attempted"]
        prior_rows = []
        if cached and scope == cached[0]:
            require(cached[2] == native.fingerprint([spec["session_id"], scope, cached[1]]),
                    "cached_forecast_evidence_changed")
            measured, rows = surround.repeat(spec, token, items, cached[1])
            if photographic and "uniform_half" in measured:
                replay = dict(measured["uniform_half"])
                require(patch.halve(token, replay, data) and replay == measured["uniform_half"],
                        "photo_cached_uniform_step_unverified")
        else:
            folder = visual._visual_root(root)
            capture = {} if photographic else None
            measured, rows = surround.predict(spec, obj, scene, current, token, items, folder, capture=capture)
            if photographic and measured["status"] == "measured":
                from . import local_refine_photo_direction
                result["photo_direction_research"] = local_refine_photo_direction.observe(
                    spec, scene, obj, current, by_view, token, data, capture, measured, folder)
            del capture
            if photographic and (initial := patch.halving_evidence(measured)):
                initial["initial_binding"] = measured["response_binding"]
                if patch.halve(token, initial, data):
                    native.guard_deadline(spec)
                    check_fresh(spec, obj, state)
                    prior_rows = rows
                    measured, rows = surround.predict(spec, obj, scene, current, token, items, visual._visual_root(root))
                    measured["uniform_half"] = initial
                elif initial.get("stop"):
                    measured["retest_refusal"] = initial
        require(store["attempted"] == credit and not store.get("active") and snapshot(spec, obj)[1] == state
                and native.file_hash(original) == spec["expected_input_sha256"], "colour_surround_live_state_changed")
        if measured["status"] == "measured" and not measured["cache_hit"]:
            evidence = (measured, rows, prior_rows)
            store["surround_cache"] = (scope, evidence, native.fingerprint([spec["session_id"], scope, evidence]))
        _forecast_state(result, measured, items, state, rows)
        if measured["status"] != "measured":
            # A failed recheck cannot make a new trial available by omitting
            # the option. A fresh measurement must still match the last proof.
            decisions[scope] = {**(prior or {"measured": False}), "unknown": measured["reason"] or "surround_evidence_unavailable"}
            if cached and scope == cached[0]:
                store.pop("surround_cache", None)
            return {**result, "reason": measured["reason"]}
        strict_reason = surround.strict_result(measured, main)
        options = surround.protection_options(measured, main)
        reason = strict_reason if strict else None
        if photographic and not options["material_and_improvement"]["met"]:
            reason = reason or options["material_and_improvement"]["reason"]
        if any(view["regions"]["whole"]["previously_equal_now_different"] for view in measured["views"].values()):
            reason = reason or "surround_previously_reference_equal_pixels_worsened"
        candidate = {view: reply["rgb_sha256"]["candidate"] for view, reply in measured["views"].items()}
        if prior and prior["measured"] and prior["candidate"] != candidate:
            reason = "surround_forecast_not_reproducible_for_same_scope"
        elif prior and prior["measured"] and prior["reason"]:
            reason = prior["reason"]
        decisions[scope] = {"reason": reason, "strict_reason": strict_reason, "candidate": candidate, "measured": True}
        if reason:
            if not strict:
                _offer_choices(spec, result, token, measured, options)
            return {**result, "reason": reason}
        token["expected_candidate_rgb_sha256"] = candidate
        if not strict:
            token["protection_options"] = options
    if store["attempted"]:
        return {**result, "reason": "colour_trial_credit_already_used"}
    key = native.token("appearance-assessment")
    result.update(reason="same_source_colour_restoration_available", colour_edit_authorized=True,
                  assessment_ref=key, next_requests={"try_colour": action(spec, "preview_skin_colour",
                                                                           assessment_ref=key, reference_id=ref["id"])})
    if "protection_options" in token:
        _offer_choices(spec, result, token, measured, options)
    store["assessment"] = {**token, "ref": key}
    return result


def check_fresh(spec, obj, expected):
    current, state = snapshot(spec, obj)
    require(state == expected, "live_state_changed_reobserve_or_revert")
    photos(spec)
    ref = spec["skin_appearance"]["reference"]
    if "photos" in ref:
        estimate.validate(spec)
    else:
        for pin in (ref["texture"], ref["native"]):
            source.source_file(pin)
    return current


def render(spec, obj, folder):
    native.guard_deadline(spec)
    current = source.surface(obj, spec["skin_appearance"]["uv_map"])
    _, appearance, _ = visual.context(bpy.context.scene, obj, current["geometry_sha"])
    folder.mkdir(exist_ok=False)
    config = colour_render.settings(spec["visual"], spec["skin_appearance"]["photos"])
    return visual._owned_snapshot(config, bpy.context.scene, obj, current["geometry_sha"], appearance, folder,
                                  tuple(colour_render.VIEWS), spec["deadline_ns"])


def preview(spec, store, obj, root):
    token = store["assessment"]
    require(token and token["ref"] == spec["assessment_ref"] and spec["reference_id"] == token["reference"]
            and not store["active"] and not store["attempted"] and str(obj.session_uid) == token["obj_uid"],
            "assessment_expired_or_not_authorized")
    strict = store.get("strict")
    require(strict is None or token["selection_binding"] == strict and token["strict_photo_constraint"],
            "strict_photo_assessment_rebind_required")
    check_fresh(spec, obj, token["state"])
    registration = spec["skin_appearance"]
    original = obj.material_slots[registration["material_slot"]].material
    _, current_texture, _ = source.route(original, registration["uv_map"])
    require(current_texture.interpolation == token["texel_interpolation"], "trial_sampler_changed")
    policy = spec.get("protection")
    options = token.get("protection_options")
    if options is not None:
        require(policy in options, "explicit_protection_choice_required")
        if policy == "exact_photo":
            store["strict"] = token["selection_binding"]
            token["strict_photo_constraint"] = True
        selected = options[policy]
        if selected["met"] is not True:
            store["assessment"] = None
            return {"status": "colour_preview_refused", "reason": selected["reason"],
                    "protection": policy, "strict_photo_constraint": bool(store.get("strict")),
                    "trial_unused": True, "writes": 0, "temporary_live_colour_write": False,
                    "persistent_scene_writes": 0}
    else:
        require(policy is None, "explicit_choice_requires_current_comparison")
    folder = visual._visual_root(root)
    before, before_worker = render(spec, obj, folder / "before")
    check_fresh(spec, obj, token["state"])
    store["attempted"] = True
    bound = edit.install(spec["skin_appearance"], obj, token, folder)
    after = measure = after_worker = failure = None
    try:
        current, identity = snapshot(spec, obj)
        edit.check_installed(obj, token, bound, current)
        if token["strict_photo_constraint"] or options is not None:
            after, after_worker = render(spec, obj, folder / "strict-after")
            check_fresh(spec, obj, identity)
            measure = colour_render.compare(spec, token, before, after)
            failure = _draft_gate(store, {"source": token, "rendered_fit": measure})
        native.guard_deadline(spec)
    except BaseException:
        edit.remove(obj, bound)
        require(snapshot(spec, obj)[1] == token["state"], "preview_failed_and_rollback_unverified")
        raise
    if failure:
        edit.remove(obj, bound)
        require(snapshot(spec, obj)[1] == token["state"], "strict_photo_trial_rollback_unverified")
        return {"status": "colour_preview_refused", "reason": failure, "writes": 0,
                "temporary_live_colour_write": True, "temporary_colour_layer_restored_exactly": True,
                "persistent_scene_writes": 0, "rendered_fit": measure,
                "trial_texels": token["texel_count"], "before_render_process": before_worker,
                "after_render_process": after_worker}
    ref = native.token("colour-preview")
    store["active"] = {"ref": ref, "bound": bound, "source": token, "identity": identity, "root": folder,
                       "before": before, "after": after, "rendered_fit": measure, "review": None}
    return {"status": "previewed", "preview_ref": ref, "protection": policy, "rendered_fit": measure,
            "texel_interpolation": bound["texel_interpolation"],
            "changed_texels": token["texel_count"], "skin_polygons": token["faces"],
            **({"estimated_adjustments": token["footprint"]["proposed"],
                "original_texture": "unknown", "estimates_not_applied": token["footprint"]["estimates_not_applied"]}
               if "photos" in registration["reference"] else
               {"actually_restored": token["footprint"]["proposed"],
                "atlas_difference_texels_preserved": token["footprint"]["unchanged_atlas_difference_texels"]}),
            "geometry_and_corner_normals_preserved": True, "before_render_process": before_worker,
            "next_requests": {"look": action(spec, "view_preview", preview_ref=ref, view_set="decision"),
                              "revert": action(spec, "revert", preview_ref=ref)}}


def _draft_gate(store, draft):
    strict, observed = store.get("strict"), draft["rendered_fit"]
    expected = draft["source"].get("expected_candidate_rgb_sha256")
    if (strict or expected) and observed is not None:
        if any(row["registered_same_state_difference"]["different_pixels"] for row in observed["views"].values()):
            return "original_light_baseline_pixels_not_reproduced"
    if strict is not None:
        if draft["source"]["selection_binding"] != strict:
            return "strict_photo_selection_remains_bound"
        if observed is None:
            return "strict_current_draft_has_not_been_measured"
        if observed["views"][draft["source"]["main_view"]]["outside_box"]["different_pixels"]:
            return "original_light_pixels_changed_outside_box"
    if expected and (observed is None or expected != {
            view: row["candidate_rgb_sha256"] for view, row in observed["views"].items()}):
        return "actual_draft_does_not_reproduce_surround_forecast"
    return None


def view(spec, obj, draft, store):
    worker = None
    if draft["after"] is None:
        draft["after"], worker = render(spec, obj, draft["root"] / uuid4().hex)
    if draft["rendered_fit"] is None:
        draft["rendered_fit"] = colour_render.compare(spec, draft["source"], draft["before"], draft["after"])
    rows = []
    for view_name in colour_render.VIEWS:
        require(draft["before"][view_name]["camera"] == draft["after"][view_name]["camera"],
                "preview_camera_identity_changed")
        for role, frames in (("before", draft["before"]), ("preview", draft["after"])):
            rows.append({**frames[view_name], "role": f"{view_name}_{role}", "state": role})
    stop = _draft_gate(store, draft)
    decisions = {"revert": action(spec, "revert", preview_ref=draft["ref"])}
    if stop is None:
        decisions["review"] = action(spec, "review", preview_ref=draft["ref"])
    return {"status": "preview_view", "view_set": "decision", "preview_ref": draft["ref"],
            "preview_render_state_sha256": draft["identity"], "image_binding": draft["identity"],
            "changed_texels": draft["source"]["texel_count"], "rendered_fit": draft["rendered_fit"],
            "_appearance_images": rows, "render_process": worker,
            "retention_blocked": stop, "next_requests": decisions}


def dispatch(spec, _host):
    native.guard_deadline(spec)
    original, root = native.isolated_file(spec)
    now = perf_counter_ns()
    storage = bpy.app.driver_namespace.setdefault("human_eye_skin_appearance_v1", {})
    store = storage.setdefault(spec["session_id"], {"commits": {}, "active": None, "assessment": None, "attempted": False})
    op = spec["op"]
    if op == "commit":
        path, receipt, result = native.prior_commit(store, spec, root)
        if result is not None:
            return result
    if op == "assess_skin_appearance":
        try:
            result = assess(spec, store, original, root)
        except (ValueError, OSError) as exc:
            result = kept(str(exc))
        return {**result, "native_wall_ns": perf_counter_ns() - now}
    obj, _ = environment(spec, original)
    if op == "preview_skin_colour":
        return preview(spec, store, obj, root)
    draft = store["active"]
    require(draft and draft["ref"] == spec.get("preview_ref")
            and str(obj.session_uid) == draft["source"]["obj_uid"], "preview_expired")
    if op == "revert":
        edit.remove(obj, draft["bound"])
        exact = snapshot(spec, obj)[1] == draft["source"]["state"]
        store.update(active=None, assessment=None)
        return {"status": "reverted", "preview_ref": draft["ref"], "exact_baseline_restored": exact,
                "requires_reobserve": not exact, "existing_external_edits_preserved": True}
    current = check_fresh(spec, obj, draft["identity"])
    edit.check_installed(obj, draft["source"], draft["bound"], current)
    if op == "view_preview":
        return view(spec, obj, draft, store)
    stop = _draft_gate(store, draft)
    if stop is not None:
        require(False, stop)
    published = spec.get("appearance_published")
    require(published == [draft["ref"], draft["identity"]], "same_draft_original_photos_not_delivered")
    if op == "review":
        draft["review"] = native.token("colour-review")
        return {"status": "reviewed", "preview_ref": draft["ref"], "review_ref": draft["review"],
                "changed_texels": draft["source"]["texel_count"], "geometry_and_corner_normals_preserved": True,
                "next_requests": {
                    "save": action(spec, "commit", preview_ref=draft["ref"], review_ref=draft["review"],
                                   operation_id="colour-" + sha256(draft["ref"].encode()).hexdigest()[:24],
                                   delivery="save_copy_and_reopen"),
                    "revert": action(spec, "revert", preview_ref=draft["ref"])}}
    require(draft["review"] is not None and spec["review_ref"] == draft["review"], "exact_review_receipt_required")
    return edit.commit(spec, store, obj, draft, current, root, original, path, receipt)
