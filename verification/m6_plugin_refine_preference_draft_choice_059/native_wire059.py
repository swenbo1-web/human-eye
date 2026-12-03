"""Rebind the independent 059 geometry to saved ordinary App/provider replies."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_section_crest_058"))
from real_section058 import at, native_source, numeric, evidence, Wire, BOUNDED
from geometry059 import ROOT, LAYOUT, assets, pin, put, read, require


def measured_eye(actual, expected, arrays):
    require(actual["status"] == "measured" and numeric(actual["center_sag_mm"], expected["center_sag_mm"]), "ordinary center mismatched")
    center = native_source(actual["center_source"], expected["center"], arrays)
    maximal = actual["nasal_half_maximum"]
    locus = expected["nasal_half_maximum"]
    require(maximal["status"] == "measured" and maximal["unique"] == locus["unique"]
            and locus["location"] == [maximal["location"]], "ordinary maximum scope differs")
    maximum = at(maximal, locus["positions"][0]["locations"][0], arrays)
    crest = actual["nasal_crest"]
    if expected["interior_peak"]["status"] != "verified_at_maximum":
        require(crest == {"status": "unknown", "reason": "maximum_at_center_boundary"},
                "boundary maximum was presented as a verified interior crest")
        return {"center": center, "maximum": maximum, "verified_interior": False}
    sides = expected["interior_peak"]["two_sided_relief"][0]
    require(crest["status"] == "measured" and crest["source"] == maximal["source"],
            "verified interior crest did not preserve maximum's native address")
    flanks = {}
    for key, exact in (("toward_nose","nasal_side"), ("toward_center","center_side")):
        probe = crest["flanks"][key]
        require(probe["drop_mm"] > .008 and
                numeric(probe["drop_mm"], locus["height_mm"] - sides[exact]["height_mm"]),
                "separate two-direction relief proof changed")
        flanks[key] = at(probe, sides[exact], arrays)
    return {"center": center, "maximum": maximum, "verified_interior": True, "flanks": flanks}


def aligned(body, truth, fixed, ordinary_source):
    pair = body["bilateral_change"]
    binding = pair["binding"]
    mapping = (binding["before_stage"], binding["current_stage"])
    layout = next(name for name, stages in LAYOUT.items() if mapping == stages)
    number = truth["comparisons"][layout]
    require(body["status"] == "reviewed" and body["read_only"] and body["writes"] == pair["writes"] == 0
            and body["preview_ref"] == "current" and pair["status"] == "sampled"
            and binding["frame"] == truth["protection"]["frame"],
            "ordinary paired source not a measured read-only frozen pose")
    for role, stage in zip(("before", "current"), mapping, strict=True):
        frozen = truth["native_source_pins"][stage]
        require(binding[role + "_file_sha256"] == frozen["source"]["sha256"]
                and binding[role + "_native_sha256"] == frozen["array"]["sha256"],
                "ordinary section labels do not identify exact frozen saved sources")
    scope = pair["patch"]["common"]
    goal = number["patch"]
    require(pair["patch"]["status"] == goal["whole_patch_status"]
            and scope["total"] == goal["nominal_total"] and scope["valid"] == goal["common_valid"]
            and scope["missing_same_layer_or_visibility"] == goal["missing_same_layer"]
            and scope["missing_same_row_endpoints"] == goal["missing_row_ends"]
            and pair["patch"]["nominal"] == {"closer": goal["improved"], "farther": goal["worse"],
                                              "within_numeric_resolution": goal["within_resolution"]},
            "ordinary paired domain or nominal counts changed")
    subsection = pair["section_comparison"]
    require(subsection["status"] == "measured" and subsection["width_mm"] == 7.0
            and subsection["numeric_resolution_mm"] == truth["resolution_mm"],
            "ordinary paired half-sections did not return the expected 7 mm chord")
    actual_delta = subsection["current_minus_before"]
    expected_delta = {"target_excess_sag_mm": number["center_excess_sag_delta_mm"],
                      "nasal_maximum_absolute_gap_mm": number["height_gap_delta_mm"],
                      "target_nasal_maximum_height_mm": number["nasal_half_maxima_delta_mm"]["target"]}
    require(actual_delta.keys() == expected_delta.keys() and all(numeric(actual_delta[k], v) for k,v in expected_delta.items())
            and (layout not in ("same_light", "same_balanced") or all(value == 0. for value in actual_delta.values())),
            "role direction or exact same-state zeros changed")
    measurements = {}
    for role, stage in zip(("before", "current"), mapping, strict=True):
        record = subsection[role]
        expectation = truth["stages"][stage]
        require(numeric(record["target_excess_sag_mm"], expectation["center_excess_sag_mm"])
                and numeric(record["nasal_maximum_absolute_gap_mm"], expectation["height_gap_toward_other_mm"]),
                "ordinary bilateral center or height gap differs from independent readback")
        eyes = {eye: measured_eye(record[eye], expectation["both_eyes"][eye], fixed[stage][1])
                for eye in ("target", "reference")}
        if stage == "balanced":
            require(record["target"]["nasal_half_maximum"]["source"] == ordinary_source,
                    "exact earlier 052 shared-edge sample changed")
        measurements[role] = {"stage": stage,
                              "center_excess_sag_mm":record["target_excess_sag_mm"],
                              "height_gap_mm":record["nasal_maximum_absolute_gap_mm"], "eyes":eyes}
    require(pair["source_work"]["current_native_scene_captures"] == 1
            and pair["source_work"]["before_native_scene_captures"] == 0,
            "paired sections did not reuse one authenticated native endpoint assembly")
    return layout, {"binding": binding, "changes": actual_delta, "measurement_proof": measurements,
                    "section_work": subsection["work"], "ordinary_work":pair["work"],
                    "ordinary_read_wall_ns":pair["source_work"]["wall_ns"], "common_scope":scope}


def check_raw(generation, out):
    raw = ROOT / "preflight" / generation
    original = ROOT / "geometry/DRAFT_TRUTH_001.json"
    fixed = assets()
    truth = read(original)
    history, historic_trace = Wire(BOUNDED / "ordinary/candidate_001").match("BALANCED_OPPOSITE_EYE")
    ordinary_source = history["body"]["opposite_eye_comparison"]["section"]["target"]["nasal_crest"]["source"]
    completed, negatives, optional = {}, [], []
    for leaf in sorted(raw.iterdir()):
        receipt_path = leaf / "RESULT.json"
        if not receipt_path.is_file():
            continue
        receipt = read(receipt_path)
        if "direct_wire" not in receipt:
            continue
        for ordinal in range(1, len(receipt["direct_wire"]["calls"])+1):
            args, body, tape = evidence(leaf, ordinal)
            pair = body.get("bilateral_change", {})
            if args.get("measurement_detail") != "sections":
                require("section_comparison" not in pair, "existing ordinary operation grew section data")
                optional.append({"slot":leaf.name, "ordinal":ordinal, "wire":tape,
                                 "args":args,"status":body.get("status")})
                continue
            if pair.get("section_comparison", {}).get("status") == "measured":
                layout, accepted = aligned(body, truth, fixed, ordinary_source)
                require(layout not in completed, "multiple engineering section observations used the same frozen positive")
                completed[layout] = {"slot":leaf.name,"ordinal":ordinal,"actual":tape,**accepted}
                continue
            require("current_minus_before" not in pair or not pair["current_minus_before"],
                    "unknown source result yielded numeric difference")
            sections = pair.get("section_comparison", {})
            require(not sections.get("current_minus_before"), "unknown source result filled a paired recommendation fact")
            unknown = pair.get("reason") or body.get("error") or body.get("reason") or sections.get("reason")
            require(unknown or body.get("status") in ("unknown","error"), "missing reason for incomplete section")
            negatives.append({"slot":leaf.name, "ordinal":ordinal, "reason":unknown,"status":body["status"],"actual":tape})
    require({"forward", "swapped"} <= completed.keys() and bool(completed.keys() & {"same_light","same_balanced"})
            and any(row["status"] == "unknown" for row in negatives), "ordinary required pair/same/unknown evidence incomplete")
    put(out, {"status":"pass","source_truth":pin(original), "ordinary_historic_balanced_control":historic_trace,
              "real_section_replies":completed,"source_refusals":negatives,"unchanged_optional_operations":optional,
              "zero_new_app_blender_model_invocations_by_audit":True})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", default="candidate_001")
    cli.add_argument("--out", type=Path, default=ROOT / "geometry/ORDINARY_SECTION_REBIND_001.json")
    opts = cli.parse_args()
    check_raw(opts.generation, opts.out)
