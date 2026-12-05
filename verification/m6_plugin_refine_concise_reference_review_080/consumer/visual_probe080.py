"""Prove the candidate's true cold inline originals reach one auxiliary model turn."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from app080 import ORDER, ROOT, TOOL, checked, cleaned, need, old, pin, put, read
import relay_visual080 as relay

WINDOW_NS = 120_000_000_000
PROMPT = (
    "这是一次只读的图像送达核验。请在当前接通的实物中只发一次两框参照比较，"
    "用插件本身的 compare_reference 两框操作，选现稿斜侧 (735,790) 到 (850,865) 作目标，旧稿斜侧 (690,770) 到 (830,845) 作参照，"
    "使用向脸颊的过渡特征。两张都是 1440 方图，坐标从左上数，直接用稿件和视角选图，无需先列图库。"
    "在这一次工具操作里，把回包的两张原始 PNG 图块实际显示成图像，在 Code Mode 对回包 content 里 type=image 的两块各调用 image(block)，不能只打印文字、网址或 base64。"
    "请简短说出你真正看到了哪两张图。此题不需要判断修形方向，也不准尝试编辑。"
)


def facts(leaf, turn, selected):
    wire = leaf / "app_protocol/RX.jsonl"
    clocks = {row["offset"]: row["at_ns"] for _, row in old.old.stream(wire.with_name("RX_TIMES.jsonl"))}
    callbacks = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    reply = [(params, body, block) for params, body, block in old.old.native_calls(leaf)
             if params["name"] == TOOL and params["arguments"].get("op") == "compare_reference" and
             not block.get("isError") and body and body.get("status") == "regional_reference_compared"]
    need(len(reply) == 1 and callbacks["forwarded"] == callbacks["returned"] == 1, "Expected one true regional reply")
    params, body, raw_reply = reply[0]
    identity = params["_meta"]["callId"]
    receipt, = [a for a in callbacks["attempts"] if a["execution_id"] == identity]
    stamp = receipt["provider"]["wire_returned_ns"]
    registered = read(checked(selected["gallery"]))["cases"]["wind"]["sources"]
    wanted = {role: (origin["views"]["oblique"]["image_ref"], origin["views"]["oblique"]["file"]["sha256"])
              for role, origin in registered.items()}
    found = {(row["source"], row["role"]): (row["image_ref"], row["sha256"])
             for row in body["originals"] if row["content_index"] is not None}
    need(found == {(role, "oblique"): data for role, data in wanted.items()} and body["writes"] == 0,
         "Real regional packet did not deliver the registered pair")
    expected = {row["sha256"]: row["source"] for row in body["originals"]}
    native_photos = old.host.media_parts(raw_reply["content"])
    need(Counter(i["sha256"] for i in native_photos) == Counter({key: 1 for key in expected}) and
         all(tuple(i["size"]) == (1440, 1440) for i in native_photos), "Native comparison omitted full-sized originals")
    events = []
    for offset, event in old.old.stream(wire):
        p = event.get("params") or {}
        item = p.get("item") or {}
        blocks = item.get("output")
        at = clocks[offset]
        if (event.get("method") == "rawResponseItem/completed" and p.get("turnId") == turn["turn_id"] and
                item.get("type") in ("custom_tool_call_output", "function_call_output") and isinstance(blocks, list)
                and stamp <= at <= turn["turn_terminal_ns"]):
            for image in old.host.media_parts(blocks):
                if image["sha256"] in expected and tuple(image["size"]) == (1440, 1440):
                    events.append({"received_at_ns": at, "app_raw_offset": offset, "source": expected[image["sha256"]], **image})
    need(Counter(i["sha256"] for i in events) == Counter({key: 1 for key in expected}),
         "Both exact native originals did not reach actual auxiliary model input exactly once")
    return {"tool_execution_id": identity, "native_reply_at_ns": stamp, "provider": receipt["provider"],
            "matching_model_images": events, "raw_app_stream": pin(wire), "native_writes": body["writes"]}


def run(args):
    gate = read(args.preflight)
    plan = read(checked(gate["plan"]))
    need(gate["status"] == "passed" and plan["order"] == list(ORDER) and
         read(checked(plan["engineering"]))["status"] == "passed", "Both real engineering qualification gates are required")
    leaf = ROOT / "consumer" / args.generation
    leaf.mkdir(parents=True, exist_ok=False)
    claim = ROOT / "consumer/VISUAL_QUALIFICATION_CLAIM.json"
    approval = {"preflight": pin(args.preflight), "generation": str(leaf),
                "prompt_sha256": sha256(PROMPT.encode()).hexdigest(), "model_turns": 1,
                "absolute_window_ns": WINDOW_NS, "tool_budget": relay.CAP,
                "role": "auxiliary_qualification_not_formal"}
    need(args.approve, "Only one independently approved visual qualification")
    if claim.is_file():
        previous = read(claim)
        from_leaf = Path(previous["generation"])
        receipt = read(from_leaf / "RESULT.json")
        tx = from_leaf / "app_protocol/TX.jsonl"
        sent = any(frame.get("method") == "turn/start" for _, frame in old.old.stream(tx))
        resumed = ROOT / "consumer/VISUAL_QUALIFICATION_RECOVERY.json"
        need(args.recover_unsubmitted and not resumed.exists() and not sent
             and receipt["actual_auxiliary_turns"] == 0 and cleaned(from_leaf, receipt)
             and all(approval[key] == previous[key] for key in approval if key != "generation"),
             "Cannot replace an auxiliary model turn or change its task")
        put(resumed, {**approval, "previous_claim": pin(claim), "previous_failure": pin(from_leaf / "RESULT.json"),
                       "original_no_turn_start_tx": pin(tx), "reason": "Private relay import bootstrapped for Python -I"})
    else:
        need(not args.recover_unsubmitted, "Missing previous pre-submission failure")
        put(claim, approval)
    selected = plan["cases"]["wind_B"]
    ready = read(checked(gate["slots"]["wind_B"]))
    intake = leaf / "OWNED_INPUT.json"
    put(intake, {"cases": {"wind_B": selected}})
    engine = SimpleNamespace(ROOT=ROOT, SESSION=selected["session"], configure=old.configure)
    result = {"status": "failed", "formal_turns": 0, "candidate": selected["product"], "preflight": pin(args.preflight)}
    begin = perf_counter_ns()
    try:
        with patch.object(old, "ROOT", ROOT), patch.object(old.host, "target", engine), \
             patch.multiple(old.host, SLOTS={"s01": "wind_B"}, CAP=relay.CAP), \
             patch.multiple(old.old, relay=relay, CAP=relay.CAP, WINDOW_NS=WINDOW_NS), \
             patch.object(relay.counter, "CAP", relay.CAP), \
             old.host.owned(leaf, "s01", checked(selected["product"]), intake) as (owner, source, actual, config, subject):
            before = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            result["native_before"] = before
            with old.old.ordinary(leaf, source, actual["product"], config, {"compare_reference"}, result) as (
                    _, app, opened, tools, ledger):
                need(read(checked(opened["catalog"])) == read(checked(ready["opened"]["catalog"])),
                     "Auxiliary App does not have the real candidate catalogue")
                relay.counter.bind_thread(ledger, opened["thread_id"])
                timing = perf_counter_ns()
                deadline = timing + WINDOW_NS
                need(deadline + 20_000_000_000 < owner.deadline_ns, "Qualification exceeds its ownership window")
                old.old.APP.arm(ledger, timing, deadline)
                app.counter_bound = True
                relay.inherited.transition(ledger, "setup", "formal")
                try:
                    record = old.old.APP.ordinary_turn(app, opened["thread_id"], leaf, 1, PROMPT, deadline,
                                                       {old.old.SERVER: set(tools)})
                finally:
                    relay.inherited.transition(ledger, "formal", "post")
                result["turn"] = pin(leaf / "turn_1/TURN.json")
                need(record["status"] == "pass", "Actual auxiliary turn did not finish as a complete qualification")
            after = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            result["native_after"] = after
            need(before == after and not list((leaf / "delivery").glob("*.blend")),
                 "Read-only auxiliary qualification mutated native geometry")
        result["receipt"] = facts(leaf, record, selected)
        need(cleaned(leaf, result), "Qualification did not close App and Blender normally")
        result["status"] = "passed"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        result["shared_budget"] = {"calls": relay.CAP, "window_ns": WINDOW_NS}
        result["wall_ns"] = perf_counter_ns() - begin
        try:
            result["actual_auxiliary_turns"] = old.check_submission(leaf, (PROMPT,), result.get("opened"))
            result["count_actual_turns"] = result["actual_auxiliary_turns"]
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        put(leaf / "RESULT.json", result)
        print(result["status"], result.get("failure", ""), flush=True)
    return result["status"] == "passed"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--preflight", type=Path, required=True)
    cli.add_argument("--approve", action="store_true")
    cli.add_argument("--recover-unsubmitted", action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
