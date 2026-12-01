"""Freeze the first two approved Face marks and qualify archived unmarked scoring."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

RUNS = Path("D:/HumanEye/runs")
OLD = RUNS/"M6-PLUGIN-SPARSE-REFINE-TARGET-026"
CURRENT = RUNS/"M6-PLUGIN-JOINT-REFINE-TARGET-027"/"patch_qualification_001"
CHECKED_INVENTORY = "84f95118f12cad18541847fde2ccbea2c2dcc25ff35814380c0451565cd0a1b5"
FACE_MARKS_SHA256 = "af3289e8916eeb316bca2913cad17a243758bae531ce73f4afbd0cac3de27292"


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def verify(info):
    actual = pin(info["path"])
    if actual != info:
        raise ValueError(f"Changed input {info['path']}")
    return Path(actual["path"])


def write(path, data):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return pin(path)


def archive():
    inv = OLD/"RAW_INVENTORY.json"
    assert pin(inv)["sha256"] == CHECKED_INVENTORY
    return {row["relative"]: {k: row[k] for k in ("path", "bytes", "sha256")} for row in read(inv)["files"]}


def freeze(out):
    started = perf_counter_ns()
    out.mkdir(parents=True, exist_ok=False)
    identity = archive()
    rows = read(verify(identity["fixture_026a/PUBLIC_INPUTS.json"]))
    face = next(item for item in rows if item["id"] == "face")
    for key in ("asset", "registration", "visual", "current_only", "sparse_targets"):
        verify(face[key])
    config = read(face["sparse_targets"]["path"])
    guide, = (guide for guide in config["guides"] if guide["target_id"] == "guide")
    # Pick the center and the first transition in the original public order.
    # This branch does not read hidden truth, any prior score or any new result.
    chosen = guide["points"][:2]
    assert len(guide["points"]) == 3 and chosen[0]["triangle"] == guide["registration"]["source_triangle"]
    outward = {**guide, "points": chosen}
    guide_pin = write(out/"PUBLIC_FACE_PAIR_GUIDE.json", {"guides": [outward]})
    public = write(out/"PUBLIC_FACE_PAIR.json", {**face, "id": "face_pair", "case": "face_pair",
                                              "target_id": "guide", "sparse_targets": guide_pin})
    provenance = {
        "rule": "Keep the center and the first transition in the original guide order. No truths or scores are used to choose.",
        "case": "Same Face pose and two previously approved marks with unchanged barycentric and camera pixel values.",
        "old_case": "026 Face three simultaneous targets",
        "trial_status": "New same-source composition only. Both constituent marks and the asset previously appeared in the original triple. The new composition has no independent asset or intent.",
        "prior_guide": face["sparse_targets"], "selection": [x["triangle"] for x in chosen],
        "public_only": public,
    }
    write(out/"CONFIG_SELECTION.json", provenance)
    # Only after the public guide is frozen, bind the old independent scoring
    # truth to the same two registered face points.
    prior = identity["fixture_026_face_d/truth_private/face/PRIVATE.json"]
    private_original = read(verify(prior))
    target = private_original["valid_target_intent"]
    terms = []
    for item in chosen:
        matching, = (q for q in target["points"] if q["triangle"] == item["triangle"])
        np.testing.assert_allclose(item["barycentric"], matching["barycentric"], atol=0, rtol=0)
        terms.append(matching)
    selected_native_ids = sorted({vertex for item in terms for vertex in item["native_vertices"]})
    private = write(out/"PRIVATE_FACE_PAIR.json", {
        **private_original, "id": "face_pair", "private_reused_from": prior,
        "valid_target_intent": {**target, "guide_count": 1, "points": terms,
                                "target_vertex_ids": selected_native_ids},
    })
    result = {
        "status": "eligible_new_same_role_composition",
        "qualification": "New composition of frozen authorized values and independent same-source scoring.",
        "independent_new_marks": False, "independent_new_asset": False, "new_goal": False,
        "case": "face_pair",
        "public_only": public, "private_score_do_not_deliver_to_model": private,
        "source_instance": face["asset"], "registration": face["registration"], "visual": face["visual"],
        "frozen_selection": pin(out/"CONFIG_SELECTION.json"), "verification_script": pin(__file__),
        "selected_native_triangles": [p["triangle"] for p in chosen], "matching_private_vertices": selected_native_ids,
        "wall_ns": perf_counter_ns()-started,
    }
    write(out/"CONFIG_FREEZE.json", result)
    return result


def measure(residual, area, mask, band):
    axial, weight = residual[mask], area[mask]
    outside = np.abs(axial) > band
    if not len(axial):
        return {"points": 0}
    return {
        "points": len(axial),
        "outside_band_points": int(outside.sum()), "outside_band_area_mm2": float(weight[outside].sum()),
        "support_area_mm2": float(weight.sum()), "mae_mm": float(np.abs(axial).mean()),
        "rms_mm": float(np.sqrt(np.mean(axial ** 2))), "maximum_absolute_mm": float(np.abs(axial).max()),
        "positive_dent_count": int((axial > band).sum()), "negative_overfill_count": int((axial < -band).sum()),
    }


def zone_stats(row, inventory):
    case = row["id"]
    base = f"engineering/live_002/{case}_sparse/truth_026"
    score_pin = inventory[f"{base}/INDEPENDENT_SCORE.json"]
    match_pin = inventory[f"{base}/MATCHED_FIXED_SCORE.json"]
    operated = read(verify(score_pin))
    match = read(verify(match_pin))
    truth = read(verify(operated["before_input"]))
    source = read(verify(truth["native_before"]["proof"]))
    original_path = verify(truth["native_before"]["arrays"])
    registered_measure = read(verify(row["registration"]))
    actual_path = verify(operated["independent_reopen"]["arrays"])
    healthy_path = verify(truth["score_truth"])
    row_path = verify(operated["pointwise_arrays"])
    limits = operated["score_bands"]
    band = limits["healthy_axial_mm"]
    noise = limits["metrology_error_mm"]
    normalized_outward = np.asarray(registered_measure["view_direction_outward"], dtype=float)
    normalized_outward /= np.linalg.norm(normalized_outward)
    mm = registered_measure["units_m"]*1000
    assert source["geometry_sha256"] == row["base_geometry_sha256"]
    assert source["source_sha256"] == row["asset"]["sha256"]
    with (np.load(original_path, allow_pickle=False) as start,
          np.load(actual_path, allow_pickle=False) as real,
          np.load(healthy_path, allow_pickle=False) as healthy,
          np.load(row_path, allow_pickle=False) as old):
        for key in ("matrix", "triangles", "loops", "polygons"):
            np.testing.assert_array_equal(start[key], real[key])
            np.testing.assert_array_equal(start[key], healthy[key])
        T = start["matrix"]
        axis_local = np.linalg.solve(T[:3, :3], normalized_outward/mm)
        shape_delta = (healthy["world"]-start["world"])*mm
        before = shape_delta @ normalized_outward
        after = ((healthy["world"]-real["world"])*mm) @ normalized_outward
        transverse = np.linalg.norm(shape_delta-before[:, None]*normalized_outward, axis=1)
        writable = start["weights"] > 0
        guide, = (g for g in read(verify(row["sparse_targets"]))["guides"] if g["target_id"] == "guide")
        marked = np.zeros(len(writable), dtype=bool)
        for point in guide["points"]:
            marked[start["triangles"][point["triangle"]]] = True
        mask = writable & ~marked & (transverse < limits["lateral_correspondence_mm"]-noise)
        positive_damage = mask & (before > band)
        np.testing.assert_array_equal(mask, old["unmarked_comparable_brush_vertices"])
        np.testing.assert_array_equal(positive_damage, old["unmarked_measurably_damaged_brush_vertices"])
        np.testing.assert_allclose(before, old["before_axial_mm"], atol=1e-11, rtol=0)
        np.testing.assert_allclose(after, old["after_axial_mm"], atol=1e-11, rtol=0)

        # Same actual 026 dose, frozen brush, and float32 storage as the archived comparator.
        amplitude_mm = match["matched_unit_brush_strength_mm"]
        fixed_local = (start["local"].astype(float)+
                       (start["weights"]*amplitude_mm)[:, None]*axis_local).astype(np.float32)
        fixed_world = fixed_local.astype(float)@T[:3, :3].T+T[:3, 3]
        fixed = ((healthy["world"]-fixed_world)*mm) @ normalized_outward
        area = old["area_mm2"]
        original_stats = measure(before, area, mask, band)
        fixed_stats = measure(fixed, area, mask, band)
        sparse_stats = measure(after, area, mask, band)
        expect = match["zone_results"]["unmarked_comparable_brush_vertices"]["fixed_same_total_counterfactual"]
        np.testing.assert_allclose([fixed_stats["mae_mm"], fixed_stats["rms_mm"]],
                                   [expect["mean_absolute_mm"], expect["rms_axial_mm"]], atol=5e-8, rtol=0)
        normal = np.linalg.norm(shape_delta, axis=1) <= noise
        displacement = ((fixed_world-start["world"])*mm)
        magnitude = np.linalg.norm(displacement, axis=1)
        hard = np.zeros(len(writable), dtype=bool)
        for protection in registered_measure["hard_regions"].values():
            hard[protection] = True
        support_magnitudes = np.linalg.norm((real["world"]-start["world"])*mm, axis=1)
        np.testing.assert_allclose(support_magnitudes, old["movement_mm"], atol=1e-11, rtol=0)
        actual_total = float(support_magnitudes.sum())
        np.testing.assert_allclose(actual_total, match["matched_float32_total_mm"], atol=2.5e-5, rtol=0)
        return {
            "source": row["asset"],
            "independent_native_before": pin(original_path), "independent_native_after": pin(actual_path),
            "healthy_score_only": pin(healthy_path), "original_score_receipt": score_pin,
            "archived_same_dose_fixed": match_pin, "fixed_same_dose_real_delivery": False,
            "old_disclosed_paired_error_mm": 2*noise, "vertex_location_error_mm": noise,
            "axial_decision_band_mm": band,
            "unmarked_all": {"before": original_stats, "fixed_same_dose": fixed_stats, "sparse_026": sparse_stats},
            "initial_damaged_unmarked": {"before": measure(before, area, positive_damage, band),
                                         "fixed_same_dose": measure(fixed, area, positive_damage, band),
                                         "sparse_026": measure(after, area, positive_damage, band)},
            "same_dose_fixed_only": {"recomputed_total_mm": float(magnitude.sum()),
                                     "peak_displacement_mm": float(magnitude.max()),
                                     "normal_known_points": int(normal.sum()),
                                     "normal_above_motion_error": int((magnitude[normal]>noise).sum()),
                                     "hard_protected_points": int(hard.sum()),
                                     "max_hard_motion_mm": float(magnitude[hard].max())},
            "prior_sparse_actual_total_mm": actual_total,
            "rms_improvement": fixed_stats["rms_mm"]-sparse_stats["rms_mm"],
            "mae_improvement": fixed_stats["mae_mm"]-sparse_stats["mae_mm"],
            "mae_absolute_headroom_given_zero_error": fixed_stats["mae_mm"],
        }


def transition_qualification():
    # Inspect exactly one extra kind of input, the archived Face transition-box annotation.
    marks = RUNS/"M6-PLUGIN-DENT-REPAIR-022/fixture_face/MARKS.json"
    assert pin(marks)["sha256"] == FACE_MARKS_SHA256
    info = read(marks)
    guide = verify(info["guide"])
    bound = np.array(info["allowed_transition_box"], dtype=int)
    center = np.array(info["anchor_pixel"], dtype=int)
    assert np.all(center >= bound[:2]) and np.all(center <= bound[2:])
    return {
        "input_source_family": "018 DATA001 Face, one archived 022 public annotation",
        "input_kind": "transition boundary at which the desired skin should resume its original flow",
        "archive_analogue": "Manually annotated public guide permission rectangle with native region and lid guard, coupled to a common 8.5 mm edit cap.",
        "annotation": pin(marks), "public_source_image": pin(guide),
        "permitted_box_xyxy_pixels_at_600_square": bound.tolist(),
        "center_xy_pixels": center.tolist(), "width_height_pixels": (bound[2:]-bound[:2]).tolist(),
        "independent_of_hidden_normal_coordinates": True,
        "authorized_permission_boundary_exists": True,
        "explicit_return_to_flow_boundary_exists": False,
        "can_distinguish_narrow_from_wide_intent": False,
        "criterion": "Two intents may have the same center and the same maximum permitted rectangle while asking for the return to original flow at different widths. No desired-width quantity is present in this archived annotation.",
        "private_scoring_available": ["native correspondence", "normal domain", "peak", "pointwise RMS", "excess area",
                                      "same-dose fixed reconstruction"],
        "missing": "One approved localized transition line with desired return-to-flow semantics on visible same-layer skin, linked to the current native source and the frozen cameras independently of the hidden normal. Width contrast needs independently labelled narrow/wide intents with equal center and genuine unmarked damage.",
        "status": "insufficient_independent_intended_transition_information",
    }


def evaluate(out):
    started = perf_counter_ns()
    evidence = archive()
    pub = read(verify(evidence["fixture_026a/PUBLIC_INPUTS.json"]))
    observed = {row["id"]: zone_stats(row, evidence) for row in pub if row["id"] in {"face", "holdout"}}
    assert observed["face"]["initial_damaged_unmarked"]["before"]["points"] == 135
    assert observed["holdout"]["initial_damaged_unmarked"]["before"]["points"] == 0
    assert observed["holdout"]["mae_absolute_headroom_given_zero_error"] < observed["holdout"]["old_disclosed_paired_error_mm"]
    transition = transition_qualification()
    result = {
        "status": "design_not_qualified_for_a_whole_patch_claim",
        "scope": "Read-only old source and archived measurements. No second deformation fit or model.",
        "old_inventory": pin(OLD/"RAW_INVENTORY.json"),
        "results": observed,
        "transition_input": transition,
        "inference": "Face is a measurable whole-patch fixture source but lacks approved extra width information. Yunhex independently tests marker behavior and nearby protection while its eight unmarked comparable points have no above-band starting defect.",
        "qualifies_new_same_role_mark_configuration": pin(out/"CONFIG_FREEZE.json"),
        "wall_ns": perf_counter_ns()-started,
    }
    return write(out/"PATCH_QUALIFICATION.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("phase", choices=("freeze", "qualify"))
    parser.add_argument("--out", type=Path, default=CURRENT)
    subject = parser.parse_args()
    print({"freeze": freeze, "qualify": evaluate}[subject.phase](subject.out.resolve()))
