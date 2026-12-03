"""Independently bind ordinary 049 replies to stage identities and the 048 native oracle."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049")
ORACLE = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
STAGES = ("base", "subtle", "light")
TOOL = "human_eye_local_refine"
TOLERANCE_MM = .008


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as source:
        return {"path": str(path), "sha256": file_digest(source,"sha256").hexdigest(), "bytes": path.stat().st_size}


def jsonl(path):
    return {row["id"]: row for row in map(json.loads, path.read_bytes().splitlines()) if "id" in row}


def from_wire(leaf, tag):
    file = leaf/(tag+".json")
    record = read(file)
    tx, rx = (jsonl(leaf/"production"/name) for name in ("TX.jsonl", "RX.jsonl"))
    request, = [row for row in tx.values() if row["method"] == "tools/call"
                and row["params"]["name"] == record["tool"] and row["params"]["arguments"] == record["args"]]
    response = rx[request["id"]]["result"]
    part, = response["content"]
    assert part["type"] == "text" and json.loads(part["text"]) == record["body"]
    assert response["isError"] == record["is_error"]
    clock_path = Path(record["clock"]["path"])
    assert pin(clock_path) == record["clock"]
    clock = read(clock_path)
    return record, {"receipt": pin(file), "id": request["id"], "wall_ns": clock["received_ns"]-clock["start_ns"],
                    "tx_bytes": clock["tx_bytes"], "rx_bytes": clock["rx_bytes"]}


def near(actual, expected):
    difference = abs(float(actual)-float(expected))
    assert difference <= TOLERANCE_MM, (actual, expected, difference)
    return difference


def check_stage(leaf, state, expected, detail, source_file):
    record, cost = from_wire(leaf, "OPPOSITE_EYE")
    shell = record["body"]
    assert not record["is_error"] and shell["status"] == "reviewed" and shell["preview_ref"] == "current"
    assert shell["read_only"] and shell["writes"] == 0
    comparison = shell["opposite_eye_comparison"]
    assert comparison["status"] == "measured" and comparison["writes"] == 0 and not comparison["requests_further_edit"]
    binding = comparison["binding"]
    assert binding["stage"] == state and binding["file_sha256"] == source_file
    assert (binding["reference_ref"] == record["args"]["reference_ref"]
            and binding["session_id"] == record["args"]["session_id"])
    section = comparison["section"]
    profiles, cover = expected["profiles"], expected["patch"]
    assert section["status"] == "measured" and section["width_mm"] == 7
    errors = {
        "excess": near(section["target_excess_sag_mm"], profiles["nominal_target_excess_sag_mm"]),
        **{side: near(section[side]["center_sag_mm"], profiles[side]["center_sag_mm"])
           for side in ("reference", "target")},
    }
    crest = section["target"]["nasal_crest"]
    errors["nose_side_crest"] = near(crest["outward_above_own_chord_mm"],
                                    profiles["target"]["maximum_outward_above_own_chord_mm"])
    errors["nose_side_crest_position"] = near(crest["offset_from_center_mm"], detail["peak_toward_temple_offset_mm"])
    assert crest["status"] == "measured" and crest["offset_from_center_mm"] < 0
    patch = comparison["patch"]
    assert patch["status"] == "unknown" and patch["reason"] == "insufficient_common_coverage"
    assert patch["valid"] == cover["both_rowchord_certified"] == 251 and patch["total"] == 377
    assert len(patch["paired_valid_rows"]) == 13 and sum(row[1] for row in patch["paired_valid_rows"]) == patch["valid"]
    u = comparison["registration_uncertainty"]
    assert u["status"] == "sampled" and u["qualified"] == u["tested"] == 281
    sampled = u["target_excess_sag_sampled_mm"]
    first = profiles["observed_25_alignment_variants_with_numerical_pad_mm"]
    corners = detail["all_frozen_anchor_corner_samples_with_numerical_pad_mm"]
    assert len(sampled) == 2
    errors["sensitivity_lower"] = near(sampled[0], min(first[0], corners[0]))
    errors["sensitivity_upper"] = near(sampled[1], max(first[1], corners[1]))

    receipt = read(leaf/"RESULT.json")
    assert receipt["status"] == "readback_complete" and receipt["actual_edit_attempts"] == receipt["save_calls"] == 0
    original, after = (receipt[key] for key in ("unchanged_before","unchanged_after"))
    assert original["probe"] == after["probe"] and original["scope"] == after["scope"]
    assert original["delivery_files"] == after["delivery_files"] == []
    assert original["arrays"]["sha256"] == after["arrays"]["sha256"]
    owner = read(leaf/"OWNER_EXIT.json")
    assert owner["status"] == "pass" and owner["process_reaped"] and not owner["released_port"]["any_listener"]
    closed = read(leaf/"production/CLOSED.json")
    assert closed["reader_closed"] and closed["exit_code"] == 0 and not closed["forced"]
    controls = {}
    for tag in ("MISSING_OPPOSITE_REFERENCE", "WRONG_OPPOSITE_REFERENCE", "FOREIGN_OPPOSITE_SESSION",
                "STALE_OPPOSITE_REFERENCE"):
        if not (leaf/(tag+".json")).is_file():
            continue
        negative, elapsed = from_wire(leaf, tag)
        refused = negative["body"]
        assert refused["status"] == "unknown" and refused["writes"] == 0 and negative["is_error"]
        value = refused["opposite_eye_comparison"]
        assert value["section"]["status"] == value["patch"]["status"] == "unknown"
        assert "target_excess_sag_mm" not in value["section"]
        controls[tag] = {**elapsed, "reason": value["reason"], "is_error": negative["is_error"]}
    return {"stage": state, "query": cost, "errors_mm": errors, "eye_center_sags_mm": {
                side: section[side]["center_sag_mm"] for side in ("reference", "target")},
            "target_excess_sag_mm": section["target_excess_sag_mm"], "nose_side_crest": crest,
            "coverage": patch["coverage"], "sampled_uncertainty_mm": sampled, "stale_and_unknown": controls,
            "isolated_slot_wall_ns": receipt["total_ns"], "protected_native_arrays_equal": True,
            "registration": comparison["registration"], "file_sha256": source_file,
            "source_geometry_sha256": binding["evaluated_geometry_sha256"]}


def main(generation, destination):
    source = ORACLE/"registration/MEASUREMENT.json"
    detail = ORACLE/"registration/DETAIL.json"
    expected, ranges = read(source)["stages"], read(detail)["stages"]
    inputs = read(ORACLE/"INPUTS.json")["inputs"]
    path = ROOT/"ordinary"/generation
    results = {stage: check_stage(path/stage, stage, expected[stage], ranges[stage], inputs[stage]["sha256"])
               for stage in STAGES}
    assert len({row["source_geometry_sha256"] for row in results.values()}) == 3
    assert {tag for v in results.values() for tag in v["stale_and_unknown"]} == {
        "MISSING_OPPOSITE_REFERENCE","WRONG_OPPOSITE_REFERENCE","FOREIGN_OPPOSITE_SESSION","STALE_OPPOSITE_REFERENCE"}
    result = {"status": "pass", "sequence": generation, "fixed_048_oracle": pin(source),
              "fixed_sensitivity_checks": pin(detail), "tolerance_mm": TOLERANCE_MM, "stages": results}
    write(destination, result)


def check_foreground(generation, destination):
    path = ROOT/"ordinary"/generation
    results = {}
    for hidden, visible in (("target","reference"), ("reference","target")):
        leaf = path/hidden
        record, cost = from_wire(leaf, "OPPOSITE_EYE")
        actual = read(leaf/"PHYSICAL_WITNESS.json")
        shape = read(leaf/"RESULT.json")
        before, with_panel = (actual[key] for key in ("initial","with_foreground"))
        assert actual["status"] == "pass" and not actual["disk_saved"]
        assert before[visible] == with_panel[visible]
        assert before[hidden]["object"] == before[visible]["object"] != with_panel[hidden]["object"]
        assert all(row["hit"] for row in (*before.values(), *with_panel.values()))
        body = record["body"]
        section = body["opposite_eye_comparison"]["section"]
        assert record["is_error"] and body["status"] == "unknown" and body["writes"] == 0
        assert section["status"] == "unknown" and "target_excess_sag_mm" not in section
        assert section[hidden]["status"] == "unknown" and section[hidden]["reason"] == "foreign_first_layer"
        assert section[visible]["status"] == "measured"
        assert (shape["unchanged_before"]["arrays"]["sha256"] == shape["unchanged_after"]["arrays"]["sha256"]
                and shape["unchanged_before"]["scope"] == shape["unchanged_after"]["scope"] is None
                and shape["actual_edit_attempts"] == shape["save_calls"] == 0)
        owner = read(leaf/"OWNER_EXIT.json")
        assert owner["process_reaped"] and not owner["released_port"]["any_listener"]
        closed = read(leaf/"production/CLOSED.json")
        assert closed["reader_closed"] and not closed["forced"] and closed["exit_code"] == 0
        results[hidden] = {"affected_section": section[hidden], "unaffected_section": section[visible],
                           "cost": cost, "lifecycle_ns": shape["total_ns"], "native_witness": pin(leaf/"PHYSICAL_WITNESS.json")}
    write(destination, {"status": "pass", "generation": generation, "foreground_cases": results})


def write(destination, result):
    with destination.open("x", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--foreground", action="store_true")
    args = parser.parse_args()
    if args.foreground:
        check_foreground(args.generation, args.destination)
    else:
        main(args.generation, args.destination)
