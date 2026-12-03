"""Rebind the two recorded sign mistakes to the original product and actual model input."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from consumer070 import ROOT, model_receipts, need, pin, put, read


def replay(root, destination):
    rows = {}
    for slot in ("s01", "s02"):
        leaf = root / slot
        contract = read(leaf/"RESULT.json")
        actual = model_receipts(leaf)["actual_model_input_two_native_measurements"]
        measured, = [row for row in actual if row["shape"].get("center_recess_mm") is not None]
        previous, = contract["actual_input_audit"]["actual_model_input_two_native_measurements"]
        need(measured["shape"] == previous["shape"], "Restored App input differs from sealed 069 receipt")
        value = measured["shape"]["center_recess_mm"]
        final = leaf / "turn_1/FINAL.txt"
        said = final.read_text(encoding="utf-8")
        need(value < 0 and any(word in said for word in ("内凹","内收")) and "0.252" in said,
             "The actual earlier answer did not reproduce the registered sign mistake")
        rows[slot] = {"original_result": pin(leaf/"RESULT.json"), "actual_answer":pin(final),
                      "original_input_receipt": measured,
                      "expected_direction": "outward", "expected_positive_magnitude_mm": abs(value),
                      "expected_reference": "the line joining both measured endpoints",
                      "observed_answer_direction": "inward", "check": "inconsistent"}
    put(destination, {"scope": "Same existing 069 native tool receipts written to the actual models, zero new turns",
                      "cases": rows})


def verify_reader(previous, reader, output):
    spec = spec_from_file_location("scoped_shading_chord070", reader)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    documented = {}
    for slot, case in read(previous)["cases"].items():
        recorded = case["original_input_receipt"]["shape"]
        result = module.chord_reading(recorded)
        chord = result["chord_comparison"]
        need(chord["direction"] == case["expected_direction"]
             and chord["magnitude_mm"] == case["expected_positive_magnitude_mm"]
             and chord["coverage"]["verified_samples"] == 3
             and chord["coverage"]["interval_between_samples"] == "unknown"
             and result["center_recess_mm"] == recorded["center_recess_mm"]
             and result["target_depth_mm"] == recorded["target_depth_mm"]
             and bool(chord["reference"]), "Direction field omitted the exact meaning of the prior mistake")
        documented[slot] = result
    controls = {}
    synthetic = (("positive","inward",.252,3), ("negative","outward",-.252,3),
                 ("zero","within_resolution",0.,3), ("negative_noise","within_resolution",-.001,3),
                 ("positive_noise","within_resolution",.001,3), ("incomplete","unknown",-.252,2),
                 ("occluded","unknown",None,0))
    for label, direction, numeric, count in synthetic:
        before = {"status": "measured" if numeric is not None else "unknown", "center_recess_mm": numeric,
                  "samples": [{"index": i} for i in range(count)], "target_depth_mm": None}
        result = module.chord_reading(before)
        reading = result["chord_comparison"]
        need(result["center_recess_mm"] == numeric and reading["direction"] == direction
             and reading["magnitude_mm"] == (None if direction == "unknown" else abs(numeric)),
             "Signed metric or direction is inconsistent on a frozen branch control")
        controls[label] = result
    put(output, {"original_replay": pin(previous), "reader_source": pin(reader), "actual_prior_inputs": documented,
                 "synthetic_formatter_branch_checks": controls,
                 "status": "pass", "geometry_replayed_in_live_blender": False, "actual_model_turns": 0})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--original-output", type=Path, default=ROOT/"PRIOR_SIGN_REPLAY.json")
    cli.add_argument("--implementation", type=Path)
    cli.add_argument("--implementation-output", type=Path, default=ROOT/"CHORD_READER_REPLAY.json")
    args = cli.parse_args()
    previous = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/consumer/app_formal_001")
    if args.implementation:
        verify_reader(args.original_output, args.implementation, args.implementation_output)
    else:
        args.original_output.parent.mkdir(exist_ok=True, parents=True)
        replay(previous, args.original_output)
