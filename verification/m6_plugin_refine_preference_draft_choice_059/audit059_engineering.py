"""Independently prove the ordinary saved-pair measurement and source controls."""
from math import isclose
from pathlib import Path
import sys

import numpy as np

from freeze059 import ARCHIVE, HERE, PRODUCT, ROOT, pin, read, write

for previous in ("m6_plugin_refine_section_crest_058", "m6_plugin_refine_paired_point_detail_057"):
    sys.path.insert(0, str(HERE.parent / previous))
from audit058_engineering import authenticated_position, authentic_input, body, bound_section, check_sections, normalized, preflight_rows, source_witness, wire
from audit056 import publication
from open_originals056 import open_exact
from audit054_blind import require


TRUTH = ROOT / "geometry" / "DRAFT_TRUTH_001.json"
CANDIDATE = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"


def authenticate_pair(call, stage_files):
    packet = body(call)
    block = packet["bilateral_change"]
    scope = block["binding"]
    args = call["arguments"]
    require(args["op"] == "review" and args["profile_detail"] == "opposite_eye_change"
            and args["preview_ref"] == "current" and packet["read_only"] is True and block["writes"] == packet["writes"] == 0,
            "actual comparison was not the ordinary read-only pair")
    require(scope["before_file_sha256"] == stage_files["paired_file"] and scope["current_file_sha256"] == stage_files["current_file"]
            and scope["session_id"] == stage_files["session"] == args["session_id"] and scope["reference_ref"] == args["reference_ref"],
            "ordinary pair digest, scope, or source ref differs from frozen same-pose source")
    return block


def old_ordinary(leaf, out):
    result, custody, stored = preflight_rows(leaf)
    require(result["product"]["commit"] == PRODUCT and len(stored) == 5, "baseline actual attempt count/source changed")
    scopes = authentic_input(leaf, "balanced", "light")
    checks = {}
    for call, record in stored.values():
        args = call["arguments"]
        data = body(call)
        profile = args["profile_detail"]
        row = {"raw_app": record, "arguments": args, "read_status": data["status"], "is_error": call["reply"]["isError"],
               "provider_body_bytes": len(call["reply"]["content"][0]["text"].encode("utf-8"))}
        if args["preview_ref"] == "before":
            check = "historical_selector"
            unknown = data["opposite_eye_comparison"]
            require(call["reply"]["isError"] and unknown["status"] == "unknown"
                    and unknown["reason"] == "opposite_eye_current_scene_reference_required"
                    and (unknown.get("section") is None or unknown["section"] == {"status": "unknown"}),
                    "before selector could instead see the exact legally registered comparison stage")
            row["unavailable_reason"] = unknown
        elif profile == "opposite_eye":
            check = "current_only"
            single = bound_section(call, scopes)
            row["actual_both_eyes_only_current"] = check_sections(single, "balanced")
            row["source_binding"] = single["binding"]
        elif profile == "summary":
            check = "local_profile"
            ordinary = data["local_profile"]
            require(not call["reply"]["isError"] and "section_comparison" not in ordinary, "ordinary local profile already supplies paired nasal maxima")
            row["scope"] = ordinary
        else:
            check = "paired_points" if args.get("measurement_detail") == "points" else "paired_summary"
            pair = authenticate_pair(call, scopes)
            require(pair["status"] == "sampled" and not call["reply"]["isError"] and "section_comparison" not in pair,
                    "baseline may already return legal pair extrema")
            row["partnered_center"] = pair["representatives"]["center"]
            row["point_details_present"] = "point_detail" in pair
            row["patch_common"] = pair["patch"]["common"]
        require(check not in checks, "one ordinary legacy case replayed twice")
        checks[check] = row
    require(set(checks) == {"historical_selector", "current_only", "local_profile", "paired_points", "paired_summary"}, "incomplete actual legacy inventory")
    write(out, {"status": "verified_ordinary_gap", "old_controller_status": result["status"], "exact_no_model": True,
                "actual_ordinary_inputs": scopes, "actual_existing_paths": checks, "unchanged_saved_native_state": custody,
                "finding": "Actual current-only reads correctly expose both eyes but only current. Pair summary and point changes have available central comparison and coverage without two separately placed nasal-half maxima. The normal read-only selector refused before with structured unknown section."})


def exact(actual, expected):
    return type(actual) in (int, float) and isclose(actual, expected, rel_tol=0, abs_tol=1.e-7)


def verify_draft(report, expected, stage):
    native = read(ARCHIVE / "intake" / "INPUTS.json")["inputs"][stage]["array"]
    require(exact(report["target_excess_sag_mm"], expected["center_excess_sag_mm"])
            and exact(report["nasal_maximum_absolute_gap_mm"], expected["height_gap_toward_other_mm"]), "own chord values or partner height gap disagree")
    checks = {}
    with np.load(wire.checked(native), allow_pickle=False) as surface:
        for eye in ("target", "reference"):
            reading = report[eye]
            truth = expected["both_eyes"][eye]
            closest = reading["nasal_half_maximum"]
            known = truth["nasal_half_maximum"]
            require(reading["status"] == closest["status"] == "measured" and exact(reading["center_sag_mm"], truth["center_sag_mm"])
                    and closest["location"] in known["location"] and closest["unique"] == known["unique"], "centre, maximum status or closed-half location disagrees")
            centre = source_witness(surface, reading["center_source"], truth["center"])
            matching = [item for interval in known["positions"] for item in interval["locations"]
                        if exact(closest["offset_from_center_mm"], item["offset_mm"])]
            require(matching, "maximum was not in the independent closed-half locus")
            top = authenticated_position(surface, closest, matching[0])
            crest = reading["nasal_crest"]
            if eye == "target":
                require(crest["status"] == "measured", "true target crest readback unknown")
                authenticated_position(surface, crest, matching[0])
                for flank in crest["flanks"].values():
                    require(flank["drop_mm"] >= .008 - 1.e-9 and exact(flank["drop_mm"], closest["outward_above_own_chord_mm"] - flank["outward_above_own_chord_mm"]),
                            "difference to side of true local crest unsupported")
            else:
                require(crest["status"] == "unknown" and crest["reason"] == "maximum_at_center_boundary", "opposite centre boundary reported as an interior crest")
            checks[eye] = {"center": centre, "maximum": top, "height_mm": closest["outward_above_own_chord_mm"],
                           "offset_mm": closest["offset_from_center_mm"], "inside_crest_status": crest["status"]}
    return checks


def verify_pair_sections(block, pair_key):
    independent = read(TRUTH)
    pairing = independent["comparisons"][pair_key]
    section = block["section_comparison"]
    stage = {"before": pairing["comparison"], "current": pairing["current"]}
    require(block["status"] == "sampled" and section["status"] == "measured" and section["width_mm"] == 7
            and section["numeric_resolution_mm"] == .008 and all(block["binding"][side + "_stage"] == name for side, name in stage.items()),
            "paired read switched the stage, resolution, or comparison domain")
    observed = {side: verify_draft(section[side], independent["stages"][name], name) for side, name in stage.items()}
    expected_deltas = {"target_excess_sag_mm": pairing["center_excess_sag_delta_mm"],
                       "target_nasal_maximum_height_mm": pairing["nasal_half_maxima_delta_mm"]["target"],
                       "nasal_maximum_absolute_gap_mm": pairing["height_gap_delta_mm"]}
    actual = section["current_minus_before"]
    require(set(actual) == set(expected_deltas) and all(exact(actual[key], target) for key, target in expected_deltas.items())
            and (pairing["comparison"] != pairing["current"] or all(value == 0 for value in actual.values())),
            "swap or same-file comparison altered signed paired differences")
    expected_patch = pairing["patch"]
    common = block["patch"]["common"]
    require(common["valid"] == expected_patch["common_valid"] and common["total"] == expected_patch["nominal_total"], "paired section silently altered patch coverage")
    return {"stage": stage, "physical_witnesses": observed, "current_minus_before": actual, "unchanged_patch": common,
            "work_for_section_only": section["work"]}


def candidate_ordinary(root, out):
    result = read(root / "RESULT.json")
    require(result["status"] == "pass" and result["models"] == 0 and result["product"]["product"]["commit"] == CANDIDATE,
            "wrong real candidate or incomplete ordinary engineering")
    lanes = {"paired": ("balanced", "light", "forward"), "reversed": ("light", "balanced", "swapped"),
             "same": ("balanced", "balanced", "same_balanced"), "foreground": ("balanced", "light", None),
             "photo_regression": ("balanced", "light", None)}
    checks = {}
    old, _, legacy = preflight_rows(root.parent / "base_001" / "paired")
    require(old["product"]["commit"] == PRODUCT, "ordinary old regression source drift")
    def matching_old(call):
        wanted = normalized(call["arguments"])
        original, = [stored[0] for stored in legacy.values() if normalized(stored[0]["arguments"]) == wanted]
        return original

    for lane, (current, before, pairing) in lanes.items():
        leaf = root / lane
        actual, custody, calls = preflight_rows(leaf)
        scope = authentic_input(leaf, current, before)
        require(actual["product"]["commit"] == CANDIDATE, "ordinary B leaf source drift")
        rows = {}
        for key, (call, live) in calls.items():
            payload = body(call)
            info = {"actual_app": live, "application_ns": call["end_ns"]-call["begin_ns"],
                    "ordinary_text_bytes": len(call["reply"]["content"][0]["text"].encode("utf-8"))}
            if lane == "foreground":
                report = payload["bilateral_change"]
                marker = read(leaf / "ACTUAL_FOREGROUND.json")
                require(marker["with_foreground"]["reference"]["object"] != marker["initial"]["reference"]["object"]
                        and marker["with_foreground"]["target"] == marker["initial"]["target"]
                        and call["reply"]["isError"] and report["status"] == "unknown" and "section_comparison" not in report
                        and payload["read_only"] and payload["writes"] == report["writes"] == 0,
                        "real foreground published numeric comparison or moved target")
                info.update(reason=report["reason"], actual_native_foremost_control=pin(leaf / "ACTUAL_FOREGROUND.json"))
            elif lane == "photo_regression":
                directory = (leaf / "review-originals").resolve(strict=True)
                images = publication({"provider_reply": call["reply"]}, scope, {item["sha256"]: item for item in custody["private_render_artifacts"]}, directory)
                info["after_exit_originals"] = {item["role"]: open_exact(item["markdown_target"], item, directory,
                    closed_ns=custody["resources_observed_released_ns"], fresh_receipt_dir=out.parent / "photo_059_after_owner_exit") for item in images}
                require(set(info["after_exit_originals"]) == {"target_angle_preview", "portrait_preview"}
                        and all(item["status"] == "opened_exact_png" for item in info["after_exit_originals"].values()),
                        "056 original link did not preserve source PNG after real teardown")
            elif key == "sections":
                require(call["arguments"]["measurement_detail"] == "sections" and not call["reply"]["isError"], "real paired section read refused or wrong scope")
                info["verified_ordinary_pair"] = verify_pair_sections(authenticate_pair(call, scope), pairing)
            else:
                endpoint = payload["opposite_eye_comparison"] if key == "current_section" else payload["bilateral_change"]
                old_call = matching_old(call)
                old_payload = body(old_call)
                old_endpoint = old_payload["opposite_eye_comparison"] if key == "current_section" else old_payload["bilateral_change"]
                require(not call["reply"]["isError"] and normalized(endpoint) == normalized(old_endpoint)
                        and "section_comparison" not in endpoint, "unrequested candidate data changed old ordinary branch")
                if key == "current_section":
                    check_sections(bound_section(call, scope), current)
                info["unchanged_ordinary_payload"] = True
            rows[key] = info
        checks[lane] = {"real_wire_and_native": rows, "owner_exit": custody["owned_exit_receipts"], "same_files_and_coordinates": custody["unchanged_before"]}
    write(out, {"status": "pass", "ordinary_models": 0, "actual_candidate": CANDIDATE, "independent_native_truth": pin(TRUTH),
                "baseline_observed_gap": pin(ROOT / "audit" / "BASELINE_059_INDEPENDENT_001.json"), "lanes": checks})


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("old", "candidate"))
    cli.add_argument("--leaf", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    {"old": old_ordinary, "candidate": candidate_ordinary}[args.phase](args.leaf, args.out)
