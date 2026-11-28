"""Run focused existing tests against each fixed installed source generation."""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from time import perf_counter_ns
import unittest

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare import CANDIDATE, HERE, RAW, STOCK, STOCK_PIN, WORKTREE, checked, pin, read, require, save


TESTS = {
    "verification.test_live_spatial_mcp.LiveSpatialMCPTests": (
        "test_initialize_is_read_only_and_matches_supported_protocol",
        "test_tool_list_preserves_three_tools_and_adds_bounded_goal",
        "test_legacy_six_tools_unchanged",
        "test_observe_delivers_native_png_without_duplicate_base64",
        "test_process_default_session_is_stable_across_observe_and_transform",
        "test_explicit_session_and_object_pair_are_preserved",
        "test_overview_is_usable_but_blocked_observation_is_error",
        "test_status_only_calls_status",
        "test_arbitrary_arguments_and_code_are_rejected_before_service",
        "test_service_exception_remains_a_tool_error",
        "test_notifications_do_not_run_actions_or_receive_responses",
        "test_invalid_requests_and_params_have_protocol_errors",
        "test_stdio_recovers_after_invalid_input_and_only_writes_json",
    ),
    "verification.test_task_query.TaskQueryTests": (
        "test_pair_analytic_axis_and_scalar_semantics",
        "test_only_one_pair_and_warm_cache_reuses_current_geometry",
        "test_strict_orthogonal_witness_keeps_independent_distance_and_direction",
        "test_same_object_pair_is_field_unknown",
    ),
    "verification.test_selected_task_query.SelectedTaskQueryTests": (
        "test_service_uses_one_selected_capture_and_original_facts",
        "test_name_and_id_keep_equal_facts_and_bind_raw_syntax",
        "test_duplicate_selectors_capture_one_and_preserve_pair_unknown",
        "test_selected_requires_scope_identity_and_exact_binding_coverage",
        "test_captured_selectors_cannot_be_reused_for_a_different_query",
    ),
    "verification.m4_surface_scan_001.tests.test_surface_scan.SurfaceScanTests": (
        "test_query_contract_and_binary64_normalization",
        "test_equal_and_adjacent_thresholds_use_exact_distance_key",
        "test_tiny_distance_and_huge_threshold_avoid_float_square",
        "test_zero_touching_and_strict_bound_exclusion",
        "test_cache_hit_is_free_under_zero_new_work_cap",
        "test_delivery_budget_reports_all_measurements_and_actual_delivery",
        "test_unknown_witness_preserves_exact_match_without_inventing_points",
        "test_request_checkpoint_propagates_at_final_publication",
    ),
}


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rows = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.rows.append({"id": test.id(), "status": "pass"})

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.rows.append({"id": test.id(), "status": "fail", "traceback": self.failures[-1][1]})

    def addError(self, test, err):
        super().addError(test, err)
        self.rows.append({"id": test.id(), "status": "error", "traceback": self.errors[-1][1]})


def run_tests(source_ref, plan_ref, output):
    plan = read(checked(plan_ref))
    source = read(checked(source_ref))
    launcher = checked(source["launcher"])
    spec = importlib.util.spec_from_file_location("pair_display_installed_entry", launcher)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    proof = module.validate_binding(expected_python=sys.executable)
    require(proof["source_sha256"] == source["source_sha256"], "Wrong installed regression generation")
    sys.path[:0] = [proof["module_root"], str(WORKTREE)]
    identity = module.verify_imported_runtime(proof)
    for item in plan["test_sources"]:
        checked(item)
    loader = unittest.TestLoader()
    tests = loader.loadTestsFromNames(plan["order"])
    require(not loader.errors, "\n".join(loader.errors))
    began = perf_counter_ns()
    result = unittest.TextTestRunner(verbosity=2, resultclass=Result).run(tests)
    elapsed = perf_counter_ns() - began
    module.verify_imported_runtime(proof)
    require([row["id"] for row in result.rows] == plan["order"], "Existing regression roster changed")
    save(output, {"source": source_ref, "plan": plan_ref, "identity": identity,
                  "tests_ns": elapsed, "tests": result.rows})


def plan_path(root):
    return root / "PLAN.json"


def arm_path(root, arm):
    return root / f"{arm}.json"


def freeze_plan(root):
    return save(plan_path(root), {
        "runner": pin(HERE / "regressions.py"),
        "test_sources": [pin(WORKTREE.joinpath(*suite.split(".")[:-1]).with_suffix(".py")) for suite in TESTS],
        "order": [f"{suite}.{method}" for suite, methods in TESTS.items() for method in methods],
    })


def parent(root, arm):
    plan = pin(plan_path(root)) if plan_path(root).exists() else freeze_plan(root)
    require(read(checked(plan))["runner"] == pin(HERE / "regressions.py"), "Regression runner changed")
    stock = pin(STOCK)
    require(stock["sha256"] == STOCK_PIN, "002 installation pin changed")
    stock_doc = read(STOCK)
    python = Path(stock_doc["dependency_python"]).resolve(strict=True)
    source_path = STOCK if arm == "A" else CANDIDATE
    output = arm_path(root, arm)
    require(not output.exists(), "Regression arm already consumed")
    command = [str(python), "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), "child",
               str(source_path), str(plan_path(root)), str(output)]
    began = perf_counter_ns()
    done = subprocess.run(command, cwd=WORKTREE, capture_output=True, check=False, timeout=180)
    elapsed = perf_counter_ns() - began
    logs = {}
    for name, data in [("stdout", done.stdout), ("stderr", done.stderr)]:
        path = root / f"{arm}.{name}.txt"
        with path.open("xb") as stream:
            stream.write(data)
        logs[name] = pin(path)
    save(root / f"{arm}.PROCESS.json", {"argv": command, "wall_ns": elapsed, "exit_code": done.returncode,
                                        "logs": logs, "source": pin(source_path)})
    require(done.returncode == 0 and output.exists(), f"{arm} regression runner failed")
    summary = read(output)
    print({s: sum(row["status"] == s for row in summary["tests"]) for s in ("pass", "fail", "error")})


def compare(root):
    refs = {arm: pin(arm_path(root, arm)) for arm in ("A", "B")}
    a, b = (read(checked(ref)) for ref in refs.values())
    require(a["plan"] == b["plan"], "Arms used different existing tests")
    failures = []
    for stock, candidate in zip(a["tests"], b["tests"], strict=True):
        require(stock["id"] == candidate["id"], "Mismatched test identities")
        if stock["status"] != "pass" or candidate["status"] != "pass":
            failures.append({"id": stock["id"], "A": stock["status"], "B": candidate["status"],
                             "same_original_failure": stock["status"] == candidate["status"] and
                             stock.get("traceback") == candidate.get("traceback")})
    passing = sum(row["status"] == "pass" for row in b["tests"])
    status = "pass" if all(row["same_original_failure"] for row in failures) else "fail"
    print(save(root / "RESULT.json", {"status": status, "tests_per_arm": len(a["tests"]),
                                     "candidate_pass": passing, "failures": failures, "arms": refs,
                                     "processes": [pin(root / f"{arm}.PROCESS.json") for arm in refs]}))
    require(status == "pass", "New or changed existing regression result")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("A", "B", "compare", "child"))
    parser.add_argument("paths", nargs="*", type=Path)
    args = parser.parse_args()
    output = RAW / "regressions" / "qualified"
    if args.mode == "child":
        run_tests(pin(args.paths[0]), pin(args.paths[1]), args.paths[2])
    elif args.mode == "compare":
        compare(output)
    else:
        parent(output, args.mode)
