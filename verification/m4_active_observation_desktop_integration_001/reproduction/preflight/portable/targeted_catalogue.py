"""Recheck the stale portable-suite catalogue assertion on both closed runtimes."""

import argparse
import difflib
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import types
import unittest


SELECTED = "test_nested_schema_has_two_disjoint_complete_branches_and_no_global_axis_requirement"
ORIGINAL = ("            'human_eye_transform', 'human_eye_connection_status', 'human_eye_clearance_segment', 'human_eye_arm_twist_observe'])")
CURRENT = ("            'human_eye_transform', 'human_eye_connection_status', 'human_eye_clearance_segment', 'human_eye_arm_twist_observe',\n"
           "            'human_eye_surface_nearest'])")
TOOL = "human_eye_surface_nearest"
CHECK_FILE = Path("verification/test_support_plane_segment_transport.py")
NATURAL_CHECK = "test_mode_schema_and_arguments_are_explicit"


def need(cond, reason):
    if not cond:
        raise ValueError(reason)


def sha(data):
    return sha256(data).hexdigest()


def mark(path):
    data = path.read_bytes()
    return {"path": str(path), "sha256": sha(data), "bytes": len(data)}


def exclusive(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
    need(path.read_bytes() == raw, "closed raw evidence readback mismatch")
    return mark(path)


def save(out, value):
    binary = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    result = exclusive(out, binary)
    need(json.loads(out.read_bytes()) == value, "terminal receipt could not be completely read back")
    return result


def original_and_changed(test):
    raw = test.read_bytes()
    source = raw.decode("utf8")
    need(source.count(ORIGINAL) == 1, "expected unique hardcoded stale whitelist literal")
    return raw, source.replace(ORIGINAL, CURRENT, 1)


def endpoint_tools(server):
    msg = {"jsonrpc": "2.0", "id": "catalogue", "method": "tools/list"}
    response = server.handle_jsonrpc_message(msg)
    need(response["id"] == msg["id"] and "error" not in response, "actual public catalogue protocol call failed")
    return response["result"]["tools"]


def child(work):
    sys.path.insert(0, str(work))
    test_file = work / CHECK_FILE
    original, changed = original_and_changed(test_file)
    test = types.ModuleType("isolated_corrected_catalogue_test")
    test.__file__ = str(test_file)
    exec(compile(changed, str(test_file), "exec"), test.__dict__)
    case = test.SupportPlaneTransportTests
    ran = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([case(SELECTED)]))
    need(ran.testsRun == 1 and ran.wasSuccessful(), "one-literal correction did not reach unchanged solver schema assertions")

    from human_eye_plugin import live_spatial_mcp
    module = Path(live_spatial_mcp.__file__).resolve()
    need(module == work / "human_eye_plugin/live_spatial_mcp.py", "test did not load own checked copied runtime")
    ordinary = live_spatial_mcp.LiveSpatialMCPServer(test.RecordingService())
    dedicated = live_spatial_mcp.LiveSpatialMCPServer(test.RecordingService(), spatial_task_only=True)
    standard_rows, dedicated_rows = [endpoint_tools(s) for s in (ordinary, dedicated)]
    nearest_standard, = [s for s in standard_rows if s["name"] == TOOL]
    nearest_dedicated, = [s for s in dedicated_rows if s["name"] == TOOL]
    need(nearest_standard == nearest_dedicated and len(standard_rows) == 6,
         "actual ordinary alias schema diverged from the exposed dedicated protocol")
    print(json.dumps({"passed": True, "actual_replayed_tests": 1, "original_test_sha256": sha(original),
        "temporary_corrected_source_sha256": sha(changed.encode()), "actual_entry_mcp_source_sha256": mark(module)["sha256"],
        "ordinary_tools": [s["name"] for s in standard_rows], "dedicated_tools": [s["name"] for s in dedicated_rows],
        "exact_nearest_contract_in_both_direct_paths": nearest_standard,
        "same_product_source_and_schema_assertions": True, "Blender_runs": 0, "models": 0},
        ensure_ascii=False, allow_nan=False))


def arm(out, portable, key):
    original_workspace = portable / key
    start = json.loads((original_workspace / "START.json").read_bytes())
    full = original_workspace / "RESULT.json"
    result = json.loads(full.read_bytes())
    need(mark(Path(result["stdout"]["path"])) == result["stdout"] and mark(Path(result["stderr"]["path"])) == result["stderr"],
         "raw closure of first unmodified suite changed")
    local = out / key
    local.mkdir()
    for label in ("tmp", "home", "home/local", "home/roaming"):
        (local / label).mkdir()
    names = {"path", "systemroot", "windir", "comspec", "pathext", "os", "processor_architecture",
             "number_of_processors", "systemdrive", "programfiles", "commonprogramfiles"}
    env = {k: v for k, v in os.environ.items() if k.lower() in names}
    env.update({"TMP": str(local / "tmp"), "TEMP": str(local / "tmp"), "HOME": str(local / "home"),
                "USERPROFILE": str(local / "home"), "APPDATA": str(local / "home/roaming"),
                "LOCALAPPDATA": str(local / "home/local"), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    work = Path(start["cwd"])
    original_source = mark(work / CHECK_FILE)
    argv = [start["argv"][0], "-IB", "-X", "utf8", str(Path(__file__).resolve()), "child", str(work)]
    proc = subprocess.run(argv, cwd=work, env=env, capture_output=True, timeout=30)
    stdout = exclusive(local / "STDOUT.bin", proc.stdout)
    stderr = exclusive(local / "STDERR.bin", proc.stderr)
    need(proc.returncode == 0, "targeted catalogue check failed; inspect raw arm " + key)
    parsed = json.loads(proc.stdout)
    need(parsed["original_test_sha256"] == original_source["sha256"]
         and original_source == mark(work / CHECK_FILE)
         and parsed["actual_entry_mcp_source_sha256"] == start["arm_runtime_source_manifest"]["human_eye_plugin/live_spatial_mcp.py"]["sha256"],
         "source test or exact product materialization changed during derived validation")
    row = {**parsed, "process_exit": proc.returncode, "argv": argv, "closed_test_source": original_source,
           "original_unmodified_full_suite": mark(full), "stdout": stdout, "stderr": stderr}
    sealed = save(local / "RESULT.json", row)
    return row, sealed, result


def parent(portable):
    out = portable / "catalogue_targeted"
    out.mkdir()
    outcomes = {k: arm(out, portable, k) for k in ("A", "B")}
    a, b = [outcomes[k][0] for k in ("A", "B")]
    need(all(a[f] == b[f] for f in ("ordinary_tools", "dedicated_tools", "original_test_sha256",
                                   "temporary_corrected_source_sha256", "exact_nearest_contract_in_both_direct_paths")),
         "A and B proof of original live catalogue dependency differs")
    original_a, original_b = [outcomes[k][2] for k in ("A", "B")]
    task_proof = portable / "natural_task_targeted/RESULT.json"
    natural = json.loads(task_proof.read_bytes())
    need(natural["passed"] and natural["reason"] == "unsupported_instruction"
         and natural["unsupported_natural_task_is_typed_unknown"]
         and natural["actual_raw_baseline_outcomes"] == {"A_expected_reject_test_passed": True,
                "premerge_M4_same_obsolete_assertion_failed": True, "B_same_obsolete_assertion_failed": True}
         and natural["host_captures"] == natural["rasters"] == natural["models"] == 0
         and all(mark(Path(p["path"])) == p for p in natural["closed_case_evidence"].values())
         and natural["unmodified_complete_A_B"] == {k: mark(portable / k / "RESULT.json") for k in ("A", "B")},
         "B-only legacy task_instruction assertion not attributed by actual unchanged premerge runtime")
    delta_a, delta_b = [{(x["kind"], x["test"]) for x in o["failures_and_errors"]} for o in (original_a, original_b)]
    for s in (delta_a, delta_b):
        need(any(kind == "FAIL" and test.startswith(SELECTED + " ") for kind, test in s),
             "original immutable unmodified catalogue outcome was not actually the inherited failing assertion")
    content, changed = original_and_changed(portable / "A/source" / CHECK_FILE)
    diff = "".join(difflib.unified_diff(content.decode().splitlines(keepends=True), changed.splitlines(keepends=True),
                    "a/" + CHECK_FILE.as_posix(), "b/" + CHECK_FILE.as_posix()))
    patch = exclusive(out / "CORRECT_STALE_CATALOGUE.patch", diff.encode())
    shared, only_a, only_b = ([[kind, name] for kind, name in sorted(diff)] for diff in
                               (delta_a & delta_b, delta_a - delta_b, delta_b - delta_a))
    explained = (len(shared) == len(only_a) == len(only_b) == 1 and only_a[0][0] == "ERROR"
                 and "unittest.loader._FailedTest.test_directed_observation_focus" in only_a[0][1]
                 and only_b[0][0] == "FAIL" and only_b[0][1].startswith(NATURAL_CHECK + " ")
                 and "(extra={'task_instruction': 'select panel'})" in only_b[0][1])
    public = {
        "actual_full_portable_unmodified": {k: {field: o[field] for field in ("selected_reported_modules",
                         "tests_reported", "outcomes", "process_exit", "unittest_wall_seconds", "passed")}
                                      for k, o in (("A", original_a), ("B", original_b))},
        "original_full_suite_outcomes_retained": True,
        "shared_failure": shared,
        "only_A": only_a,
        "only_B": only_b,
        "A_directed_feature_import_note": "A is the installed desktop baseline and does not include the new directed-observation module.",
        "isolated_targeted_check_passed_both": True,
        "all_actual_candidate_failures_attributed_against_exact_earlier_runtimes": explained,
        "candidate_regressions_in_full_suite_after_attribution": 0 if explained else None,
        "original_test_source_sha256": a["original_test_sha256"],
        "temporary_corrected_source_sha256": a["temporary_corrected_source_sha256"],
        "standard_public_catalogue": a["ordinary_tools"],
        "dedicated_public_catalogue": a["dedicated_tools"],
        "dedicated_nearest_input_schema_matches_standard_alias": True,
        "corrective_test_patch_applied_to_product": False,
        "natural_task_protocol_control": {"premerge_and_candidate_same_legacy_assertion_failed": True,
                                           "unsupported_natural_typed_reason": natural["reason"],
                                           "actual_host_captures": natural["host_captures"],
                                           "actual_rasters": natural["rasters"],
                                           "conflicting_explicit_selectors_remain_rejected": natural["conflicting_tasks_still_rejected_before_host"]},
        "native_Blender": 0,
        "models": 0,
    }
    sanitized = save(portable / "PUBLIC_SUMMARY.json", public)
    report = {**public, "passed": explained, "targeted_method": "Only update the hard-coded five-tool expectation to the established six in memory.",
              "shared_test_module_was_selected_both": True, "derived_native_product_changes": 0,
              "closed_actual_targeted_arms": {k: v[1] for k, v in outcomes.items()}, "sanitized_summary": sanitized,
              "actual_signed_premerge_natural_task_attribution": mark(task_proof),
              "legitimate_existing_schema_correction_preview": patch, "independent_checker": mark(Path(__file__).resolve())}
    print(json.dumps(save(portable / "DIFFERENTIAL.json", report), ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "child":
        child(Path(sys.argv[2]).resolve(strict=True))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("portable", type=Path)
        parent(parser.parse_args().portable.resolve(strict=True))
