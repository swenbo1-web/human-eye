"""Independent native 053 paired shape evidence. No candidate imports."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_live_opposite_eye_050"))
from audit050 import Wire, capture, pin, read, require, same_fields
from registration048 import Registration, pixel_to_yz

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
OLD = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
BALANCE = ROOT.with_name("M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
COLD = BALANCE / "ordinary/candidate_001/COLD_BALANCED"
FREEZE = ROOT / "audit/FROZEN.json"
CONTRACT = "43f68d282aef5c4c8b2a88ca6c95d829c1d640de"
SIDES = ("reference", "target")
THRESHOLD_MM = .008
CHANGE_INTERVAL_PAD_MM = 2 * THRESHOLD_MM
AREA_REQUIRED = .80
NATIVE_FIELDS = ("triangles", "polygons", "material_slots")


def put(path, value):
    with path.open("x", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, allow_nan=False, indent=2)
        out.write("\n")


def stage_folders():
    return {**{name: OLD / "native" / name for name in ("base", "subtle", "light")}, "balanced": COLD}


def assets():
    return {name: capture(leaf) for name, leaf in stage_folders().items()}


def freeze(destination):
    registration = Registration(OLD)
    stage_sources = {}
    for name, (scene, arrays, metadata, _) in assets().items():
        stage_sources[name] = {"blend": metadata["source"], "native_metadata": pin(stage_folders()[name] / "NATIVE.json"),
                               "native_mesh": metadata["array_file"], "coordinate_array_fields": sorted(arrays)}
        require(same_fields(registration.base["subject"], scene["subject"], NATIVE_FIELDS),
                "registered native source topology or material mapping changed")
    result = {"contract": CONTRACT, "sources": stage_sources,
              "registration_inputs": pin(OLD / "INPUTS.json"), "fixed_landmarks": pin(OLD / "registration/FROZEN.json"),
              "fixed_native_binding": pin(OLD / "registration/BASELINE_BINDING.json"),
              "original_lower_rim_projection_directions": registration.camera,
              "scope": {"u_mm_ascending_nose_to_temple": registration.offsets[0].tolist(),
                        "v_mm_ascending_down_to_up": registration.offsets[1].tolist(), "nominal_grid_count": 377,
                        "required_common_fraction": AREA_REQUIRED,
                        "use_row_chord_endpoints": True,
                        "allowed_primary_target_native_mask_is_048": True,
                        "reference_never_writeable": True},
              "representative": {"first": "registered center",
                                  "second": "minimum signed improvement among common valid non-endpoints",
                                  "tie_order": "ascending vertical row (down to up), then ascending horizontal column (nose to temple)",
                                  "only_if_worse_beyond_nominal_resolution_mm": THRESHOLD_MM},
              "variants": {"anchor_corners": 256, "existing_xy_window_grid": 25, "resolution_mm": THRESHOLD_MM,
                           "change_interval_outward_pad_mm": CHANGE_INTERVAL_PAD_MM,
                           "stable_requires_all_281_and_padded_same_sign": True,
                           "opposite_valid_witnesses_need_strict_sign_outside_pad": True},
              "pair_denominators": [["base", "balanced"], ["balanced", "balanced"], ["subtle", "light"], ["base", "light"]],
              "means": "Per side sag is local row chord minus first-skin depth. Difference is target sag minus reference sag. Signed improvement is absolute before gap minus absolute current gap."}
    destination.parent.mkdir(parents=True, exist_ok=True)
    put(destination, result)
    return result


def correspondence_check(a, b, registration):
    a_src, b_src = a[2], b[2]
    identity = ("scene", "view_layer", "frame", "object", "mesh", "units_m", "registered_triangle",
                "registered_polygon", "material_binding")
    require(all(a_src[key] == b_src[key] for key in identity)
            and same_fields(a[1], b[1], ("native_base", "matrix", "triangles", "triangle_loops",
                                         "polygons", "material_slots")), "paired native or frame identity differs")
    require(a_src["registered_triangle"] == registration.reg["source_triangle"]
            and a_src["frame"] == registration.reg["frame"], "paired evidence is not the fixed skin registration")
    return {"frame": a_src["frame"], "object": a_src["object"],
            "target_source_triangle": a_src["registered_triangle"], "input_face_count": len(a[1]["triangles"])}


def dual_sample(registration, scene, side, rays, center, u, v):
    # Nominal and perturbed coordinates use the same unscaled physical grid.
    sign = -1 if side == "reference" else 1
    return registration.sample(center + np.array([sign*u, v]) / registration.scale, side, rays)


def witness_height(registration, scene, side, rays, center, u, v):
    pts = [dual_sample(registration, scene, side, rays, center, x, v) for x in (-3.5, u, 3.5)]
    if pts[1]["status"] != "measured":
        return {"status": "unknown", "reason": "center_same_layer_unverified", "probe": pts[1]}
    if pts[0]["status"] != "measured" or pts[2]["status"] != "measured":
        return {"status": "unknown", "reason": "row_endpoint_unverified", "probes": pts}
    d1, actual, d2 = [probe["front"]["depth"] for probe in pts]
    sag = float((d1 + (d2-d1)*(u+3.5)/7 - actual) * registration.scale)
    evidence = []
    for label, point in zip(("nasal", "query", "temple"), pts, strict=True):
        a, b = point["front"], point["angled"]
        row = scene["subject"]["triangles"][a["row"]]
        evidence.append({"role": label, "native_triangle": a["row"], "native_polygon": a["polygon"],
                         "native_vertices": row.tolist(), "material_slot": a["material"], "barycentric": a["barycentric"],
                         "world": a["world"], "angled_native_triangle": b["row"],
                         "angled_native_polygon": b["polygon"], "angle_disagreement_mm": point["error_mm"]})
    return {"status": "measured", "sag_mm": sag, "evidence": evidence}


def actual_same_reference(first, second):
    if first["status"] != "measured" or second["status"] != "measured":
        return False
    keys = ("native_triangle", "native_polygon", "native_vertices", "material_slot", "barycentric", "world",
            "angled_native_triangle", "angled_native_polygon")
    return all(all(a[k] == b[k] for k in keys) for a, b in zip(first["evidence"], second["evidence"], strict=True))


def nominal_stage(registration, scene):
    output = {}
    for side in SIDES:
        rays = registration.ray_pair(scene, side)
        signed, evidence = registration.patch(side, rays)
        same_skin = np.array([[point["status"] == "measured" for point in row] for row in evidence])
        counts = dict(Counter(point.get("reason", "same_layer") for row in evidence for point in row))
        output[side] = {"rays": rays, "sag": signed, "same_layer": same_skin, "native_probes": evidence,
                        "native_direct_states": counts}
    return output


def same_patch_ref(first, second):
    a, b = first["native_probes"], second["native_probes"]
    identical = np.zeros(first["same_layer"].shape, dtype=bool)
    for j, (old_line, new_line) in enumerate(zip(a, b, strict=True)):
        for i, (old, new) in enumerate(zip(old_line, new_line, strict=True)):
            if old["status"] == new["status"] == "measured":
                identical[j, i] = old["front"] == new["front"] and old["angled"] == new["angled"]
    return identical


def compare_patch(registration, before, current, scenes):
    a, b = (nominal_stage(registration, scene) for scene in scenes)
    common_reference = same_patch_ref(a["reference"], b["reference"])
    skin = a["target"]["same_layer"] & b["target"]["same_layer"] & common_reference
    row_endpoints = (common_reference[:, :1] & common_reference[:, -1:]
                     & np.isfinite(a["target"]["sag"]) & np.isfinite(b["target"]["sag"])
                     & np.isfinite(a["reference"]["sag"]) & np.isfinite(b["reference"]["sag"]))
    valid = skin & row_endpoints
    before_gap = a["target"]["sag"] - a["reference"]["sag"]
    after_gap = b["target"]["sag"] - b["reference"]["sag"]
    signed = np.where(valid, np.abs(before_gap) - np.abs(after_gap), np.nan)
    expected = {
        "improved": int(np.sum(signed > THRESHOLD_MM)),
        "worse": int(np.sum(signed < -THRESHOLD_MM)),
        "within_resolution": int(np.sum(valid & (np.abs(signed) <= THRESHOLD_MM))),
        "missing_same_layer": int((~skin).sum()),
        "missing_row_ends": int((skin & ~valid).sum()),
    }
    require(sum(expected.values()) == valid.size == 377, "frozen geometric denominator changed")
    summary = {"nominal_total": valid.size, "common_valid": int(valid.sum()), "coverage": float(valid.mean()),
               "whole_patch_status": "sampled_coverage_met" if valid.mean() >= AREA_REQUIRED else "unknown",
               "coverage_gate": AREA_REQUIRED, **expected}
    worst = signed.copy()
    worst[:, 0] = worst[:, -1] = np.nan
    current_low = None
    if np.isfinite(worst).any():
        spot = tuple(map(int, np.unravel_index(np.nanargmin(worst), worst.shape)))
        if signed[spot] < -THRESHOLD_MM:
            current_low = spot
    return a, b, signed, valid, summary, current_low


def variant_pixels(registration):
    extremes = registration.variants()
    xx = np.linspace(extremes[:, 0].min(), extremes[:, 0].max(), 5)
    yy = np.linspace(extremes[:, 1].min(), extremes[:, 1].max(), 5)
    return [*extremes, *map(np.asarray, product(xx, yy))]


def evaluate_spot(registration, scenes, rays, row, col):
    horizontal, vertical = registration.offsets
    u, v = float(horizontal[col]), float(vertical[row])
    original, current = scenes
    base_target = witness_height(registration, original, "target", rays[0]["target"],
                                 registration.centers["target"], u, v)
    draft_target = witness_height(registration, current, "target", rays[1]["target"],
                                  registration.centers["target"], u, v)
    if base_target["status"] != "measured" or draft_target["status"] != "measured":
        return {"status": "unknown", "reason": "paired_target_or_row_unverified", "row": row, "column": col,
                "offset_mm": {"toward_temple": u, "up": v}, "before_target": base_target, "current_target": draft_target}

    def calculate(center):
        a = witness_height(registration, original, "reference", rays[0]["reference"], center, u, v)
        b = witness_height(registration, current, "reference", rays[1]["reference"], center, u, v)
        if not actual_same_reference(a, b):
            return {"status": "unknown", "before_reference": a, "current_reference": b,
                    "reason": ("same_reference_native_locus_unverified" if a["status"] == b["status"] == "measured"
                               else "reference_or_its_row_end_unverified")}
        left, right_before, right_after = a["sag_mm"], base_target["sag_mm"], draft_target["sag_mm"]
        return {"status": "measured", "reference": a, "before_gap_mm": right_before - left,
                "current_gap_mm": right_after - left,
                "signed_improvement_mm": abs(right_before - left) - abs(right_after - left)}

    nominal = calculate(registration.centers["reference"])
    variants = []
    for i, pixel in enumerate(variant_pixels(registration)):
        center = pixel_to_yz(pixel, registration.camera["front"])
        variants.append({"variant_index": i, "pixel_center": pixel.tolist(), **calculate(center)})
    ok = [row for row in variants if row["status"] == "measured"]
    partial = [row for row in variants if row["status"] != "measured"]
    variant_summary = {"valid": len(ok), "requested": len(variants),
                       "unknown": len(partial), "interval_padding_mm": CHANGE_INTERVAL_PAD_MM,
                       "status": "unknown", "reason": "reference_some_variants_unverified" if partial else "sign_within_resolution"}
    if ok:
        low, high = [func(ok, key=lambda x: x["signed_improvement_mm"]) for func in (min, max)]
        a, b = [x["signed_improvement_mm"] for x in (low, high)]
        variant_summary.update(raw_range_mm=[a, b], padded_range_mm=[a-CHANGE_INTERVAL_PAD_MM, b+CHANGE_INTERVAL_PAD_MM],
                               lowest_valid=low, highest_valid=high)
        if a < -CHANGE_INTERVAL_PAD_MM and b > CHANGE_INTERVAL_PAD_MM:
            variant_summary.update(status="alignment_sensitive", reason="opposite_legal_witnesses")
        elif not partial and (a > CHANGE_INTERVAL_PAD_MM or b < -CHANGE_INTERVAL_PAD_MM):
            variant_summary.update(status="stable_nearer" if a > 0 else "stable_further",
                                   reason="full_variants_strict_same_sign_after_padding")
        elif not partial and abs(a) <= CHANGE_INTERVAL_PAD_MM and abs(b) <= CHANGE_INTERVAL_PAD_MM:
            variant_summary.update(status="within_resolution", reason="full_variants_insufficient_signed_change")
    if partial:
        variant_summary["first_unknown"] = partial[0]
    return {"status": nominal["status"], "row": row, "column": col, "offset_mm": {"toward_temple": u, "up": v},
            "original_target": base_target, "current_target": draft_target, "nominal": nominal,
            "alignment": variant_summary, "all_variants": variants}


def run_pair(registration, one, two):
    contexts = (one[0], two[0])
    identity = correspondence_check(one, two, registration)
    a, b, signed, valid, summary, other = compare_patch(registration, one, two, contexts)
    rays = [{side: stage[side]["rays"] for side in SIDES} for stage in (a, b)]
    center = tuple(len(axis) // 2 for axis in reversed(registration.offsets))
    result = {"pair_identity": identity, "nominal_mask": valid.tolist(), "counts": summary,
              "center": evaluate_spot(registration, contexts, rays, *center)}
    if other is None:
        result["noncenter"] = {"status": "none_exceeds_nominal_resolution"}
    else:
        result["noncenter"] = evaluate_spot(registration, contexts, rays, *other)
    if result["center"]["status"] == "measured":
        require(abs(result["center"]["nominal"]["signed_improvement_mm"] - signed[center]) <= 1.e-9,
                "independent center contradicts grid's common-chord read")
    if other is not None:
        require(abs(result["noncenter"]["nominal"]["signed_improvement_mm"] - signed[other]) <= 1.e-9,
                "independent nominal extremum contradicts grid's common-chord read")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "archive"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.phase == "freeze":
        freeze(args.out)
        return
    index = read(FREEZE)
    reg = Registration(OLD)
    fixed = assets()
    began = perf_counter_ns()
    args.out.mkdir(parents=True, exist_ok=False)
    result = {}
    for before, current in index["pair_denominators"]:
        pair = run_pair(reg, fixed[before], fixed[current])
        title = before + "_to_" + current
        samples = {}
        for mark in ("center", "noncenter"):
            position = pair[mark]
            if "all_variants" in position:
                samples[mark] = position.pop("all_variants")
        path = args.out / (title.upper() + "_VARIANTS.json")
        put(path, samples)
        pair["raw_variants"] = pin(path)
        result[title] = pair
    put(args.out / "RESULT.json", {"status": "pass", "frozen": pin(FREEZE), "checks": result,
                                  "offline_wall_ns": perf_counter_ns()-began})


if __name__ == "__main__":
    main()

