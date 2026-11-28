"""Freeze the R1 inputs and unchanged 002 denominators before model sessions."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs")
RAW = ROOT / "M6-R3-NEAREST-ANSWER-002-R1"
OLD = ROOT / "M6-R3-NEAREST-ANSWER-002"
A_PINS = ROOT / "M6-049-R3-FINAL-REPLACEMENT/candidate/PINS.json"
B_PINS = OLD / "candidate/PINS.json"
BASE = "cba35219c9184bab60956ced14efda231a53e0e6"
CONTRACT = "751750ab89f7ccfca1f876cddf81171d7a95db2a"
ORACLE_COMMIT = "81199b6d979b2de3563f4f83e5afd5c2eb7fcdbb"
ORACLE_PATH = "verification/m6_r3_nearest_answer_002_plan/FROZEN_SCORE.json"
ORACLE_SHA = "38dba7909243e65ffc9b83ce670677e23f6795c66979db07c82018a42e648613"
SOURCE = {"A": "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c",
          "B": "3cbff5e191efcd7ef58c9e154afd2780e64615f2e2637c25075b4d8dd8473be6"}


def git(*args):
    return subprocess.check_output(["git", "-C", str(WORKTREE), *args])


def file_pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as reader:
        digest = hashlib.file_digest(reader, "sha256").hexdigest()
    return {"path": path.as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def verify(ref):
    p = file_pin(ref["path"])
    if p["bytes"] != ref["bytes"] or p["sha256"] != ref["sha256"]:
        raise ValueError(f"frozen input changed: {p['path']}")
    return p


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    path = Path(path).resolve()
    if not path.is_relative_to(RAW.resolve()):
        raise ValueError("output outside the current experimental raw root")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    return file_pin(path)


def freeze():
    if git("rev-parse", "HEAD").decode().strip() != BASE:
        raise ValueError("expected the 002 implementation parent")
    contract = git("show", f"{CONTRACT}:docs/M6_R3_NEAREST_ANSWER_002_R1_TASK.md")
    oracle = git("show", f"{ORACLE_COMMIT}:{ORACLE_PATH}")
    if hashlib.sha256(oracle).hexdigest() != ORACLE_SHA:
        raise ValueError("private answer fingerprint mismatch")
    plan_path = OLD / "STUDY_PLAN.json"
    plan = read(plan_path)
    pairs = plan["consumer"]["pairs"]
    if [(p["family"], p["order"]) for p in pairs] != [
        ("G508", "AB"), ("B02", "BA"), ("D48", "BA"), ("G508", "AB")
    ]:
        raise ValueError("prior allocation differs from contract")
    old_model = OLD / "consumer/MODEL_RESULTS.json"
    old_status = read(old_model)
    if (old_status["model_sessions_started"], old_status["model_turns"],
            old_status["total_forwarded_scene_tool_calls"]) != (8, 10, 0):
        raise ValueError("prior 002 denominator changed")
    baseline_model_freeze = read(OLD / "consumer/attempt_001/FREEZE.json")
    if (baseline_model_freeze["model"], baseline_model_freeze["effort"],
            baseline_model_freeze["tool_limit"], baseline_model_freeze["session_seconds"]) != (
                "gpt-5.6-sol", "medium", 12, 600):
        raise ValueError("prior fixed model scope differs")
    pins = {}
    for role, path in (("A", A_PINS), ("B", B_PINS)):
        d = read(path)
        if d["source_sha256"] != SOURCE[role]:
            raise ValueError(f"wrong runtime {role}")
        pins[role] = {"release_pins": file_pin(path), "source_sha256": SOURCE[role]}
    return save(RAW / "SCOPE.json", {
        "cycle_id": "M6-R3-NEAREST-ANSWER-002-R1",
        "parent": BASE,
        "contract": CONTRACT, "contract_sha256": hashlib.sha256(contract).hexdigest(),
        "oracle_sha256": ORACLE_SHA, "oracle_values_copied": False,
        "arm_bindings": pins, "original_question_plan": file_pin(plan_path),
        "original_ordinary_gate": file_pin(OLD / "LIVE_GATE.json"),
        "original_session_attempts_separate": file_pin(old_model),
        "original_raw_inventory": file_pin(OLD / "RAW_INVENTORY.json"),
        "codex_executable": verify(baseline_model_freeze["CLI"]),
        "model": "gpt-5.6-sol", "effort": "medium", "plan": "Pro",
        "tool_limit": 12, "task_deadline_seconds": 600,
        "tools": ["human_eye_scene_observe", "get_scene_info", "get_object_info"],
        "only_host_config_delta": {"features.code_mode_host": [False, True]},
        "unchanged": {"features.code_mode": False, "hooks": False, "shell_tool": False,
                      "sandbox_mode": "read-only", "approval_policy": "never"},
        "preflight_order": ["A", "B"], "preflight_sessions_cap": 2,
        "formal_slots_cap": 8, "formal_order": [p["order"] for p in pairs],
        "formal_requires_both_blind_live_preflights_pass": True,
        "deterministic_tool_infrastructure_failure_stops_remaining_slots": True,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("scope",))
    parser.parse_args()
    print(freeze())

