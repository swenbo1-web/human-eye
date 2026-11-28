"""Freeze one fresh natural question on the independently reopened B02 scene."""
from __future__ import annotations

import importlib.util
from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs")
RAW = ROOT / "M6-PLUGIN-NEAREST-ENTRY-002"
PREVIOUS = ROOT / "M6-PLUGIN-FIRST-ANSWER-001"
CONTRACT = "46d0de208e2d3c7798f7819ffdbb4c46c550ac62"
BASE = "977f46fbb9b4ca77bf921e54212f6b835f8e9d16"
SOURCE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
WHEEL = "308dd624cb4916b28bbe2decae87ac0a80d05dfad793da5afecebc65ac698964"
FOCAL = "Obj_024"
QUESTION = "现在的装配里，Obj_024 的表面离哪些对象最近？并列的都列出来，最小间隙用毫米保留三位小数。"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as source:
        return {"path": str(path), "bytes": path.stat().st_size,
                "sha256": file_digest(source, "sha256").hexdigest()}


def checked(ref):
    actual = pin(ref["path"])
    require(all(actual[k] == ref[k] for k in ("sha256", "bytes")), f"fixed input changed: {ref['path']}")
    return Path(actual["path"])


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return pin(path)


def git(*args):
    return subprocess.check_output(["git", "-C", str(WORKTREE), *args])


def freeze():
    require(git("rev-parse", "HEAD").decode().strip() == BASE, "wrong implementation base")
    contract = git("show", f"{CONTRACT}:docs/M6_PLUGIN_NEAREST_ENTRY_002_TASK.md")
    previous_plan = PREVIOUS / "TRIAL_PLAN_002.json"
    fixture = read(checked(read(previous_plan)["fixture_freeze"]))
    previous_scope = read(PREVIOUS / "SCOPE.json")
    official = previous_scope["official_049"]
    original = read(checked(official))
    require(original["source_sha256"] == SOURCE and original["wheel"]["sha256"] == WHEEL,
            "wrong accepted release")
    checked(original["wheel"])
    cases = read(checked(fixture["public"]))["cases"]
    choices = [case for case in cases if case["family"] == "Y"]
    require(len(choices) == 4 and all(row["target"] != FOCAL for row in choices), "case is not fresh")
    scene = choices[0]
    asset, native = [pin(checked(scene[key])) for key in ("asset", "native")]
    geometry = read(native["path"])
    require((geometry["frame"], geometry["subframe"], geometry["scale"]) == (1, 0, 1)
            and len(geometry["objects"]) == 24 and FOCAL in geometry["objects"],
            "wrong independently reopened assembly")
    original_freeze = read(checked(fixture["c1_only_recovery"]["original_freeze"]))
    source_plan = read(checked(read(checked(original_freeze["native_ready"]))["plan"]))
    for key in ("assembly_source", "assembly_original_native", "independent_oracle"):
        checked(source_plan[key])
    truth_script = checked(fixture["truth_code"])
    spec = importlib.util.spec_from_file_location("pfa_independent_truth", truth_script)
    oracle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(oracle)
    answer = oracle.assembly({"target": FOCAL}, geometry, source_plan)
    require(FOCAL in QUESTION and all(name not in QUESTION for name in answer["nearest_all"]), "prompt exposes answer")
    score_ref = save(RAW / "private_score" / "TRUTH.json", {
        "cycle_id": RAW.name, "kind": "named", "asset": asset, "native": native,
        "physical_geometry_previously_independently_reopened": True,
        "truth_recomputed_for_new_target": True,
        "oracle_sources": [pin(truth_script), source_plan["independent_oracle"], source_plan["assembly_original_native"]],
        **answer,
    })
    scope_ref = save(RAW / "SCOPE.json", {
        "cycle_id": RAW.name, "parent": BASE, "contract": CONTRACT, "contract_sha256": sha256(contract).hexdigest(),
        "accepted_product_source": SOURCE, "accepted_product_wheel": WHEEL, "accepted_release": official,
        "prior_source_trial": pin(previous_plan), "codex_executable": previous_scope["codex_executable"],
        "model": previous_scope["model"], "effort": previous_scope["effort"],
        "session_seconds": previous_scope["session_seconds"], "tool_limit": previous_scope["tool_limit"],
        "pro_sessions_cap": 1, "paid_api_sessions": 0,
        "only_approved_model_tools": "production read-only tools in private current_scene",
        "truth_outside_model_workspace": True,
    })
    return save(RAW / "CONSUMER_PLAN.json", {
        "cycle_id": RAW.name, "scope": scope_ref, "model": previous_scope["model"], "effort": previous_scope["effort"],
        "session_seconds": previous_scope["session_seconds"], "tool_limit": previous_scope["tool_limit"],
        "asset": asset, "native": native, "frame": 1, "subframe": 0, "scale": 1,
        "prompt": QUESTION, "focal": FOCAL, "truth_sha256": score_ref["sha256"],
        "known_together_with_prompt": "object named by user, no expected nearest object or distance",
    })


if __name__ == "__main__":
    print(freeze())
