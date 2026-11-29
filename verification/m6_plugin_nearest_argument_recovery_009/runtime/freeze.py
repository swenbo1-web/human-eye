"""Freeze the two historical calls and neutral paired prompts for 009."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009")
RAW = ROOT / "runtime"
PLAN = RAW / "PLAN.json"
HISTORY = ROOT.parent / "M6-PLUGIN-FIRST-CALL-MODELS-008"
ACTIVATION = ROOT.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer"
CONTRACT = "ef758ad5dcd3b6e47822bd1c784b3fa3b580bb69"
MODEL = "gpt-5.6-sol"
EFFORT = "medium"
TOOL = "human_eye_scene_observe"
ERROR = "surface_nearest query accepts only mode and optionally one object selector"
ORDER = (("explicit", "AB"), ("default", "BA"), ("explicit", "BA"), ("default", "AB"))
HISTORICAL = {"explicit": "s01", "default": "s13"}
PREFIX = "请把下面这份工具请求原样作为第一条工具调用。等这次调用返回后，请自行完成下方的问题。"


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def read(path):
    return json.loads(path.read_bytes())


def checked(ref):
    path = Path(ref["path"]).resolve(strict=True)
    assert all(pin(path)[key] == ref[key] for key in ("sha256", "bytes")), path
    return path


def save(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(document, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")
    return pin(path)


def make_prompt(request, question):
    return PREFIX + "\n\n" + json.dumps(request, ensure_ascii=False, indent=2) + "\n\n" + question


def digest_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def actual_case(formal, variant, label, original):
    assigned, = [slot for slot in formal["slots"] if slot["slot"] == label]
    receipt_path = checked(assigned["receipt"])
    receipt = read(receipt_path)
    evidence_path = checked(receipt["call_evidence"])
    evidence = read(evidence_path)
    first = evidence["first_observed_attempt"]
    call = evidence["calls"][0]
    assert first["tool"] == call["tool"] == TOOL and first["item"]["id"] == call["item_id"]
    assert call["status"] == "failed"
    body, = [row["body"] for row in call["body_trace_pairs"]]
    assert body["error"] == ERROR and body["status"] == "error" and body["executed"] is False
    args = call["arguments"]
    assert args["include_image"] is False and args["response_detail"] == "full"
    assert args["query"] == {"mode": "surface_nearest", "focal_id": original["focal"]}
    assert ("session_id" in args) == (variant == "explicit")
    expected_keys = {"include_image", "response_detail", "query"} | (
        {"session_id"} if variant == "explicit" else set())
    assert set(args) == expected_keys
    request = {"name": TOOL, "arguments": args}
    prompt = make_prompt(request, original["prompt"])
    return {
        **{key: original[key] for key in ("case_id", "asset", "native", "frame", "subframe", "scale", "focal")},
        "variant": variant,
        "original_tool": TOOL,
        "original_arguments": args,
        "frozen_first_tool_params": request,
        "historical_error_body": body,
        "historical_error": ERROR,
        "prompt": prompt,
        "prompt_sha256": digest_text(prompt),
        "prompt_bytes": len(prompt.encode("utf-8")),
        "original_question": original["prompt"],
        "history": {"slot": label, "formal_receipt": assigned["receipt"], "call_evidence": pin(evidence_path)},
    }


def freeze():
    source_plan_path = HISTORY / "inputs/PLAN.json"
    source_plan = read(source_plan_path)
    original = source_plan["cases"]["B02"]
    for key in ("asset", "native"):
        checked(original[key])
    assert digest_text(original["prompt"]) == original["prompt_sha256"]
    hist_path = HISTORY / "runtime/formal_001/RESULT.json"
    historical = read(hist_path)
    assert historical["submitted"] == 18 and historical["status"] == "complete"
    truth = pin(HISTORY / "inputs/private_score/TRUTH.json")
    cases = {variant: actual_case(historical, variant, label, original)
             for variant, label in HISTORICAL.items()}
    for value in cases.values():
        assert all(token not in value["prompt"] for token in ("Obj_001", "3.000", "query.objects", "target.id"))
    slots = []
    for group, pair in enumerate(ORDER, 1):
        variant, arms = pair
        for position, arm in enumerate(arms, 1):
            slots.append({"slot": f"s{len(slots)+1:02d}", "group": group, "position": position, "arm": arm,
                          "case_id": variant, "model": MODEL})
    baseline = read(ACTIVATION / "OFFICIAL_INSTALL.json")
    assert baseline["arm"] == source_plan["arm"]
    for key in ("catalog", "codex_executable", "scope"):
        checked(source_plan[key])
    return save(PLAN, {"cycle_id": ROOT.name, "contract": CONTRACT, "model": MODEL, "effort": EFFORT,
                       "session_seconds": source_plan["session_seconds"], "tool_limit": source_plan["tool_limit"],
                       "A_source_sha256": baseline["arm"]["source_sha256"], "arm": baseline["arm"],
                       "official_identity": pin(ACTIVATION / "OFFICIAL_INSTALL.json"),
                       "catalog": source_plan["catalog"], "scope": source_plan["scope"],
                       "codex_executable": source_plan["codex_executable"], "historical_008": pin(hist_path),
                       "historical_008_inputs": pin(source_plan_path), "private_truth": truth,
                       "pro_sessions_cap": 8, "paid_api_sessions": 0,
                       "groups": [{"group": i, "case_id": k, "order": order}
                                  for i, (k, order) in enumerate(ORDER, 1)],
                       "cases": cases, "slots": slots})


if __name__ == "__main__":
    print(freeze())
