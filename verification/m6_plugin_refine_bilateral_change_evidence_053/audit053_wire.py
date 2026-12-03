"""Bind actual 053 ordinary receipts to the separately measured native oracle."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from audit053 import ROOT, FREEZE, THRESHOLD_MM, CHANGE_INTERVAL_PAD_MM, Wire, assets, pin, put, read, require, same_fields

ORACLE = ROOT / "audit/independent_nominal_001/RESULT.json"
PAIRS = {"balanced": ("base", "balanced"), "same": ("balanced", "balanced"),
         "light_over_subtle": ("subtle", "light")}
EPS = 1.e-8


def numeric(old, new, label, tolerance=EPS):
    error = abs(float(old) - float(new))
    require(np.isfinite(error) and error <= tolerance, f"{label}: {old} != {new}")
    return error


def native_bounds(leaf, expected):
    path_before, path_after = [leaf / f"NATIVE_{label}.npz" for label in ("BEFORE", "AFTER")]
    with (np.load(path_before, allow_pickle=False) as a,
          np.load(path_after, allow_pickle=False) as b):
        require(a.files == b.files and same_fields(a, b, a.files), "ordinary request changed native scene arrays")
        require(same_fields(a, expected[1], a.files), "actual normal GUI mesh does not match cold source")
    owner_exit = read(leaf / "OWNER_EXIT.json")
    require(owner_exit["process_reaped"] and owner_exit["owned_copy_unchanged"]
            and not owner_exit["released_port"]["any_listener"], "owned readonly Blender not fully released")
    require(not list((leaf / "delivery").glob("*.blend*")), "unexpected saved output")
    closed = read(leaf / "production/CLOSED.json")
    require(closed["reader_closed"] and closed["exit_code"] == 0 and not closed["forced"],
            "normal readonly stdio failed to shut down")
    return {"actual_before": pin(path_before), "actual_after": pin(path_after), "owner": pin(leaf / "OWNER_EXIT.json")}


def baseline(root, destination):
    cases = assets()
    out = {}
    for stage in ("balanced", "base", "light"):
        leaf = root / stage
        wire = Wire(leaf)
        old_single, a = wire.match("ORDINARY_OLD_SUMMARY")
        old_bilateral, b = wire.match("ORDINARY_OLD_BILATERAL")
        require(not old_single["is_error"] and old_single["body"]["local_profile"]["status"] == "measured",
                f"{stage} original single-side is not measured")
        pair = old_bilateral["body"]["opposite_eye_comparison"]
        if stage == "balanced":
            startup = read(leaf / "ORIGINAL_DOSSIER_REJECTS_JOINT.json")
            proof = Path(startup["stderr"]["path"])
            require(startup["exit_code"] == 2 and startup["rx_bytes"] == 0 and pin(proof) == startup["stderr"]
                    and b"registration_input_not_supported" in proof.read_bytes()
                    and old_bilateral["is_error"] and pair["reason"] == "opposite_eye_reference_not_registered",
                    "original dossier or ordinary joint saved baseline unexpectedly admitted")
        else:
            require(not old_bilateral["is_error"] and pair["section"]["status"] == "measured"
                    and pair["patch"]["valid"] == 251 and pair["patch"]["total"] == 377
                    and "comparison" not in pair and "representatives" not in pair,
                    "original registered route already exposes before/current paired evidence")
        out[stage] = {"old_single_side": a, "old_bilateral": b, "old_bilateral_status": pair["status"],
                      "old_patch": pair.get("patch"), "unchanged_geometry": native_bounds(leaf, cases[stage])}
    put(destination, {"status": "pass", "old_schema_gap": "signed paired local evidence unavailable",
                      "stages": out})


def read_witness(observed, actual, label):
    for source_role, expected in zip(("nasal_end", "sample", "temporal_end"), actual["evidence"], strict=True):
        selected = observed[source_role]
        require(selected["source_triangle"] == expected["native_triangle"]
                and selected["source_polygon"] == expected["native_polygon"]
                and selected["source_vertices"] == expected["native_vertices"]
                and selected["material_slot"] == expected["material_slot"], f"{label}/{source_role} native identity changed")
        require(np.max(np.abs(np.asarray(selected["world"]) - expected["world"])) < 2.e-8
                and np.max(np.abs(np.asarray(selected["barycentric"]) - expected["barycentric"])) < 2.e-7,
                f"{label}/{source_role} nominal barycentric native witness differs")


def verify_variants(product, audit, samples, label):
    require(product["tested"] == audit["valid"] + audit["unknown"] == audit["requested"] == product["total"]
            and product["qualified"] == audit["valid"] and product["unknown"] == audit["unknown"]
            and product["numeric_change_error_mm"] == CHANGE_INTERVAL_PAD_MM, f"{label} variant denominator/guard differs")
    statuses = {"stable_nearer": "stable_closer", "stable_further": "stable_farther",
                "alignment_sensitive": "alignment_sensitive", "within_resolution": ("unknown", "within_resolution"),
                "unknown": "unknown"}
    expected = statuses[audit["status"]]
    require(product["status"] in expected if isinstance(expected, tuple) else product["status"] == expected,
            f"{label} alignment conclusion differs")
    if "raw_range_mm" in audit:
        for product_name, audit_name in (("raw_sampled_change_mm", "raw_range_mm"),
                                         ("with_numeric_error_mm", "padded_range_mm")):
            for i, (a, b) in enumerate(zip(product[product_name], audit[audit_name], strict=True)):
                numeric(a, b, f"{label}/{product_name}[{i}]")
    confirmed = {}
    for key, limit in (("farther_witness", "lowest_valid"), ("closer_witness", "highest_valid"),
                       ("least_change_witness", None)):
        if key not in product:
            continue
        row = product[key]
        where = row["variant_index"]
        own = samples[where]
        require(own["status"] == "measured" and np.max(np.abs(np.asarray(row["reference_center_pixel"]) -
                                                              own["pixel_center"])) < 1.e-8,
                f"{label}/{key} published an invalid reference variant")
        numeric(row["change_toward_reference_mm"], own["signed_improvement_mm"], label + "/" + key)
        if limit is not None:
            numeric(own["signed_improvement_mm"], audit[limit]["signed_improvement_mm"], label + "/" + key + "/envelope")
        read_witness(row["reference_at_both_endpoints"], own["reference"], label + "/" + key)
        confirmed[key] = where
    if audit["status"] == "alignment_sensitive":
        require({"farther_witness", "closer_witness"} <= confirmed.keys(), "opposite signed witnesses absent from ordinary receipt")
    return confirmed


def verify_position(product, own, samples, label):
    if own["status"] == "none_exceeds_nominal_resolution":
        require(product["status"] == "no_decline_above_numeric_resolution" and "source" not in product,
                f"{label} generated a false decrease witness")
        return {"status": product["status"]}
    require(own["status"] == "measured" and product["status"] == "nominal_measured",
            f"{label} actual nominal evidence not available")
    require(product["toward_temple_mm"] == own["offset_mm"]["toward_temple"]
            and product["up_mm"] == own["offset_mm"]["up"], f"{label} representative position differs")
    p, o = product["nominal"], own["nominal"]
    numeric(p["change_toward_reference_mm"], o["signed_improvement_mm"], label + "/change")
    numeric(p["before_target_height_mm"], -own["original_target"]["sag_mm"], label + "/before")
    numeric(p["current_target_height_mm"], -own["current_target"]["sag_mm"], label + "/current")
    numeric(p["reference_height_mm"], -o["reference"]["sag_mm"], label + "/reference")
    numeric(p["before_absolute_difference_mm"], abs(o["before_gap_mm"]), label + "/abs_before")
    numeric(p["current_absolute_difference_mm"], abs(o["current_gap_mm"]), label + "/abs_current")
    for k, value in (("before_target", own["original_target"]), ("current_target", own["current_target"]),
                     ("reference_at_both_endpoints", o["reference"])):
        read_witness(product["source"][k], value, label + "/" + k)
    cases = verify_variants(product["perturbations"], own["alignment"], samples, label)
    return {"offset": own["offset_mm"], "nominal_improvement_mm": o["signed_improvement_mm"],
            "alignment": {key: product["perturbations"][key] for key in ("status", "tested", "qualified", "unknown",
                                                                       "raw_sampled_change_mm", "with_numeric_error_mm")},
            "native_opposite_or_least_change_witness_indices": cases}


def checked_case(leaf, cases, before, current, independent):
    wire = Wire(leaf)
    record, clock = wire.match("CHANGE_EVIDENCE")
    shell = record["body"]
    require(not record["is_error"] and shell["status"] == "reviewed" and shell["writes"] == 0 and shell["read_only"]
            and record["args"]["op"] == "review" and record["args"]["profile_detail"] == "opposite_eye_change",
            "ordinary saved evidence is not the actual opt-in reviewed operation")
    packet = shell["bilateral_change"]
    require(packet["status"] == "sampled" and packet["writes"] == 0 and not packet["requests_further_edit"],
            "ordinary verdict not bounded readonly sampled positions")
    identity = packet["binding"]
    require(identity["before_file_sha256"] == cases[before][2]["source"]["sha256"]
            and identity["current_file_sha256"] == cases[current][2]["source"]["sha256"]
            and identity["before_native_sha256"] == cases[before][2]["array_file"]["sha256"]
            and identity["current_native_sha256"] == cases[current][2]["array_file"]["sha256"]
            and identity["before_stage"] == before and identity["current_stage"] == current
            and identity["frame"] == cases[current][2]["frame"] and identity["object"] == cases[current][2]["object"]
            and identity["session_id"] == record["args"]["session_id"] and identity["reference_ref"] == record["args"]["reference_ref"],
            "actual ordinary source pair/pose or frozen native hashes mismatch")
    patch = packet["patch"]
    common = patch["common"]
    counts = independent["counts"]
    require(patch["status"] == "unknown" and patch["width_mm"] == 7 and patch["height_mm"] == 3
            and patch["step_mm"] == .25 and patch["denominator"] == common["total"] == counts["nominal_total"]
            and patch["minimum_fraction"] == counts["coverage_gate"] and patch["numeric_resolution_mm"] == THRESHOLD_MM
            and common["valid"] == counts["common_valid"]
            and common["missing_same_layer_or_visibility"] == counts["missing_same_layer"]
            and common["missing_same_row_endpoints"] == counts["missing_row_ends"]
            and patch["nominal"] == {"closer": counts["improved"], "farther": counts["worse"],
                                     "within_numeric_resolution": counts["within_resolution"]},
            "ordinary patch returned another denominator, geometry partition, or threshold")
    numeric(common["fraction"], counts["coverage"], "coverage ratio")
    work = packet["source_work"]
    require(work["current_native_scene_captures"] == 1 and work["before_native_scene_captures"] == 0,
            "normal opt-in did not use actual current capture and pinned prior file")
    trace = Path(independent["raw_variants"]["path"])
    require(pin(trace) == independent["raw_variants"], "independent variant source changed")
    variants = read(trace)
    details = {"center": verify_position(packet["representatives"]["center"], independent["center"], variants["center"], "center"),
               "noncenter": verify_position(packet["representatives"]["largest_nominal_decline"], independent["noncenter"],
                                            variants.get("noncenter"), "worst nominal")}
    return {"stage_pair": [before, current], "binding": identity, "ordinary": clock, "patch": counts,
            "representatives": details, "acquisition": work, "actual_read_only_native": native_bounds(leaf, cases[current])}


def denied(wire, tag):
    record, clock = wire.match(tag)
    body = record["body"]
    result = body["bilateral_change"]
    require(record["is_error"] and body["status"] == result["status"] == "unknown"
            and body["writes"] == result["writes"] == 0
            and all(row == {"status": "unknown"} for row in result.get("representatives", {}).values())
            and "common" not in result.get("patch", {}),
            "unregistered/obstructed source published comparison evidence")
    return record, clock


def unknown_case(leaf, cases, expected_stage):
    wire = Wire(leaf)
    record, clock = denied(wire, "CHANGE_EVIDENCE")
    result = record["body"]["bilateral_change"]
    checks = native_bounds(leaf, cases[expected_stage])
    label = leaf.name
    if label == "foreground":
        file = leaf / "ACTUAL_FOREGROUND.json"
        truth = read(file)
        first, blocked = truth["initial"], truth["with_foreground"]
        require(truth["status"] == "pass" and truth["controlled_side"] == "reference" and first["target"] == blocked["target"]
                and first["reference"]["object"] != blocked["reference"]["object"]
                and all(row["hit"] for row in (*first.values(), *blocked.values()))
                and result["reason"] == "historical_live_reopen_does_not_match_pinned_draft",
                "actual foreground did not obscure reference and invalidate comparison context")
    elif label == "wrong_layer":
        file = leaf / "WRONG_LAYER_ACTUAL_NATIVE.json"
        truth = read(file)
        row = truth["separate_native_material_row"]
        observed = cases["base"][1]
        require(truth["actual_archive"] == cases["base"][2]["array_file"]
                and truth["alternative_slot"] != truth["registered_slot"]
                and truth["alternative_slot"] == int(observed["material_slots"][row])
                and truth["polygon"] == int(observed["polygons"][row])
                and result["reason"] == "native_registered_skin_material_mismatch"
                and result["work"]["ray_box_rows"] == result["work"]["ray_candidate_faces"] == 0,
                "ordinary wrong-layer probe was not attributable to actual native material")
    else:
        file = leaf / "WRONG_PROFILE_PROVENANCE.json"
        truth = read(file)
        require(truth["controlled_only_native_prior_pin"]
                and truth["before_blend_stays"]["sha256"] == cases["base"][2]["source"]["sha256"]
                and truth["before_profile_is_legitimate_other_source"] == cases["light"][2]["source"]
                and pin(leaf / "ACTUAL_WRONG_BASELINE.npz")["sha256"] == cases["light"][2]["array_file"]["sha256"]
                and result["reason"] == "historical_native_endpoint_provenance_unverified",
                "ordinary foreign baseline control not supported by a genuine other native source")
    return {"ordinary": clock, "reason": result["reason"], "actual_read_only_native": checks,
            "negative_setup_evidence": pin(file)}


def compatibility(root):
    out = {}
    for lane in ("balanced", "light_over_subtle"):
        wire = Wire(root / lane)
        ordinary, clock = wire.match("DEFAULT_BILATERAL")
        facts = ordinary["body"]["opposite_eye_comparison"]
        require(not ordinary["is_error"] and ordinary["args"]["profile_detail"] == "opposite_eye"
                and "bilateral_change" not in ordinary["body"] and facts["section"]["status"] == "measured",
                "ordinary default acquired opt-in comparison or failed established measurement")
        if lane == "light_over_subtle":
            previous = Wire(ROOT / "ordinary/baseline_001/light")
            request, old_clock = previous.match("ORDINARY_OLD_BILATERAL")
            old_facts = request["body"]["opposite_eye_comparison"]
            require(all(facts[key] == old_facts[key] for key in ("section", "patch", "registration", "registration_uncertainty")),
                    "same actual old light standard measurements moved under new optional feature")
            out["legacy_049_light_default"] = old_clock
        out[lane + "_default"] = clock
        tags = ("MISSING_REFERENCE", "WRONG_SESSION") if lane == "balanced" else ("WRONG_FILE_REFERENCE",)
        for tag in tags:
            negative, timing = denied(wire, tag)
            args = negative["args"]
            if tag == "WRONG_SESSION":
                require(args["session_id"] != ordinary["args"]["session_id"]
                        and args["reference_ref"] == ordinary["args"]["reference_ref"], "wrong-session control not same native reference")
            elif tag == "WRONG_FILE_REFERENCE":
                other, _ = Wire(root / "balanced").match("CHANGE_EVIDENCE")
                require(args["reference_ref"] == other["args"]["reference_ref"] != ordinary["args"]["reference_ref"],
                        "stale/foreign reference was not the actual earlier document token")
            else:
                require("reference_ref" not in args, "missing reference control did not omit it")
            out[tag] = {"ordinary": timing, "reason": negative["body"]["bilateral_change"]["reason"]}
    return out


def ordinary(root, destination):
    stages, independent = assets(), read(ORACLE)["checks"]
    successes, failures = {}, {}
    for lane, (before, current) in PAIRS.items():
        try:
            successes[lane] = checked_case(root / lane, stages, before, current, independent[before + "_to_" + current])
        except (IndexError, KeyError, OSError, TypeError, ValueError) as error:
            failures[lane] = str(error)
    for lane, current in (("foreground", "balanced"), ("wrong_layer", "base"), ("wrong_source", "balanced")):
        try:
            successes[lane] = unknown_case(root / lane, stages, current)
        except (IndexError, KeyError, OSError, TypeError, ValueError) as error:
            failures[lane] = str(error)
    try:
        successes["compatibility"] = compatibility(root)
    except (IndexError, KeyError, OSError, TypeError, ValueError) as error:
        failures["compatibility"] = str(error)
    put(destination, {"status": "pass" if not failures else "fail", "source_frozen": pin(FREEZE),
                      "independent_oracle": pin(ORACLE), "results": successes, "failures": failures})
    if failures:
        raise SystemExit(json.dumps(failures, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("label", choices=("baseline", "ordinary"))
    p.add_argument("--leaf", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    (baseline if a.label == "baseline" else ordinary)(a.leaf, a.out)

