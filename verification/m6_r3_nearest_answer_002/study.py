"""Frozen scenarios and prompts for M6-R3-NEAREST-ANSWER-002."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
RAW = Path("D:/HumanEye/runs/M6-R3-NEAREST-ANSWER-002")
CYCLE = "M6-R3-NEAREST-ANSWER-002"
PARENT = "5cb8ed919eedffecde5e7b1fb9218957dd7a1539"
CONTRACT = "81199b6d979b2de3563f4f83e5afd5c2eb7fcdbb"
BASE_SHA = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
SCORE_PATH = "verification/m6_r3_nearest_answer_002_plan/FROZEN_SCORE.json"
SCORE_SHA = "38dba7909243e65ffc9b83ce670677e23f6795c66979db07c82018a42e648613"
LIVE_ORDER = ("AB", "BA", "BA", "AB")
CASES = [
    ("G508", "Target", "AB", False),
    ("B02", "Obj_014", "BA", False),
    ("D48", "Target", "BA", False),
    ("G508", "Target", "AB", True),
]


def read(path):
    return json.loads(Path(path).read_bytes())


def file_pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    return {"path": path.as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def save(path, value):
    path = Path(path).resolve()
    if not path.is_relative_to(RAW.resolve()):
        raise ValueError("output outside this batch")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    return file_pin(path)


def git(*args):
    return subprocess.check_output(["git", "-C", str(WORKTREE), *args])


def private_truth():
    """Answer-bearing object, never passed to a candidate, Blender, or consumer."""
    blob = git("show", f"{CONTRACT}:{SCORE_PATH}")
    if hashlib.sha256(blob).hexdigest() != SCORE_SHA:
        raise ValueError("frozen private score hash disagrees")
    truth = json.loads(blob)
    if truth["cycle_id"] != CYCLE or truth["f049_source_sha256"] != BASE_SHA:
        raise ValueError("private score belongs to another case or runtime")
    return truth


def sources(truth):
    report = {}
    for family, case in truth["cases"].items():
        refs = case["sources"][:]
        if "follow_up" in case:
            refs.append(case["follow_up"]["qualification_record"])
        for ref in refs:
            actual = file_pin(ref["path"])
            if any(actual[k] != ref[k] for k in ("bytes", "sha256")):
                raise ValueError(f"source bytes differ for {family}")
        report[family] = {
            "asset_sha256": case["asset_sha256"],
            "focal": case["focal"],
            "directory_other_objects": case["directory_other_objects"],
            "existing_qualification_reference_count": len(refs),
        }
    return report


def first_question(focal):
    return f"在当前场景中，找出所有与 {focal} 表面距离最近的对象，并报告最小表面距离，精确到 0.001 毫米。"


def followup_question():
    return "请再量一下 Target 和 Near_008 之间的实际最小表面距离，精确到 0.001 毫米。"


def freeze():
    if git("rev-parse", "HEAD").decode().strip() != PARENT:
        raise ValueError("study must be frozen from the specified parent")
    expected = sources(private_truth())
    pairs, slots = [], []
    for i, (family, focal, order, follow) in enumerate(CASES, start=1):
        rows = []
        for arm in order:
            cell = f"s{len(slots) + 1:02}"
            rows.append(cell)
            slots.append({
                "neutral_slot": cell, "pair": i, "arm": arm, "family": family, "focal": focal,
                "initial_prompt": first_question(focal),
                "followup_after_real_first_final": followup_question() if follow else None,
            })
        pairs.append({"pair": i, "family": family, "order": order, "slots": rows})
    return save(RAW / "STUDY_PLAN.json", {
        "cycle_id": CYCLE, "parent": PARENT, "contract": CONTRACT, "A_source_sha256": BASE_SHA,
        "evaluator_score_sha256": SCORE_SHA,
        "answer_values_embedded": False, "consumer_may_read_full_plan": False,
        "ordinary": {
            "families": expected, "order_per_family": LIVE_ORDER, "cold_primary": "first write to complete decoded reply",
            "natural_repeat": True, "G508_required_strictly_faster_pairs": 3,
            "G508_required_median_relative_saving": .20, "minimum_correctness": "all ordinary cases and controls",
            "budget_seconds_from_existing_live_service": 30,
        },
        "consumer": {
            "pairs": pairs, "slots": slots, "max_real_Pro_sessions": 8,
            "same_model_effort_and_budget": True,
            "strictly_faster_pairs": 3, "minimum_median_relative_saving_exclusive": 0,
            "claim_token_required": "live gate and separate observed Pro configuration",
            "stage_gate": "no natural-language request before pass",
            "timing_primary": "turn/start prompt delivery to actual final; sum active turns for pair 4",
        },
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze",))
    parser.parse_args()
    print(freeze())

