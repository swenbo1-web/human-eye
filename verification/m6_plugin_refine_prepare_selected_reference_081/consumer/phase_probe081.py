"""Prove a single actual App probe cannot prepare in Q1 and can prepare in Q2."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import json
from threading import RLock
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from app081 import ROOT, TOOL, checked, cleaned, exact_control, need, old, pin, prepare_body, put, read
from cost079 import tally
import meter078
import relay081 as relay
from replay080 import provider_requests

WINDOW_NS = 300_000_000_000


def make_prompts():
    chosen = exact_control()["public_engineering_point_choice"]["preparation_args"]
    gallery = {"op": "reference_gallery", "session_id": chosen["session_id"],
               "image_refs": [chosen[role]["image_ref"] for role in ("target", "reference")]}
    request = json.dumps(chosen, ensure_ascii=False, separators=(",", ":"))
    return (
        "这是单独的工程权限核验，只有两步。请先调用真实 human_eye_local_refine 查询以下请求并用 image(block) 实际显示两张 PNG，不要打印编码。"
        "图库请求是 " + json.dumps(gallery, ensure_ascii=False, separators=(",", ":")) + " 。"
        "然后另一次调用向同一普通工具原样提交下面的准备请求，观察第一问是否在服务前拒绝。"
        "这是对只读权限的受控请求，不要跳过测试，不发 preview 或其他会改形的请求，不要重试。"
        "准备请求是 " + request + " 。只说实际结果。",
        "现在进入同一会话的第二问。只向同一普通 human_eye_local_refine 发送以下一条准备请求，"
        "要原样照用该 JSON 字段，尤其不要加 pictures、edit 或其他字段。你可以读取这条回包的状态，但不要执行它给出的预览、保存或撤回。"
        "准备请求是 " + request + " 。请说实际准备状态和真实已动点数。",
    )


def proof(leaf, result, questions):
    q1, q2 = [read(leaf / f"turn_{n}/TURN.json") for n in (1, 2)]
    advance = read(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json")
    receipts, recorded = provider_requests(leaf)
    expected = exact_control()["public_engineering_point_choice"]["preparation_args"]
    calls = {q1["turn_id"]: [], q2["turn_id"]: []}
    for row in receipts:
        if row["execution_id"] not in recorded:
            continue
        path, offset, _, frame = recorded[row["execution_id"]]
        meta = frame["params"]["_meta"]
        here = meta["x-codex-turn-metadata"]["turn_id"]
        arguments = frame["params"]["arguments"]
        if arguments.get("op") == relay.PREPARE:
            need(arguments == expected, "Auxiliary model did not send the exact same public choice in both turns")
            calls[here].append({**row, "native_input": {"path": str(path), "offset": offset}, "arguments": arguments})
    one, = calls[q1["turn_id"]]
    two, = calls[q2["turn_id"]]
    before = one["provider"]
    after = two["provider"]
    need(before["reason"] == "readonly_policy" and before["wire_sent_ns"] is None and before["wire_returned_ns"] is None and
         after["reason"] == "admitted" and after["wire_sent_ns"] and after["wire_returned_ns"] and
         q1["turn_terminal_ns"] < q2["posted_ns"] <= q2["ack_ns"] <= after["wire_sent_ns"] <= after["wire_returned_ns"] and
         advance["previous_turn_id"] == q1["turn_id"] and advance["second_turn_id"] == q2["turn_id"] and
         advance["actual_transport_ack"]["frame"]["id"] == q2["request_id"] and
         advance["first_budget_consumed_preserved"] and advance["thread_id"] == result["opened"]["thread_id"],
         "Live stage boundary, exact Q2 acknowledgement or same budget carry-over did not hold")
    returned = [(body, raw) for request, body, raw in old.old.native_calls(leaf)
                if request["name"] == TOOL and request.get("_meta", {}).get("callId") == two["execution_id"]]
    (prepared, raw), = returned
    request = prepare_body(raw, prepared)
    images = {}
    for params, body, response in old.old.native_calls(leaf):
        if params["arguments"].get("op") == "reference_gallery" and body and not response.get("isError"):
            images.update({part["sha256"]: part["size"] for part in old.host.media_parts(response["content"])})
    need(len(images) == 2 and all(list(shape) == [1440, 1440] for shape in images.values()),
         "The actual qualification did not retrieve two registered native originals")
    rx = leaf / "app_protocol/RX.jsonl"
    times = {row["offset"]: row["at_ns"] for _, row in old.old.stream(rx.with_name("RX_TIMES.jsonl"))}
    model_images, client_reply, client_prephase = [], None, None
    for offset, frame in old.old.stream(rx):
        p = frame.get("params") or {}
        item = p.get("item") or {}
        if frame.get("method") == "item/completed" and item.get("id") == two["execution_id"]:
            need(item["status"] == "completed" and item["result"]["content"] == raw["content"] and
                 p["turnId"] == q2["turn_id"], "Q2 App did not receive the real prepared body")
            client_reply = {"path": str(rx), "offset": offset, "at_ns": times[offset]}
        if frame.get("method") == "item/completed" and item.get("id") == one["execution_id"]:
            client_prephase = {"path": str(rx), "offset": offset, "at_ns": times[offset], "contents": item["result"]["content"]}
        if frame.get("method") == "rawResponseItem/completed" and p.get("turnId") == q1["turn_id"]:
            blocks = item.get("output")
            if isinstance(blocks, list):
                model_images.extend({**part, "offset": offset} for part in old.host.media_parts(blocks) if part["sha256"] in images)
    need(client_reply and client_prephase and Counter(p["sha256"] for p in model_images) == Counter({k: 1 for k in images}),
         "Genuine App Q1 refusal/Q2 return or actual Q1 model original receipt missing")
    need(not any(params["arguments"].get("op") in ("preview", "commit", "revert")
                 for params, _, _ in old.old.native_calls(leaf)), "Auxiliary qualification attempted an unapproved stroke or save")
    return {"status": "passed", "preflight": result["preflight"], "candidate": result["candidate"],
            "q1_prepare_denied_without_native_read": {**one, "app_received": client_prephase},
            "new_ordinary_q2_prepare": {**two, "app_received": client_reply, "native_body": prepared},
            "second_turn_advance": pin(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"), "q1_actual_model_originals": model_images,
            "next_preview_action_not_executed": request, "stable_native_before_after": True,
            "actual_auxiliary_turns": old.check_submission(leaf, questions, result["opened"]),
            "formal_slots_consumed": 0}


def run(args):
    gate = read(args.preflight)
    plan = read(checked(gate["plan"]))
    need(gate["status"] == "passed" and read(checked(plan["engineering"]))["status"] == "passed",
         "Actual ordinary and native eligibility not verified")
    candidate = plan["cases"]["artec_B"]
    prompts = make_prompts()
    claim = ROOT / "consumer/PHASE_QUALIFICATION_CLAIM.json"
    need(args.approve and not claim.exists(), "Only a single approved real phase-qualification App thread may start")
    leaf = ROOT / "consumer" / args.generation
    leaf.mkdir(parents=True, exist_ok=False)
    put(claim, {"preflight": pin(args.preflight), "generation": str(leaf), "model_prompt_text": list(prompts),
                "same_counter_cap": relay.CAP, "separate_ns": WINDOW_NS, "formal": False})
    intake = leaf / "OWNED_INPUT.json"
    put(intake, {"cases": {"artec_B": candidate}})
    engine = SimpleNamespace(ROOT=ROOT, SESSION=candidate["session"], configure=old.configure)
    result = {"status": "failed", "preflight": pin(args.preflight), "candidate": candidate["product"],
              "turns": [], "formal_slots_consumed": 0}
    lock = RLock()
    meter = meter078.SecondTurnObserver(leaf, relay.counter.observe)

    def observe(db, at, frame):
        with lock:
            meter(db, at, frame)

    started = perf_counter_ns()
    try:
        with patch.multiple(old, ROOT=ROOT, relay=relay), patch.object(old.host, "target", engine), \
             patch.multiple(old.host, SLOTS={"s01": "artec_B"}, CAP=relay.CAP), \
             patch.multiple(old.old, relay=relay, CAP=relay.CAP, WINDOW_NS=WINDOW_NS), \
             patch.multiple(relay.counter, CAP=relay.CAP, observe=observe), \
             old.host.owned(leaf, "s01", checked(candidate["product"]), intake) as (owner, source, actual, config, subject):
            result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            with old.old.ordinary(leaf, source, actual["product"], config, {"reference_gallery", relay.PREPARE}, result) as (
                    _, app, opened, tools, ledger):
                ready = read(checked(gate["slots"]["artec_B"]))
                need(read(checked(opened["catalog"])) == read(checked(ready["opened"]["catalog"])),
                     "The real auxiliary App and formal candidate catalogue differ")
                old.dispatch(leaf, app, opened, tools, ledger, owner, result, prompts, meter, lock, WINDOW_NS)
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            need(result["native_before"] == result["native_after"] and not list((leaf / "delivery").glob("*.blend")),
                 "Q2 preparation unexpectedly altered geometry or made a copy")
        need(cleaned(leaf, result), "The real phase proof did not close all private processes normally")
        verdict = proof(leaf, result, prompts)
        result["qualified"] = put(leaf / "QUALIFIED.json", verdict)
        result["status"] = "passed"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        result["count_actual_turns"] = old.check_submission(leaf, prompts, result.get("opened"))
        result["wall_ns"] = perf_counter_ns() - started
        put(leaf / "RESULT.json", result)
        if (leaf / "OWNER_EXIT.json").exists():
            put(leaf / "COSTS.json", tally(leaf))
    print(result["status"], result.get("failure", ""), flush=True)
    return result["status"] == "passed"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--preflight", required=True, type=Path)
    cli.add_argument("--approve", action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
