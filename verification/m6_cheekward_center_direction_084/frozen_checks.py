"""Reconstruct the planning controls from the sealed source meshes and ordinary client receipts."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_selected_point_reinspection_083_review"))
import audit_083 as previous
from check_receiver import project


def read_station(mesh, views, origin, step, axis):
    front = views["front"]
    pixel = np.asarray(origin) + np.asarray(step) * front["full_resolution"][1] / (1000 * front["scale"])
    hit = previous.first_hit(mesh, front, pixel)
    world = np.asarray(hit["world_m"])
    angle = views["oblique"]
    other_xy, _ = project(world, angle)
    assert np.all(other_xy >= 0) and np.all(other_xy < angle["full_resolution"])
    other = previous.first_hit(mesh, angle, other_xy)
    assert hit["polygon"] == other["polygon"] and hit["triangle"] == other["triangle"]
    assert hit["material_slot"] == other["material_slot"] == 0
    gap = float(np.linalg.norm(np.asarray(other["world_m"]) - world) * 1000.)
    assert gap < .002
    return {"face": hit["triangle"], "vertices": mesh["triangles"][hit["triangle"]].tolist(),
            "weights": hit["barycentric"], "height_mm": float(world @ axis * 1000.),
            "oblique_reprojection_mm": gap}


def section(sources, meshes, selected_pixels, feature, axis):
    if feature == "cheekward_slope":
        steps = [(0., dy) for dy in np.linspace(0., 3.5, 8)]
        center = 0
    else:
        steps = [(dx, 0.) for dx in np.linspace(-3.5, 3.5, 15)]
        center = 7
    scans = [[read_station(mesh, source["views"], xy, step, axis) for step in steps]
             for mesh, source, xy in zip(meshes, sources, selected_pixels, strict=True)]
    current, history = scans
    for a, b in zip(current, history, strict=True):
        assert a["face"] == b["face"] and a["vertices"] == b["vertices"]
        # Compare both barycentric positions in the same historical triangle.
        material_error = np.linalg.norm((np.subtract(a["weights"], b["weights"])) @ meshes[1]["world"][a["vertices"]])*1000.
        assert material_error < .002
    paired_delta = np.asarray([b["height_mm"]-a["height_mm"] for a, b in zip(current, history, strict=True)])
    result = {"current_pixel": selected_pixels[0], "historical_pixel": selected_pixels[1],
              "center_face": current[center]["face"], "last_face": current[-1]["face"],
              "paired_stations_observed_in_both_views_each": len(current), "paired_native_faces": [p["face"] for p in current],
              "historical_minus_current_outward_mm": paired_delta.tolist(),
              "same_material_far_vertices_identical_in_both_archives": bool(np.array_equal(
                  meshes[0]["world"][current[-1]["vertices"]], meshes[1]["world"][current[-1]["vertices"]]))}
    if feature == "cheekward_slope":
        slopes = [(scan[-1]["height_mm"]-scan[0]["height_mm"])/3.5 for scan in scans]
        relative_center = 3.5*(slopes[0]-slopes[1])
        assert abs(paired_delta[0]-(paired_delta[-1]+relative_center)) < 1e-10
        result.update(current_slope=slopes[0], historical_slope=slopes[1], center_to_history_mm=paired_delta[0],
                      far_to_history_mm=paired_delta[-1], center_change_to_match_slope_if_far_held_mm=relative_center)
    else:
        chords = [(scan[0]["height_mm"]+scan[-1]["height_mm"])*.5-scan[center]["height_mm"] for scan in scans]
        result["current_minus_historical_horizontal_relief_mm"] = chords[0]-chords[1]
    return result


def action_chain(directory, names):
    chain = []
    for name in names:
        path = directory/(name+".json")
        receipt = previous.record(path)
        assert receipt["is_error"] is False
        chain.append({"receipt": path.as_posix(), "sha256": previous.digest(path), "rpc_id": receipt["rpc_id"],
                      "operation": receipt["request"]["op"], "status": receipt["value"]["status"], "png_count": receipt["image_count"]})
    assert [row["rpc_id"] for row in chain] == sorted({row["rpc_id"] for row in chain})
    return chain


def only_far_moves(source, mesh, axis):
    # A planning fixture on the reference mesh. Keep the center and all original files intact.
    origin = [1002.5, 570.]
    far = read_station(mesh, source["views"], origin, (0., 3.5), axis)
    center = read_station(mesh, source["views"], origin, (0., 0.), axis)
    world = mesh["world"].astype(np.float64)
    anchor = np.asarray(far["weights"]) @ world[far["vertices"]]
    distance_mm = np.linalg.norm(world-anchor, axis=1)*1000.
    weights = np.maximum(1.-(distance_mm/1.5)**2, 0.)**2
    changed = world - (.25/1000.) * weights[:, None] * axis
    assert np.array_equal(changed[center["vertices"]], world[center["vertices"]])
    variant = {key: mesh[key] for key in ("triangles", "polygons", "material_slots")}
    variant["world"] = changed
    result = section((source, source), (variant, mesh), [origin, origin], "cheekward_slope", axis)
    assert abs(result["center_to_history_mm"]) < 1e-10 and result["far_to_history_mm"] > .10
    return {**result, "fixture": "RAM-only private geometry control on the historical skin. No ordinary trial.",
            "far_anchor_world_m": anchor.tolist(), "bump_radius_mm": 1.5, "bump_peak_inward_mm": .25,
            "bump_definition": "w=max(1-(distance_mm/radius_mm)^2,0)^2; current=historical-(peak_mm/1000)*w*outward_axis",
            "changed_vertices_in_fixture": int((weights > 0).sum()),
            "current_world_f64le_sha256": sha256(changed.astype("<f8").tobytes()).hexdigest()}


def budget_check(slot, calls):
    q1 = previous.record(slot/"turn_1/TURN.json")["turn_id"]
    first = [c for c in calls if c["turn"] == q1 and c["provider"]["admitted"]]
    nested = previous.record(slot/"INTERNAL_M4_BUSINESS.json")["nested_calls"]
    assert {n["parent"] for n in nested} == {c["ordinal"] for c in first if c["op"] == "reinspect_reference_point"}
    assert all(n["sent_ns"] < n["reply_ns"] for n in nested)
    remaining = 18-len(first)-len(nested)
    bad_arguments = [c["ordinal"] for c in first if c["body"].get("error") == "local_refine_expression_observation_arguments_invalid"]
    region = next(c for c in first if c["body"].get("status") == "regional_reference_compared")
    frames = previous.model_stream(slot)
    suggestion = region["body"]["next_actions"]["inspect_changed_target_material_point"]
    suggested = suggestion["prepare_trial_if_selected"]
    assert suggested["arguments"]["target"]["pixel"] == [1002., 577.] and suggested["choose_strength"] == ["moderate"]
    assert "prepare_reference_trial" in previous.receipt(region, frames)["text"]
    second = [c for c in calls if c["turn"] != q1]
    assert second[0]["body"]["error"] == "guided_reference_read_exact_original_images_first"
    assert second[1]["op"] == "reference_gallery" and len(previous.receipt(second[1], frames)["images"]) == 2
    assert not second[-1]["provider"]["admitted"] and second[-1]["provider"]["reason"] == "budget"
    a083 = previous.ROOT/"engineering/a02/A_artec"
    b081 = previous.ROOT.parent/"M6-PLUGIN-REFINE-PREPARE-SELECTED-REFERENCE-081/engineering/b02/B_save"
    reverted = action_chain(a083, ("ORIGINALS_FRONT", "ONE_REAL_PREPARATION", "TRIAL_VIA_EXACT_RETURNED_ACTION",
                                  "SAME_DRAFT_NEUTRAL_ORIGINALS", "ACTUAL_PROTECTION_AND_REVIEW", "ACTUAL_ROLLBACK"))
    saved = action_chain(b081, ("ONE_REAL_PREPARATION", "TRIAL_VIA_EXACT_RETURNED_ACTION", "SAME_DRAFT_NEUTRAL_ORIGINALS",
                               "ACTUAL_PROTECTION_AND_REVIEW", "ACTUAL_SELECT_AND_SAVE", "VERIFY_DELIVERY"))
    assert remaining == 4 and bad_arguments == [3, 4, 7]
    return {"real_direct_q1": len(first), "real_nested_q1": len(nested), "argument_rejection_ordinals": bad_arguments,
            "remaining_at_q2": remaining, "q2_first_missing_originals": True, "chosen_grid_point_already_offered": suggested["arguments"]["target"]["pixel"],
            "originals_and_reviewed_revert_receipts": reverted, "prepared_to_verified_saved_receipts": saved,
            "from_observed_q2_state_via_known_actions": {"revert_after_photos_without_separate_review_lower_bound": 5,
                                                        "reviewed_revert": len(reverted), "save_review_and_verify": 1+len(saved)},
            "condition": "Caller has chosen both points and a permitted strength. The exact originals still need to be received. These counts are conditional action budgets, not an 084 run."}


def main():
    gallery = previous.record(previous.GALLERY)["cases"]["artec"]["sources"]
    assert previous.digest(previous.GALLERY) == previous.GALLERY_SHA
    axis = np.asarray(previous.record(previous.PREVIOUS/"artec_input/INPUT.json")["expression_repair"]["direction"])
    root = previous.FORMAL
    a, b = [previous.direct_calls(root/case) for case in ("artec_A", "artec_B")]
    point_a = a[-1]["body"]
    point_b = next(c["body"] for c in b if c["body"].get("status") == "reference_compared")
    assert point_a["feature"] == "cheekward_slope" and point_b["feature"] == "horizontal_relief"
    sources = [gallery[k] for k in ("current", "historical")]
    with np.load(previous.verified(sources[0]["native"])) as now, np.load(previous.verified(sources[1]["native"])) as old:
        assert np.array_equal(now["triangles"], old["triangles"])
        def at(result):
            pixels = [result[k]["pixel"] for k in ("target", "reference")]
            return section(sources, (now, old), pixels, result["feature"], axis)
        main_point = at(point_a)
        moving_point = section(sources, (now, old), [[1014., 548.], [1014., 548.]], "cheekward_slope", axis)
        horizontal = at(point_b)
        far_only = only_far_moves(sources[1], old, axis)
    assert main_point["center_face"] == 73260 and main_point["same_material_far_vertices_identical_in_both_archives"]
    assert abs(main_point["center_to_history_mm"]+point_a["proposed_outward_gap_mm"]) < .0001
    assert moving_point["center_to_history_mm"] > .15 and moving_point["far_to_history_mm"] > .20
    assert moving_point["center_change_to_match_slope_if_far_held_mm"] < -.05
    assert abs(horizontal["current_minus_historical_horizontal_relief_mm"]-point_b["proposed_outward_gap_mm"]) < .0001
    candidate = previous.record(previous.verified(previous.record(root/"artec_B/RESULT.json")["candidate"]))["product"]
    return {"scope": "Retrospective planning reconstruction on sealed registered Artec meshes; 084 ordinary and model results remain unmeasured.",
            "stock": {"commit": candidate["commit"], "runtime_sha256": candidate["identity"]["source_sha256"]},
            "source_meshes": [s["native"] for s in sources], "registered_front_png": sources[0]["views"]["front"]["file"],
            "repeatability_research_mm": .021, "prior_A_cheekward": main_point, "prior_A_outward_gap_in_actual_reply_mm": point_a["proposed_outward_gap_mm"],
            "moving_far_control": moving_point, "normal_center_only_far_damaged": far_only,
            "prior_B_horizontal": horizontal, "prior_B_measured_gap_mm": point_b["proposed_outward_gap_mm"],
            "prior_B_budget": budget_check(root/"artec_B", b)}


if __name__ == "__main__":
    output = json.dumps(main(), ensure_ascii=False, indent=2, allow_nan=False)
    (HERE/"PREFLIGHT.json").write_text(output+"\n", encoding="utf-8", newline="\n")
