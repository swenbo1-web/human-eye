"""Compare baseline and candidate from identity-verified isolated installations."""
from __future__ import annotations

import argparse
from hashlib import file_digest
from importlib import import_module, util
import io
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
import unittest


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
STOCK = Path("D:/HumanEye/runs/M6-PLUGIN-PAIR-DISPLAY-ENTRY-006/candidate/PINS.json")
STOCK_SHA = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-NAME-HINT-007/audit")

TEST_NAMES = (
    "test_02_invalid_envelopes_fail_before_any_host_read",
    "test_03_one_actual_packet_reaches_real_summary_and_no_history",
    "test_04_named_exact_ties_are_stable_and_current",
    "test_07_current_capture_repeats_but_real_pair_measurement_hits_cache",
    "test_09_original_deadline_guards_before_and_after_actual_capture",
    "test_10_mcp_keeps_original_deadline_through_encoding_and_publication",
    "test_11_mcp_delivers_one_compact_text_body_without_private_payload",
    "test_13_name_id_selector_and_legacy_match_ties_partial_and_unknown",
    "test_14_selector_reuses_one_acquisition_and_keeps_coherence_check",
    "test_15_missing_and_nonexact_names_do_not_use_global_data_or_poison_reads",
    "test_16_duplicate_name_is_rejected_before_any_geometry_read",
    "test_17_replacement_and_rename_resolve_the_current_scene_each_call",
    "test_18_selector_conflicts_and_invalid_shapes_fail_before_host_reads",
    "test_19_service_rejects_selector_mismatch_in_the_same_capture_packet",
)
ENTRY = "verification.surface_nearest_entry_001.tests.test_surface_nearest_entry"
MCP = "verification.test_live_spatial_mcp.LiveSpatialMCPTests"
REGRESSIONS = (
    ("nearest", [f"{ENTRY}.SurfaceNearestEntryTests.{name}" for name in TEST_NAMES]),
    ("mcp", [f"{MCP}.{name}" for name in (
        "test_tool_list_preserves_three_tools_and_adds_bounded_goal",
        "test_explicit_session_and_object_pair_are_preserved",
        "test_arbitrary_arguments_and_code_are_rejected_before_service",
        "test_service_exception_remains_a_tool_error",
        "test_stdio_recovers_after_invalid_input_and_only_writes_json")]),
)


def pin(path):
    with path.open("rb") as f:
        return {"path": str(path), "sha256": file_digest(f, "sha256").hexdigest(),
                "bytes": path.stat().st_size}


def save(target, obj):
    with target.open("x", encoding="utf8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def load(arm, path):
    edition = json.loads(path.read_bytes())
    cmd = edition["arm"]["command_prefix"]
    launcher_path = Path(cmd[3])
    launcher_sha = edition["launcher"]["sha256"]
    if launcher_sha != pin(launcher_path)["sha256"]:
        raise ValueError("Fixed installed launcher bytes differ from pins")
    spec = util.spec_from_file_location("_audit_nearest_hint_bootstrap", launcher_path)
    launcher = util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    proof = launcher.validate_binding(expected_python=sys.executable)
    sha = proof["source_sha256"]
    if (sha != edition["source_sha256"] or proof["source_file_count"] != 145
            or (sha == STOCK_SHA) != (arm == "A")):
        raise ValueError("Invalid installed source assignment")
    sys.path[:0] = [proof["module_root"], str(PROJECT), str(HERE)]
    launcher.verify_imported_runtime(proof)
    return launcher, proof


class Recorder(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.cases[test.id()] = {"status": "pass"}

    def addFailure(self, test, exc):
        super().addFailure(test, exc)
        self.cases[test.id()] = {"status": "fail", "original": self.failures[-1][1]}

    def addError(self, test, exc):
        super().addError(test, exc)
        self.cases[test.id()] = {"status": "error", "original": self.errors[-1][1]}

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.cases[test.id()] = {"status": "skip", "reason": reason}


def group(directory, name, suite):
    log = io.StringIO()
    started = perf_counter_ns()
    result = unittest.TextTestRunner(stream=log, verbosity=2, resultclass=Recorder).run(suite)
    elapsed = perf_counter_ns() - started
    with (directory / (name + ".txt")).open("x", encoding="utf8", newline="\n") as f:
        f.write(log.getvalue())
    return {"tests": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
            "skipped": len(result.skipped), "elapsed_ns": elapsed, "cases": result.cases}


def run(arm, pins, dest):
    directory = dest / arm
    directory.mkdir(exist_ok=False)
    started = perf_counter_ns()
    receipt = {"arm": arm, "pins": pin(pins), "runner": pin(Path(__file__)), "groups": {},
               "blender_sessions": 0, "model_turns": 0}
    try:
        launcher, proof = load(arm, pins)
        receipt["identity"] = launcher.verify_imported_runtime(proof)[0]
        # Redirect the existing fake-RNA fixture to the verified installation.
        fixture = import_module("verification.test_blender_host_contracts")
        from human_eye_plugin import blender_host
        fixture._module = blender_host
        fixture.BlenderSceneHost = blender_host.BlenderSceneHost
        fixture.BlenderHostError = blender_host.BlenderHostError
        tests = import_module("test_hint")
        tests.ARM = arm
        tests.DIRECTORY = directory
        only = unittest.defaultTestLoader.loadTestsFromTestCase(tests.NearestNameHint)
        receipt["groups"]["directed"] = group(directory, "directed", only)
        save(directory / "FRAMES.json", tests.RECORDS)
        for name, roster in REGRESSIONS:
            suite = unittest.defaultTestLoader.loadTestsFromNames(roster)
            receipt["groups"][name] = group(directory, name, suite)
        _, receipt["loaded_origins"] = launcher.verify_imported_runtime(proof)
    except Exception:
        receipt["error"] = traceback.format_exc()
        print(receipt["error"], file=sys.stderr)
    receipt["total_wall_ns"] = perf_counter_ns() - started
    save(directory / "RESULT.json", receipt)
    return "error" not in receipt and receipt["groups"]["directed"]["failures"] == 0 and \
        receipt["groups"]["directed"]["errors"] == 0


def compare(dest):
    receipts = {arm: json.loads((dest / arm / "RESULT.json").read_bytes()) for arm in "AB"}
    findings, passed = [], True
    expected = {"test_tool_list_preserves_three_tools_and_adds_bounded_goal"}
    for key in ("directed", "nearest", "mcp"):
        arms = {arm: receipt["groups"][key]["cases"] for arm, receipt in receipts.items()}
        if arms["A"].keys() != arms["B"].keys():
            raise ValueError("Test roster mismatch")
        for identifier, old in arms["A"].items():
            new = arms["B"][identifier]
            agree = old == new
            allowed = identifier.rsplit(".", 1)[-1] in expected and agree and old["status"] == "fail"
            case_pass = allowed or agree and old["status"] == "pass"
            passed &= case_pass
            findings.append({"id": identifier, "group": key, "same_result": agree,
                             "original_known_failure": allowed, "A": old["status"], "B": new["status"]})
    old_frames, new_frames = [json.loads((dest / arm / "FRAMES.json").read_bytes()) for arm in "AB"]
    if old_frames.keys() != new_frames.keys():
        raise ValueError("Raw frame roster mismatch")
    old_error = old_frames["direct_name_error"]["body"]
    new_error = dict(new_frames["direct_name_error"]["body"])
    correction = new_error.pop("correction")
    frames_pass = old_error == new_error and correction["name"] == new_frames["direct_name_error"]["focal_id"]
    passed &= frames_pass
    summary = {"status": "pass" if passed else "fail", "total_per_arm": len(findings),
               "passed_per_arm": {arm: sum(row[arm] == "pass" for row in findings) for arm in "AB"},
               "known_identical_failures": sum(row["original_known_failure"] for row in findings),
               "original_name_error_unchanged_except_correction": frames_pass,
               "candidate_correction": correction, "test_results": findings,
               "sources": {arm: v["identity"]["source_sha256"] for arm, v in receipts.items()},
               "raw": {arm: pin(dest / arm / "FRAMES.json") for arm in "AB"},
               "records": {arm: pin(dest / arm / "RESULT.json") for arm in "AB"},
               "blender_sessions": 0, "model_turns": 0}
    save(dest / "RESULT.json", summary)
    print(json.dumps({k: summary[k] for k in ("status", "total_per_arm", "passed_per_arm",
                                              "known_identical_failures", "sources")}))
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("A", "B", "compare"))
    parser.add_argument("--pins", type=Path, default=STOCK)
    parser.add_argument("--dest", type=Path, default=RAW / "attempt_001")
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    result = compare(args.dest) if args.phase == "compare" else run(args.phase, args.pins, args.dest)
    raise SystemExit(0 if result else 1)
