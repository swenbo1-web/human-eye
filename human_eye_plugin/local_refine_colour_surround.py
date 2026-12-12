"""Compare the unmodified scene, one permitted colour candidate, and its registered colour reference."""

from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

import numpy as np


STATES = ("source", "candidate", "registered_reference")


def _digest(pixels):
    return sha256(pixels.tobytes()).hexdigest()


def compare_arrays(before, candidate, reference, mask=None):
    """Classify RGB8 changes by the sign of every channel's reference error."""
    if (before.shape != candidate.shape or before.shape != reference.shape or before.ndim != 3
            or before.shape[-1] != 3 or any(a.dtype != np.uint8 for a in (before, candidate, reference))
            or mask is not None and (mask.shape != before.shape[:2] or mask.dtype != np.bool_)):
        raise ValueError("local_refine_colour_surround_rgb8_layout_unverified")
    previous = np.abs(before.astype(np.int16) - reference)
    proposed = np.abs(candidate.astype(np.int16) - reference)
    delta = np.abs(candidate.astype(np.int16) - before)
    different = delta.any(axis=2)
    moved = different if mask is None else different & mask
    closer = (proposed < previous).any(axis=2)
    farther = (proposed > previous).any(axis=2)
    remaining = proposed.any(axis=2)
    if mask is not None:
        remaining &= mask
    selected = True if mask is None else mask[:, :, None]
    return {"pixels": before.shape[0] * before.shape[1] if mask is None else int(mask.sum()),
            "changed_pixels": int(moved.sum()), "closer_only": int((moved & closer & ~farther).sum()),
            "farther_only": int((moved & farther & ~closer).sum()), "mixed_channels": int((moved & closer & farther).sum()),
            "equal_distance": int((moved & ~closer & ~farther).sum()),
            "max_channel_delta_8bit": int(delta.max(initial=0, where=selected)),
            "previously_equal_now_different": int((moved & ~previous.any(axis=2)).sum()),
            "remaining_off_reference": int(remaining.sum()),
            "max_error_increase_dn": int((proposed - previous).max(initial=0, where=selected)),
            "max_remaining_error_dn": int(proposed.max(initial=0, where=selected))}


def strict_result(measured, main):
    if measured["status"] != "measured":
        return "surround_reference_unknown_under_strict_photo_constraint"
    if measured["views"][main]["regions"]["outside_box"]["changed_pixels"]:
        return "original_light_pixels_changed_outside_box"
    return None


def protection_options(measured, main):
    """Judge the two optical requirements independently, never choose for the caller."""
    material = measured.get("material", {})
    views = measured.get("views", {})
    qualified = (measured.get("status") == "measured" and main in views
                 and set(views) == {"front", "oblique"}
                 and material.get("proposed_texels", 0) > 0
                 and material.get("verified_outside_selection_texel_writes_in_candidate") == 0)
    if not qualified:
        return {policy: {"met": None, "reason": "registered_effect_unverified"}
                for policy in ("material_and_improvement", "exact_photo")}
    views = {view: row["regions"]["whole"] for view, row in views.items()}
    either = None
    if any(row["previously_equal_now_different"] for row in views.values()):
        either = "surround_previously_reference_equal_pixels_worsened"
    exact = strict_result(measured, main) or either
    safer = either
    if any(row["mixed_channels"] or row["farther_only"] or row["max_error_increase_dn"] for row in views.values()):
        safer = safer or "one_or_more_reference_channels_would_worsen"
    if not any(row["closer_only"] for row in views.values()):
        safer = safer or "no_measured_colour_improvement"
    if measured.get("photo_estimate"):
        if not all(row["closer_only"] for row in views.values()):
            safer = safer or "photo_improvement_not_measured_in_both_views"
        exact = exact or safer
    return {"material_and_improvement": {"met": safer is None, "reason": safer},
            "exact_photo": {"met": exact is None, "reason": exact}}


def pinned_originals(items):
    return [{**items[view], "role": view + "_source_original", "state": "registered_source_original", "view": view}
            for view in ("front", "oblique")]


def _unknown(reason, items, worker=None, renders=None):
    return {"status": "unknown", "reason": reason, "render_process": worker, "renders_completed": renders,
            "interpretation": "No candidate effect was certified under the registered photo conditions."}, pinned_originals(items)


def channel_evidence(before, candidate, reference, scores):
    """Count the whole frame before truncating coordinates for display."""
    bad = np.abs(candidate.astype(np.int16) - reference) > np.abs(before.astype(np.int16) - reference)
    counts = np.count_nonzero(bad, axis=(0, 1)).tolist()
    pixels = bad.any(axis=2)
    n = int(pixels.sum())
    if (scores["pixels"] != pixels.size or n != scores["mixed_channels"] + scores["farther_only"]
            or bool(n) != bool(scores["max_error_increase_dn"])):
        raise ValueError("local_refine_colour_channel_evidence_inconsistent")
    return {"regression_counts_rgb": counts, "regression_pixels": n,
            "regressions_xy": np.argwhere(pixels)[:, ::-1].tolist() if n <= 256 else None}


def _assessment_frames(spec, token, items, frames, worker, capture=None):
    from . import local_refine_colour_render as rendering
    from .local_refine_native import fingerprint

    size = items["front"]["width"]
    main = token["main_view"]
    box = token["box"]
    x1, y1, x2, y2 = (box[k] for k in ("x1", "y1", "x2", "y2"))
    regions, rows, decoded_bytes = {}, [], 0
    for role, view in rendering.VIEWS.items():
        originals = [frames[role][state] for state in STATES]
        if any(row["camera"] != {**items[view]["camera"], "crop": None} for row in originals):
            raise ValueError("local_refine_colour_surround_registered_camera_mismatch")
        pinned, profile = rendering._pixels(items[view], size, spec["deadline_ns"])
        captured = [rendering._pixels(row, size, spec["deadline_ns"]) for row in originals]
        if any(colour != profile for _, colour in captured):
            raise ValueError("local_refine_colour_surround_render_colour_profiles_differ")
        before, candidate, reference = (item[0] for item in captured)
        decoded_bytes = max(decoded_bytes, sum(array.nbytes for array in (pinned, before, candidate, reference)))
        if not np.array_equal(pinned, before):
            return _unknown("original_light_baseline_pixels_not_reproduced", items, worker, len(frames) * len(STATES))
        if capture is not None:
            capture[view] = (before, candidate, reference)
        scores = {"whole": compare_arrays(before, candidate, reference)}
        change = np.any(before != candidate, axis=2)
        if view == main:
            box_mask = np.zeros((size, size), dtype=bool)
            box_mask[y1:y2, x1:x2] = True
            scores.update(inside_box=compare_arrays(before, candidate, reference, box_mask),
                          outside_box=compare_arrays(before, candidate, reference, ~box_mask))
            change &= ~box_mask
        positions = np.argwhere(change)
        witness = None
        if len(positions):
            yy, xx = positions.T
            source_rgb, candidate_rgb = before[yy, xx], candidate[yy, xx]
            delta = np.abs(candidate_rgb.astype(np.int16) - source_rgb).max(axis=1)
            y, x = map(int, positions[int(delta.argmax())])
            witness = {"xy_top_left": [x, y], "region": "outside_box" if view == main else "whole",
                       "source_rgb8": before[y, x].tolist(), "candidate_rgb8": candidate[y, x].tolist(),
                       "registered_reference_rgb8": reference[y, x].tolist()}
            original_error = np.abs(before[y, x].astype(np.int16) - reference[y, x])
            new_error = np.abs(candidate[y, x].astype(np.int16) - reference[y, x])
            witness["reference_error_delta_rgb8"] = (new_error - original_error).tolist()
        regions[view] = {"regions": scores, "witness": witness, "source_matches_registered_photo": True,
                         "rgb_sha256": {name: _digest(array) for name, array in zip(STATES, (before, candidate, reference), strict=True)}}
        if "photos" in spec["skin_appearance"]["reference"]:
            regions[view].update(channel_evidence(before, candidate, reference, scores["whole"]),
                                 png_sha256={k: r["sha256"] for k, r in zip(STATES, originals, strict=True)},
                                 camera_sha256=fingerprint(originals[0]["camera"]),
                                 input_sha256=items[view]["sha256"])
        rows.extend({**row, "role": view + "_" + state, "state": state, "view": view}
                    for row, state in zip(originals, STATES, strict=True))
    footprint = token["footprint"]
    result = {"status": "measured", "selected_photo_role": main, "selected_photo_box": box,
            "basis": "Three full-size RGB8 images per registered camera under the same original scene and lighting."
                     " The candidate is a private render, with no active trial or edit to the current scene.",
            "material": {"proposed_texels": token["texel_count"],
                         "retained_differing_texels": footprint.get("unchanged_atlas_difference_texels", footprint.get("estimates_not_applied")),
                         "verified_outside_selection_texel_writes_in_candidate": 0, "live_material_writes": 0},
            "views": regions, "render_process": worker, "renders_completed": len(rows),
            "decoded_image_bytes_per_view": decoded_bytes}, rows
    summary = result[0]
    reference = spec["skin_appearance"]["reference"]
    if "photos" in reference:
        if set(regions) != {"front", "oblique"}:
            raise ValueError("local_refine_colour_incomplete_view_pair")
        binding = fingerprint([spec["session_id"], spec["expected_input_sha256"], token["state"],
                               token["selection_binding"], reference["registration"]["sha256"],
                               footprint["proposed"], regions])
        summary.update(photo_estimate=True, renders_completed=4, response_binding=binding,
                       reference={"id": token["reference"], "registration_sha256": reference["registration"]["sha256"],
                                  "coverage": "Two registered historical images only. Original texture unknown."})
        summary["material"]["retained_estimates"] = summary["material"].pop("retained_differing_texels")
    else:
        summary["reference"] = {"id": token["reference"], "texture_sha256": reference["texture"]["sha256"],
                                "coverage": "Registered colour substituted only on this subject's original material slot; other users retained."}
    return result


def repeat(spec, token, items, cached):
    """Revalidate each returned original without opening or mutating the scene."""
    from . import local_refine_visual as visual
    from .local_refine_native import guard_deadline

    measured, rows, prior_rows = cached
    for row in [*rows, *prior_rows]:
        guard_deadline(spec)
        try:
            actual = visual.image_pin(Path(row["path"]))
        except (OSError, ValueError):
            return _unknown("colour_surround_cached_photo_unavailable", items, measured["render_process"], 0)
        if any(actual[key] != row[key] for key in ("sha256", "bytes", "width", "height")):
            return _unknown("colour_surround_cached_photo_changed", items, measured["render_process"], 0)
    return {**measured, "cache_hit": True, "renders_completed": 0}, rows


def predict(spec, obj, scene, current, token, items, folder, *, capture=None):
    """Use one owned cold render worker. Only the worker substitutes materials."""
    from . import local_refine_appearance_edit as edit
    from . import local_refine_colour_render as rendering
    from . import local_refine_visual as visual
    from .local_refine_native import guard_deadline

    worker = None
    try:
        guard_deadline(spec)
        eligible = folder / "eligible-colour.png"
        edit._write_png(eligible, token["after"])
        digest = visual._file_pin(eligible)["sha256"]
        registration = spec["skin_appearance"]
        settings = rendering.settings(spec["visual"], items)
        # The detached renderer's fixed -t setting overrides the GUI thread count.
        # All three renders must match this exact worker identity and the first
        # must also reproduce the registered photo pixel for pixel.
        worker_identity = rendering.render_identity(scene)
        worker_identity[0]["threads"] = visual.RENDER_WORKER_THREADS
        settings["registered_colour_surround"] = {"candidate": {"path": str(eligible), "sha256": digest},
            "texel_interpolation": token["texel_interpolation"],
            "reference": registration["reference"].get("texture"), "material_slot": registration["material_slot"],
            "uv_map": registration["uv_map"], "old_sha256": registration["current_texture_sha256"],
            "before_rgb8_sha256": _digest(token["before"]), "after_rgb8_sha256": _digest(token["after"]),
            "faces": token["faces"], "texel_count": token["texel_count"],
            "render_identity": worker_identity}
        _, appearance, _ = visual.context(scene, obj, current["geometry_sha"])
        frames, worker = visual._owned_snapshot(settings, scene, obj, current["geometry_sha"], appearance,
                                                 folder, tuple(rendering.VIEWS), spec["deadline_ns"])
        if "photos" in registration["reference"]:
            for role, view in rendering.VIEWS.items():
                old = registration["reference"]["photos"][view]
                pin = visual.image_pin(Path(old["file"]["path"]))
                if pin["sha256"] != old["file"]["sha256"]:
                    raise ValueError("local_refine_registered_photo_changed")
                frames[role]["registered_reference"] = {**pin, "camera": {**old["camera"], "crop": None}}
        measured, images = _assessment_frames(spec, token, items, frames, worker, capture)
        return {**measured, "cache_hit": False}, images
    except (OSError, ValueError, RuntimeError) as error:
        return _unknown(str(error), items, worker)


def _render_variant(renderer, label, scene, folder, config, roles, guard):
    target = folder / label
    target.mkdir()
    return renderer.draw(scene, target, config, roles, guard)


def _bound_materials(scene, obj, slot):
    return [[other.name, [row.material for number, row in enumerate(other.material_slots)
                         if other != obj or number != slot]] for other in sorted(scene.objects, key=lambda row: row.name)
            if other.type == "MESH"]


def worker_render(scene, obj, folder, config, roles, guard):
    """Run only inside the already verified, detached Blender copy."""
    import bpy

    from . import local_refine_appearance_edit as edit
    from . import local_refine_appearance_surface as source
    from . import local_refine_colour_render as rendering

    job = config["registered_colour_surround"]
    slot, uv_map = job["material_slot"], job["uv_map"]
    current = source.surface(obj, uv_map)
    identity = (current["geometry_sha"], current["protected"], current["shape_keys"])
    original = obj.material_slots[slot].material
    _, texture, _ = source.route(original, uv_map)
    materials = _bound_materials(scene, obj, slot)
    output = {}
    before, after = source.pixels(texture.image), source.archived_pixels(job["candidate"])
    source.require(obj.data.users == 1 and source.packed_sha(texture.image) == job["old_sha256"]
                   and texture.interpolation == job["texel_interpolation"]
                   and before.shape == after.shape and _digest(before) == job["before_rgb8_sha256"]
                   and _digest(after) == job["after_rgb8_sha256"]
                   and np.count_nonzero(np.any(before != after, axis=2)) == job["texel_count"]
                   and rendering.render_identity(scene) == job["render_identity"], "surround_worker_source_changed")
    output["source"] = _render_variant(rendering, "source", scene, folder, config, roles, guard)
    working = folder / "candidate"
    working.mkdir()
    bound = edit.install(job, obj, {"before": before, "after": after, "faces": job["faces"],
                         "texel_interpolation": job["texel_interpolation"],
                         "materials": current["materials"], "original_tex": texture.image.name,
                         "geometry": current["protected"], "keys": current["shape_keys"]}, working)
    try:
        candidate = source.surface(obj, uv_map)
        edit.check_installed(obj, {"before": before, "after": after, "geometry": current["protected"],
                                   "keys": current["shape_keys"]}, bound, candidate)
        output["candidate"] = rendering.draw(scene, working, config, roles, guard)
    finally:
        edit.remove(obj, bound)
    guard()
    if job["reference"] is None:
        restored = source.surface(obj, uv_map)
        source.require((restored["geometry_sha"], restored["protected"], restored["shape_keys"]) == identity
                       and np.array_equal(restored["materials"], current["materials"])
                       and _bound_materials(scene, obj, slot) == materials
                       and rendering.render_identity(scene) == job["render_identity"],
                       "photo_worker_restore_unverified")
        return {role: {state: frames[role] for state, frames in output.items()} for role in roles}
    image = bpy.data.images.load(str(source.source_file(job["reference"])), check_existing=False)
    material = None
    try:
        reference = source.pixels(image)
        source.require(reference.shape == before.shape and np.all(reference[:, :, 3] == 255), "surround_reference_texture_changed")
        material = original.copy()
        _, route, _ = source.route(material, uv_map)
        route.image = image
        source.require(route.interpolation == job["texel_interpolation"], "surround_reference_sampler_changed")
        obj.data.materials[slot] = material
        bpy.context.view_layer.update()
        active = source.surface(obj, uv_map)
        source.require(np.array_equal(active["materials"], current["materials"])
                       and (active["geometry_sha"], active["protected"], active["shape_keys"]) == identity
                       and _bound_materials(scene, obj, slot) == materials, "surround_reference_other_surface_changed")
        output["registered_reference"] = _render_variant(rendering, "registered-ref", scene, folder, config, roles, guard)
    finally:
        obj.data.materials[slot] = original
        if material is not None and not material.users:
            bpy.data.materials.remove(material)
        if not image.users:
            bpy.data.images.remove(image)
        bpy.context.view_layer.update()
    after_state = source.surface(obj, uv_map)
    source.require((after_state["geometry_sha"], after_state["protected"], after_state["shape_keys"]) == identity
                   and np.array_equal(current["materials"], after_state["materials"])
                   and _bound_materials(scene, obj, slot) == materials
                   and rendering.render_identity(scene) == job["render_identity"], "surround_worker_restore_unverified")
    return {role: {state: output[state][role] for state in STATES} for role in roles}
