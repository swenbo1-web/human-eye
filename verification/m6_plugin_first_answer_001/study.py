"""Immutable inputs for the production-049 first-answer experiment."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-PLUGIN-FIRST-ANSWER-001"
BASE = "0fdbf065bf6efc6a648d950172cd322838f9dc18"
CONTRACT = "155ed6d059653647cc85c5b1c1cce2fbad485e3e"
SOURCE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
WHEEL = "308dd624cb4916b28bbe2decae87ac0a80d05dfad793da5afecebc65ac698964"
PRO_MODEL, PRO_EFFORT = "gpt-5.6-sol", "medium"
SESSION_SECONDS, TOOL_LIMIT = 600, 12
SEQUENCE = (("X1", "AB"), ("Y1", "BA"), ("X2", "BA"), ("Y2", "AB"),
            ("X3", "BA"), ("Y3", "AB"), ("X4", "AB"), ("Y4", "BA"),
            ("C1", "AB"), ("C2", "BA"))
COMMON = ("get_object_info", "get_scene_info", "human_eye_scene_observe")
SHORT = "human_eye_surface_nearest"


def git(*args):
    return subprocess.check_output(["git", "-C", str(WORKTREE), *args])


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"path": path.as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def verify(ref):
    actual = pin(ref["path"])
    if any(ref[k] != actual[k] for k in ("bytes", "sha256")):
        raise ValueError(f"pinned content changed: {ref['path']}")
    return actual


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, body):
    path = Path(path).resolve()
    if not path.is_relative_to(RAW.resolve()):
        raise ValueError("not a PFA raw artifact")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(body, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")
    return pin(path)


def scope():
    if git("rev-parse", "HEAD").decode().strip() != BASE:
        raise ValueError("unexpected base")
    contract = git("show", f"{CONTRACT}:docs/M6_PLUGIN_FIRST_ANSWER_001_TASK.md")
    prior = RUNS / "M6-R3-NEAREST-ANSWER-002-R2"
    prior_scope = read(prior / "SCOPE.json")
    official = verify(prior_scope["installation_bindings"]["A"]["release_pins"])
    d = read(official["path"])
    if (d["source_sha256"] != SOURCE or d["version"] != "9.7.2+k049final"
            or d["wheel"]["sha256"] != WHEEL):
        raise ValueError("accepted 049 installation differs")
    verify(d["wheel"])
    return save(RAW / "SCOPE.json", {
        "cycle_id": RAW.name,
        "parent": BASE, "contract": CONTRACT, "contract_sha256": hashlib.sha256(contract).hexdigest(),
        "source_sha256_both_arms": SOURCE, "wheel_sha256_both_arms": WHEEL,
        "official_049": official, "promised_release_changes": 0,
        "model": PRO_MODEL, "effort": PRO_EFFORT, "login": "ChatGPT Pro",
        "session_seconds": SESSION_SECONDS, "tool_limit": TOOL_LIMIT,
        "codex_executable": verify(prior_scope["codex_executable"]),
        "prior_R2_acceptance": pin(prior / "audit/GRADED_RECOMPUTE.json"),
        "effective_scope": {"approval_policy": "never", "sandbox_mode": "read-only",
                            "code_mode_host": True, "code_mode": False, "hooks": False,
                            "shell_tool": False},
        "tools_A": list(COMMON), "tools_B": [*COMMON, SHORT],
        "formal_slots_cap": 20, "optional_simple_preflight_cap": 2, "sequence": SEQUENCE,
        "gates": {
            "B_first_scene_request_sufficient_main_count_at_least": 7,
            "B_earlier_evidence_pairs_per_family_at_least": 3,
            "B_faster_final_pairs_per_family_at_least": 3,
            "median_paired_final_gain_per_family_at_least": .10,
            "all_main_pairs_of_equal_correct_supported_quality": True,
            "both_controls_appropriate": True,
        },
        "no_prompt_teaching": True, "no_shared_user_config_mutations": True,
    })


def formal(public_path, truth_path, fixture_freeze, output):
    public = read(public_path)
    cases = {row["case_id"]: row for row in public["cases"]}
    if len(cases) != 10 or set(cases) != {i for i, _ in SEQUENCE}:
        raise ValueError("wrong case set")
    for name, row in cases.items():
        verify(row["asset"])
        if "native" in row:
            verify(row["native"])
        if not row["prompt"] or any(name in row["prompt"] for name in (*COMMON, SHORT)):
            raise ValueError("missing natural question or contains tool instruction")
        if row["kind"] == "named" and row["family"] != name[0]:
            raise ValueError("named family binding differs")
    slots = []
    for case, order in SEQUENCE:
        slots.extend({"slot": f"s{len(slots)+1:02}", "case_id": case, "arm": role} for role in order)
    scope_path = RAW / "SCOPE.json"
    return save(output, {
        "schema": "pfa-frozen-trial-v1", "cycle_id": RAW.name, "scope": pin(scope_path),
        "model": PRO_MODEL, "effort": PRO_EFFORT, "session_seconds": SESSION_SECONDS, "tool_limit": TOOL_LIMIT,
        "cases": [cases[k] for k, _ in SEQUENCE], "slots": slots, "sequence": SEQUENCE,
        "public_cases": pin(public_path), "fixture_freeze": pin(fixture_freeze),
        "private_score_fingerprint": pin(truth_path)["sha256"], "score_values_embedded": False,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("scope", "formal"))
    parser.add_argument("--public", type=Path, default=RAW / "fixtures/PUBLIC.json")
    parser.add_argument("--truth", type=Path, default=RAW / "fixtures/TRUTH.json")
    parser.add_argument("--fixture-freeze", type=Path, default=RAW / "fixtures/FREEZE.json")
    parser.add_argument("--output", type=Path, default=RAW / "TRIAL_PLAN.json")
    args = parser.parse_args()
    print(scope() if args.action == "scope" else formal(args.public, args.truth, args.fixture_freeze, args.output))

