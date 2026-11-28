"""Bind the final R2 retry to the authorized three tools and unchanged prompts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
RUNS = Path("D:/HumanEye/runs")
RAW = RUNS / "M6-R3-NEAREST-ANSWER-002-R2"
PRIOR = RUNS / "M6-R3-NEAREST-ANSWER-002"
R1 = RUNS / "M6-R3-NEAREST-ANSWER-002-R1"
BASE = "0cb4c32bcaf6d841232c1d839ed04424b77b2976"
CONTRACT = "c72ff65c5fbb7ccb36b3818156615c5f1d1337c6"
ORACLE_COMMIT = "81199b6d979b2de3563f4f83e5afd5c2eb7fcdbb"
ORACLE_PATH = "verification/m6_r3_nearest_answer_002_plan/FROZEN_SCORE.json"
ORACLE_HASH = "38dba7909243e65ffc9b83ce670677e23f6795c66979db07c82018a42e648613"
TOOLS = ("get_object_info", "get_scene_info", "human_eye_scene_observe")
DOCS = "https://learn.chatgpt.com/docs/extend/mcp?surface=cli#other-configuration-options"


def file_pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as content:
        digest = hashlib.file_digest(content, "sha256").hexdigest()
    return {"path": path.as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def verify(ref):
    actual = file_pin(ref["path"])
    if any(actual[k] != ref[k] for k in ("bytes", "sha256")):
        raise ValueError(f"pinned source changed: {ref['path']}")
    return actual


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, body):
    path = Path(path).resolve()
    if not path.is_relative_to(RAW.resolve()):
        raise ValueError("not a current R2 evidence path")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(body, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")
    return file_pin(path)


def git(*parts):
    return subprocess.check_output(["git", "-C", str(WORKTREE), *parts])


def verify_query(example, focal):
    if (set(example) != {"session_id", "include_image", "response_detail", "query"}
            or example["include_image"] is not False or example["response_detail"] != "full"
            or not example["session_id"] or example["query"] != {
                "mode": "surface_nearest", "objects": [{"name": focal}]
            }):
        raise ValueError("unexpected example arguments or query selector")


def freeze():
    if git("rev-parse", "HEAD").decode().strip() != BASE:
        raise ValueError("expected the R1 isolation commit")
    oracle = git("show", f"{ORACLE_COMMIT}:{ORACLE_PATH}")
    if hashlib.sha256(oracle).hexdigest() != ORACLE_HASH:
        raise ValueError("fixed scoring document changed")
    task = git("show", f"{CONTRACT}:docs/M6_R3_NEAREST_ANSWER_002_R2_TASK.md")
    fixture_path = R1 / "fixture/FREEZE.json"
    fixture = read(fixture_path)
    for field in ("asset", "public_spec", "native_readback", "driver_truth", "driver_binding"):
        verify(fixture[field])
    public = read(fixture["public_spec"]["path"])
    focal = public["focal"]
    example = {
        "session_id": "anchor_probe", "include_image": False, "response_detail": "full",
        "query": {"mode": "surface_nearest", "objects": [{"name": focal}]},
    }
    verify_query(example, focal)
    prompt = (
        f"请用当前会话的只读场景观察工具 human_eye_scene_observe，实际查出当前 Blender 场景中"
        f"所有与 {focal} 表面距离最近的其他对象。请报告对象名称和最小表面距离，精确到 0.001 毫米。\n"
        "本题的最小查询参数示例如下，请保持 query 的字段和对象选择形式。\n"
        + json.dumps(example, ensure_ascii=False, separators=(",", ":"))
    )
    preflight = save(RAW / "PREFLIGHT_PROMPT.json", {
        "prompt": prompt, "example_arguments": example, "asset": fixture["asset"], "focal": focal,
        "measured_answer_material_embedded": False,
        "formal_prompts_receive_example": False,
    })
    scope_r1 = read(R1 / "SCOPE.json")
    for ref in ("codex_executable", "original_question_plan", "original_ordinary_gate",
                "original_session_attempts_separate", "original_raw_inventory"):
        verify(scope_r1[ref])
    for arm in scope_r1["arm_bindings"].values():
        verify(arm["release_pins"])
    scope = dict(
        cycle_id=RAW.name, parent=BASE, contract=CONTRACT, contract_sha256=hashlib.sha256(task).hexdigest(),
        model="gpt-5.6-sol", effort="medium", login="ChatGPT Pro", session_seconds=600,
        tool_limit=12, preflight_order=["A", "B"], model_session_caps={"preflight": 2, "formal": 8},
        formal_order=["AB", "BA", "BA", "AB"], original_question_plan=scope_r1["original_question_plan"],
        formal_private_score_sha256=ORACLE_HASH,
        installation_bindings=scope_r1["arm_bindings"], codex_executable=scope_r1["codex_executable"],
        preflight_prompt=preflight, preflight_identical_on_both_arms=True, r1_fixture=file_pin(fixture_path),
        r1_fixture_independent_check=file_pin(R1 / "FIXTURE_CHECK.json"),
        historical=dict(ordinary_002=scope_r1["original_ordinary_gate"],
                        model_002=scope_r1["original_session_attempts_separate"],
                        model_r1=file_pin(R1 / "audit/FINAL_RECOMPUTE.json"),
                        inventory_r1=file_pin(R1 / "RAW_INVENTORY.json")),
        authorized_current_scene_tools=list(TOOLS), per_tool_config={n: "approve" for n in TOOLS},
        only_R1_child_config_delta="mcp_servers.current_scene.tools.<each of the three names>.approval_mode",
        unchanged_scope={"approval_policy": "never", "sandbox_mode": "read-only",
                         "code_mode_host": True, "code_mode": False, "shell_tool": False, "hooks": False},
        documentation=DOCS, stop_on_managed_requirements_or_real_chain_failure=True,
    )
    return save(RAW / "SCOPE.json", scope)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("scope",))
    parser.parse_args()
    print(freeze())

