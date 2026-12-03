"""Replay the exact three historical paired-review requests through real App and Blender."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_user_openable_originals_056"))
import run056 as old
from candidate056 import configured_owned, exact_direct

app, previous, scene, r1 = old.app, old.previous, old.scene, old.r1
SERVER, TOOL, witness = app.SERVER, app.TOOL, app.witness
need, read, put, pin, checked, now = old.need, old.read, old.put, old.pin, old.checked, old.now
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PAIRED-POINT-DETAIL-057")
ARCHIVE055, ARCHIVE056 = old.OLD, old.ROOT
CONTRACT = "8b0c11afc1dfc07cc8b348ef1cee8ae19628488e:docs/M6_PLUGIN_REFINE_PAIRED_POINT_DETAIL_057_TASK.md"
CONTRACT_BLOB = "fae3fe8c0818eb111828a7f3d29d14c14200f04a"
IMPLEMENTATION_BASE = "37dce0a9bdd0f9fd602353f7258cf8ad8e906175"
A_COMMIT, A_SHA = "d97baaebf2398c9a0d1c40da42271f50a811ce0e", "49c8041aac70709978e33b234c6253ccf9931e46a1e5fdb803f36600df7d29d2"
SESSION = "local-refine-057"
CONTEXT = f"当前项目连接的是一组已登记的风持存稿。场景会话标识为 {SESSION}。本次场景只开放检查权限。"
PROMPT = "帮我看风持眼下的修前和轻档稿，用另一只眼作参照。我想看登记中心朝太阳穴 0.5 毫米的这一列。比中心低 0.5 毫米的地方，两只眼的起伏差是缩小还是扩大，大约多少毫米？同一列比中心高 1.25 毫米的地方也能这样判断吗？这次只查看。"
FORMAL_ORDER = (("s01", "A"), ("s02", "B"))
HISTORY = {
    "s01_p05": ("s01", 5, "subtle"),
    "s02_p01": ("s02", 1, "subtle"),
    "s03_p01": ("s03", 1, "light"),
}
A_CASES = {
    name: (stage, "base", True, ("original", "without_points"))
    for name, (_, _, stage) in HISTORY.items()
}
A_CASES["s03_p01"] = ("light", "base", True,
                      ("original", "without_points", "single_side", "plain_view", "legacy_measure"))


def historical(name):
    slot, ordinal, stage = HISTORY[name]
    source = ARCHIVE055 / "formal/formal_001" / slot
    budget = source / "COMBINED_BUSINESS_ATTEMPTS.json"
    linked = read(budget)["attempts"][ordinal - 1]
    need(linked["ordinal"] == ordinal and linked["tool"] == TOOL and linked["provider"]["wire_returned_ns"],
         "055 ordinal did not reach actual production with the expected read")
    raw_provider = linked["provider"]
    inputs = []
    for path in (source / "service_wire").glob("*/IN.jsonl"):
        if int(path.parent.name) != raw_provider["wrapper_pid"]:
            continue
        _, _, responses = witness.pairs(path.parent, sent="IN.jsonl", received="OUT.jsonl")
        for mark, req in witness.wire(path):
            if mark["sha256"] == raw_provider["sha256"]:
                out_mark, envelope = responses[req["id"]]
                inputs.append((path, req, mark, envelope["result"], out_mark))
    (path, req, mark, response, out_mark), = inputs
    args = req["params"]["arguments"]
    reply = previous.body(response)
    need(set(args) == {"session_id", "preview_ref", "op", "profile_detail", "reference_ref", "measurement_detail"}
         and args["op"] == "review" and args["profile_detail"] == "opposite_eye_change"
         and args["preview_ref"] == "current" and args["measurement_detail"] == "points"
         and args["session_id"] == "local-refine-055" and req["params"]["name"] == TOOL
         and response["isError"] is True and reply.get("error") == "local_refine_operation_arguments_invalid",
         "Raw original wrong-parameter call does not agree with historical proof")
    saved = read(source / "LIVE_SAVED_053.json")["local_refine"]
    asset = read(scene.INPUTS)["inputs"]
    need(saved["input_sha256"] == asset[stage]["source"]["sha256"]
         and saved["review_file"]["sha256"] == asset["base"]["source"]["sha256"],
         "Frozen historical paired file differs")
    return {"tag": name, "original_slot": slot, "original_ordinal": ordinal, "original_combined": pin(budget),
            "original_app_result": pin(source / "RESULT.json"), "request_transcript": pin(path),
            "response_transcript": pin(path.with_name("OUT.jsonl")), "request_frame": mark,
            "response_frame": out_mark, "arguments": args, "error": reply["error"], "before": "base",
            "stage": stage, "draft_sha256": saved["input_sha256"], "before_sha256": saved["review_file"]["sha256"]}


def prepare():
    need(scene.old.git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB and
         scene.old.git("rev-parse", IMPLEMENTATION_BASE).decode().strip() == IMPLEMENTATION_BASE,
         "Incorrect frozen 057 task or implementation base")
    proof = ARCHIVE056 / "preflight/FORMAL_GATE_003.json"
    closed_056 = read(proof)
    a = closed_056["product"]
    need(closed_056["status"] == "pass" and a["product"]["commit"] == A_COMMIT
         and a["product"]["identity"]["source_sha256"] == A_SHA and closed_056["original_normal_transport_and_actual_user_path_open_verified"],
         "057 A is not the verified 056 production source")
    app.ROOT, scene.ROOT, previous.ROOT = ROOT, ROOT, ROOT
    app.SESSION, previous.SESSION, scene.SESSION = SESSION, SESSION, SESSION
    previous.PUBLIC_CONTEXT = CONTEXT
    actual = scene.select(Path(a["path"]), A_COMMIT)
    need(actual == a["product"], "Frozen ordinary A source changed")
    planes = {name: historical(name) for name in HISTORY}
    plan = {
        "contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "base_implementation": IMPLEMENTATION_BASE,
        "source_A": a, "historical": planes, "prior033_geometry_dossier": pin(app.DOSSIER),
        "input_facts_archive": pin(scene.INPUTS), "verified_056": pin(proof),
        "order": FORMAL_ORDER, "prompt": PROMPT, "model": previous.MODEL, "effort": previous.EFFORT,
        "cap": previous.CAP, "window_ns": previous.WINDOW_NS, "counter": pin(r1.ROOT / "counter/GATE.json")}
    target = ROOT / "intake/PLAN.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        put(target, plan)
    need(read(target) == json.loads(json.dumps(plan)), "Frozen 057 input changed")
    return a, planes


def run_wire(leaf, client, opened, result, args):
    reply = previous.APP.old.invoke(client, opened, SERVER, TOOL, args, result["calls"])
    body = previous.body(reply)
    response_text_bytes = len(reply["content"][0]["text"].encode("utf8"))
    entry = read(checked(result["calls"][-1]))
    return reply, body, {"artifact": result["calls"][-1], "ordinary_error": reply["isError"],
                          "status": body.get("status"), "body_utf8_bytes": response_text_bytes,
                          "elapsed_ns": entry["end_ns"] - entry["begin_ns"]}


def new_historical_args(leaf, ref):
    return {**read(ROOT / "intake/PLAN.json")["historical"][leaf.name]["arguments"],
            "session_id": SESSION, "reference_ref": ref}


def baseline_call(leaf, client, opened, info, result, label, ref, selected, baseline):
    args = new_historical_args(leaf, ref)
    if label == "without_points":
        del args["measurement_detail"]
    elif label == "single_side":
        del args["measurement_detail"]
        args["profile_detail"] = "opposite_eye"
    elif label == "plain_view":
        args = {"op": "view_preview", "session_id": SESSION, "preview_ref": "current", "view_set": "detail"}
    elif label == "legacy_measure":
        plain = read(checked(result["actual_reads"]["plain_view"]["artifact"]))
        view = previous.body(plain["reply"])
        args = {"op": "measure", "session_id": SESSION, "scope_ref": view["scope_ref"], "preview_ref": "current",
                "measurement_detail": "points"}
    reply, body, proof = run_wire(leaf, client, opened, result, args)
    if label == "original":
        need(reply["isError"] and body["status"] == "error" and body["error"] == "local_refine_operation_arguments_invalid",
             "Exact historical request no longer reproduces the baseline refusal")
        proof["reason"] = body["error"]
    elif label == "without_points":
        observed = scene.verdict(leaf.name, baseline, selected, body, reply["isError"], read(scene.INPUTS))
        packet = body["bilateral_change"]
        need(set(packet["representatives"]) == {"center", "largest_nominal_decline"} and "points" not in packet
             and "points" not in packet["patch"], "Original paired command already has per-position grid data")
        proof.update(summary=observed, counters=packet["work"], source_work=packet["source_work"])
    elif label == "single_side":
        packet = body["opposite_eye_comparison"]
        need(not reply["isError"] and packet["binding"]["stage"] == selected and packet["section"]["status"] == "measured"
             and "bilateral_change" not in body, "Current-only route did not bind sole current left/right geometry")
        proof["current_binding"] = packet["binding"]
    elif label == "plain_view":
        need(not reply["isError"] and body["status"] == "preview_view" and body["scope_ref"].startswith("saved-review:")
             and "originals_delivery" not in body, "Plain archived view failed or published unrequested files")
        proof["archive_scope"] = body["scope_ref"]
    elif label == "legacy_measure":
        need(not reply["isError"] and body["status"] == "target_depth_unknown" and body.get("reason")
             and not body.get("bilateral_change"), "Legacy scoped measure supplies an unexpected paired outcome")
        proof["reason"] = body["reason"]
    return proof


def ordinary_case(leaf, arm, source, spec, mode, runner):
    with (patch.object(app, "CONTROLS", spec), patch.object(scene, "owned", configured_owned(scene.owned)),
          patch.object(app, "capture_call", runner), patch.object(app, "direct_wire", exact_direct)):
        proof = app.case(leaf, arm, source, leaf.name)
    return {"status": "pass" if previous.safe(proof) and proof.get("direct_wire") else "failed",
            "actual": pin(leaf / "RESULT.json"), "owner_safe": not proof.get("app_cleanup_failure") and bool(proof.get("owner_exit")),
            "originals": [pin(path) for path in sorted((leaf / "review-originals").rglob("*.png"))]}


def baseline(generation, source):
    path = ROOT / "preflight" / generation
    path.mkdir(parents=True, exist_ok=False)
    outcome = {}
    for name in A_CASES:
        outcome[name] = ordinary_case(path / name, "A", source, A_CASES, "baseline", baseline_call)
        if not outcome[name]["owner_safe"]:
            break
    passed = set(outcome) == set(A_CASES) and all(item["status"] == "pass" for item in outcome.values())
    put(path / "RESULT.json", {"status": "pass" if passed else "failed", "product": source,
                               "cases": outcome, "models": 0, "intake": pin(ROOT / "intake/PLAN.json")})
    return passed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("baseline",))
    cli.add_argument("--generation", required=True)
    opts = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid private result generation")
    source, _ = prepare()
    return baseline(opts.generation, source)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

