"""Check the acceptance receipts and publish a compact evidence index."""

import argparse
import ast
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import BASELINE, CYCLE, HERE, PRIVATE, VERIFICATION, frozen, identity, read, write

FAILED_ATTEMPTS = {
    "acceptance_001": "Preflight-local stdio parent directory had not been created. No Blender or bridge started.",
    "acceptance_002": "Synthetic source defaulted to zstd-compressed Blender save. Existing real metadata auditor correctly required uncompressed input. The fixture was rebuilt with compress=False.",
}
CONTRACT = "585f120659a881b64ad317efb1f01aa97baf850f:docs/M6_SESSION_INPUT_011_TASK.md"


def record(path):
    return dict(identity(path), path=path.relative_to(HERE).as_posix())


def verify_ref(runtime, reference):
    path = (runtime / reference["path"]).resolve()
    if not path.is_relative_to(runtime):
        raise ValueError("receipt_outside_isolated_runtime")
    actual = identity(path)
    if any(reference[key] != actual[key] for key in ("bytes", "sha256")):
        raise ValueError("verification_receipt_hash_mismatch_" + path.name)
    return path


def verify(tag, owned_count):
    started = time.perf_counter()
    runtime = PRIVATE / tag
    preflight = runtime / "private/PREFLIGHT.json"
    result = read(preflight)
    before = read(PRIVATE / "history_before.json")
    after = read(PRIVATE / "history_after.json")
    expected_contract = subprocess.check_output(["git", "show", CONTRACT], cwd=VERIFICATION.parent)
    binding = read(runtime / "RUNTIME.json")
    checks = {
        "actual_full_preflight_pass": result["status"] == "pass" and result["passed"] == result["total"] == 20
            and all(result["checks"].values()),
        "unchanged_original_bridge_guard_and_session_API": all(
            (runtime / name).read_bytes() == frozen(name) for name in ("consumer_bridge.py", "session_api.py")),
        "unchanged_original_creator_bytes": (runtime / "legacy_prepare_inputs.py").read_bytes() == frozen("prepare_inputs.py"),
        "contract_bytes_fixed": (HERE / "CONTRACT.md").read_bytes() == expected_contract,
        "history_complete_before_and_after": before["status"] == after["status"] == "pass"
            and before["verified_members"] == after["verified_members"] == 2708
            and before["anchors"] == after["anchors"] and before["checks"] == after["checks"],
        "no_own_process_left": owned_count == 0,
    }
    for path in HERE.glob("*.py"):
        ast.parse(path.read_bytes(), filename=path.name)
    for name, source in binding["modules"].items():
        verify_ref(runtime, source["runtime"])
    checks["runtime_module_receipts_bound"] = True
    for role in ("N", "P"):
        row = result["fixed_reads"][role]
        state = read(verify_ref(runtime, row["state"]))
        creation = result["creators"][state["case_id"]]["entry"]
        packet = verify_ref(runtime, row["staged_input"])
        worker = read(verify_ref(runtime, row["numeric_worker"]))
        bridge = read(verify_ref(runtime, row["bridge"]))
        scene = verify_ref(runtime, creation["initial_scene"])
        reopened = read(verify_ref(runtime, creation["actual_read_receipt"]))
        checks[role + "_first_reads_belong_to_initial_version_and_source"] = (
            state["version"] == 0 and not state["operations"] and state["pending"] is None
            and Path(state["initial_npz"]) == Path(state["current_npz"]) == packet
            and bridge["actual_state"] == state and worker["status"] == "completed"
            and packet.parent == Path(state["source_spec"]).parent == scene.parent
            and reopened["input_unchanged"] and not reopened["writer_arrays_or_receipts_read"]
            and reopened["input_blend"]["sha256"] == creation["before"]["sha256"]
            and creation["initial_state"]["sha256"] == row["state"]["sha256"])
        verify_ref(runtime, row["foreign_control"])
    control = result["disposable_foreign_state_control"]
    for ref in control.values():
        verify_ref(runtime, ref)
    native_control = read(verify_ref(runtime, control["before"]))
    foreign_control = read(verify_ref(runtime, control["controlled"]))
    checks["only_disposable_state_changed_for_cross_cell_control"] = (
        [key for key in native_control if native_control[key] != foreign_control[key]] == ["current_npz"]
        and foreign_control["current_npz"] == str(verify_ref(runtime, result["fixed_reads"]["P"]["staged_input"]))
        and read(verify_ref(runtime, control["private"]))["message"] == result["old_first_read"]["private_reason"]["message"]
        == "session_state_artifact_outside_cell")
    attempts = []
    for receipt in sorted(PRIVATE.glob("acceptance_*/shell_attempt.json")):
        attempt = read(receipt)
        jobs = []
        for job in sorted((receipt.parent / "private/processes").glob("b_*.json")):
            data = read(job)
            jobs.append(dict(receipt=record(job), label=data["label"], returncode=data["returncode"],
                             wall_s=data["full_process_wall_s"], CPU_s=data["tree_cpu_s"],
                             peak_sampled_RSS_bytes=data["tree_sampled_peak_working_set_bytes"]))
        attempts.append(dict(attempt, evidence=record(receipt), jobs=jobs, diagnosis=FAILED_ATTEMPTS.get(attempt["tag"])))
    checks["all_attempts_accounted"] = [(a["returncode"], len(a["jobs"])) for a in attempts] == [(1, 0), (1, 4), (0, 6), (0, 7)]
    checks["no_experimental_sessions_or_operations"] = all(result[key] == 0 for key in (
        "model_sessions", "training", "new_paid_API", "official_cell_states_modified"))
    if not all(checks.values()):
        raise ValueError("delivery_checks_failed_" + str([key for key in checks if not checks[key]]))
    receipt = dict(cycle_id=CYCLE, base_commit=BASELINE, status="pass", checks=checks, verified=len(checks),
        preflight=record(preflight), runtime=record(runtime / "RUNTIME.json"), attempts=attempts,
        full_attempt_wall_s=sum(row["wall_s"] for row in attempts),
        historical_before=record(PRIVATE / "history_before.json"), historical_after=record(PRIVATE / "history_after.json"),
        history_anchors=after["anchors"], history_members=after["verified_members"], history_bytes=after["verified_bytes"],
        portable_scope="Fixed source checkout and locally available Blender/Windows Python dependencies. Private receipts refer to the original absolute run paths.",
        new_models=0, suggestion_runs=0, training=0, new_paid_API=0, formal_deployment=0, rerun_010_quality=0,
        wall_s=time.perf_counter() - started)
    write(HERE / "DELIVERY.json", receipt)
    print({"status": receipt["status"], "checks": receipt["verified"], "preflight": result["passed"]})


def manifest():
    paths = [path for path in sorted(HERE.rglob("*")) if path.is_file()
             and path.name not in {"MANIFEST.json", "HANDOFF.json"}]
    files = [record(path) for path in paths]
    report_links = re.findall(r"\]\(([^)\n]+)\)", (HERE / "REPORT.md").read_text(encoding="utf-8"))
    if any(not (HERE / link).is_file() and link != "MANIFEST.json" for link in report_links):
        raise ValueError("broken_local_report_reference")
    output = dict(cycle_id=CYCLE, files=files, count=len(files), bytes=sum(row["bytes"] for row in files))
    write(HERE / "MANIFEST.json", output)
    print(dict(files=output["count"], bytes=output["bytes"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("verify", "manifest"))
    parser.add_argument("--tag", default="acceptance_004")
    parser.add_argument("--owned-count", type=int, default=0)
    args = parser.parse_args()
    if args.phase == "verify":
        verify(args.tag, args.owned_count)
    else:
        manifest()
