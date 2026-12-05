"""Seal normal App lanes and run the one live phase check and fixed 082 cohort."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from app082 import (BASELINE, CASEBOOK, CAP, HERE, M4, NATIVE, ORDER, QUESTIONS, ROOT, WINDOW_NS, checked,
                    cleaned, execute_cell, intake, need, photo_pin, pin, production, public_casebook, put, read, relay)
from cost079 import tally

sys.path.insert(0, str(HERE.parent))
import m4_runtime as hook


def controller():
    paths = [Path(__file__), HERE / "app082.py", HERE / "relay082.py", HERE / "stock_pipe082.py",
             HERE / "replay082.py", Path(hook.__file__)]
    return {path.name: pin(path) for path in paths}


def ordinary_gate(out, args):
    engine = pin(args.engineering)
    native_gate = read(checked(engine))
    need(native_gate["status"] == "passed", "Both independent isolated engineering arms must pass")
    replay = pin(ROOT / "consumer/replay_003/SUMMARY.json")
    meter = read(checked(replay))
    need(meter["status"] == "passed" and all(proof == pin(HERE / name) for name, proof in meter["controller_pins"].items()),
         "Historical exact and mixed-namespace counter not qualified")
    cases = {key: intake(key) for key in ORDER}
    live = {"artec_A": args.preflight_A, "artec_B": args.preflight_B, "wind_readonly": args.preflight_wind}
    records = {key: read(value) for key, value in live.items()}
    for slot, result in records.items():
        need(result["status"] == "client_preflight_pass" and result["count_actual_turns"] == 0
             and result["candidate"] == cases[slot]["product"] and cleaned(live[slot].parent, result),
             "Only actual closed ordinary App records may qualify")
    front = photo_pin()
    for slot in ("artec_A", "artec_B"):
        attachment = read(checked(records[slot]["front_attachment"]))
        need(attachment["asset"]["sha256"] == front["sha256"] and
             attachment["original"] == front and records[slot]["preflight"]["ordinary_original"],
             "Artec actual ordinary receipts do not share the frozen source PNG")
    m4 = records["artec_B"]["preflight"]["m4"]
    need(m4["status"] == "passed" and m4["stale_denied"] and m4["restored_observation"],
         "Combined ordinary App lacks positive source and cross-owner staleness evidence")
    catalogs = {slot: read(checked(r["opened"]["catalog"])) for slot, r in records.items()}
    need(catalogs["artec_A"][NATIVE] == catalogs["artec_B"][NATIVE] and set(catalogs["artec_B"][M4]) == {relay.M4_TOOL}
         and set(catalogs["artec_A"]) == set(catalogs["wind_readonly"]) == {NATIVE},
         "M6 tool conditions changed or M4 route leaked into A/Wind")
    product = read(BASELINE)["product"]
    need(product["commit"] == CASEBOOK["m6_product"], "The exact engineering product was not retained")
    plan = {"status": "passed", "order": list(ORDER), "cases": cases, "questions": QUESTIONS,
            "budget": {"calls": CAP, "shared_ns": WINDOW_NS}, "model": production.model.MODEL, "effort": production.model.EFFORT,
            "engineering": engine, "counter_replay": replay, "controller": controller(),
            "casebook_sha256": sha256(public_casebook()).hexdigest(), "frozen_first_front": front,
            "m4_commit": hook.COMMIT}
    plan_pin = put(out / "PLAN.json", plan)
    return put(out / "SUMMARY.json", {"status": "passed", "plan": plan_pin,
               "slots": {slot: pin(path) for slot, path in live.items()}, "actual_turns": 0})


def qualification_questions():
    ref = CASEBOOK["m6_first_user_image_artec_both_arms"]["image_ref"]
    raw = {"op": "reference_gallery", "session_id": intake("artec_B")["session"], "image_refs": [ref]}
    return (
        "这是独立的只读客户端资格核验。请查看随问题一同送达的正脸，简单描述画面。然后只在普通 m4 服务的 human_eye_scene_observe 发送一条原生外观读取，"
        "参数原样为 {\"include_image\":true,\"response_detail\":\"full\",\"query\":{\"mode\":\"native_appearance\"}}。"
        "对它实际返回的图块调用 image(block) 显示原 PNG，不打印编码。不要选修形位置，也不要调用编辑或其他查询。只回答是否取得实图。",
        "这是同一独立资格会话的第二问。请只用普通 human_eye 服务的 human_eye_local_refine 读取已登记正脸的图库原图。"
        "请求原样使用 " + json.dumps(raw, ensure_ascii=False, separators=(",", ":")) +
        " 。不要新增字段，不要修改几何。只根据实际回包给出图像尺寸。",
    )


def join_qualification(leaf, receipt, gate):
    need(receipt["status"] == "turns_completed" and receipt["count_actual_turns"] == 2 and
         receipt.get("actual_model_user_front") and cleaned(leaf, receipt), "Two true auxiliary turns/actual attached image did not complete")
    attempts = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    q1, q2 = [read(leaf / f"turn_{n}/TURN.json") for n in (1, 2)]
    carried = read(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json")
    accepted = [r for r in attempts["attempts"] if (r["provider"] or {}).get("wire_returned_ns") is not None]
    one, two = accepted
    need([entry["server"] for entry in accepted] == [M4, NATIVE]
         and one["provider"]["wire_returned_ns"] <= q1["turn_terminal_ns"] < q2["posted_ns"] <= q2["ack_ns"]
         <= two["provider"]["wire_sent_ns"] <= two["provider"]["wire_returned_ns"] <= q2["turn_terminal_ns"]
         and attempts["forwarded"] == attempts["returned"] == 2 and (one["ordinal"], two["ordinal"]) == (1, 2)
         and carried["previous_turn_id"] == q1["turn_id"] and carried["second_turn_id"] == q2["turn_id"]
         and carried["first_budget_consumed_preserved"], "Actual two-provider same-thread meter did not carry its real execution count")
    raw = leaf / "app_protocol/RX.jsonl"
    app_by_execution = {}
    pictures = []
    for offset, frame in production.stream(raw):
        params = frame.get("params") or {}
        item = params.get("item") or {}
        if frame.get("method") == "item/completed" and item.get("id") in {one["execution_id"], two["execution_id"]}:
            body = item.get("result") or {}
            content = body.get("content") or []
            need(item["status"] == "completed" and content, "Actual App did not complete its stock tool response")
            app_by_execution[item["id"]] = {"offset": offset, "source": item["server"], "turn": params["turnId"]}
        if frame.get("method") == "rawResponseItem/completed" and params.get("turnId") == q1["turn_id"]:
            for part in item.get("output", ()) if isinstance(item.get("output"), list) else ():
                if part.get("type") == "input_image":
                    mime, encoded = part["image_url"].split(",", 1)
                    if mime == "data:image/png;base64":
                        binary = b64decode(encoded, validate=True)
                        pictures.append({"offset": offset, "sha256": sha256(binary).hexdigest(), "bytes": len(binary)})
    primary = [(req, raw) for req, _, raw in production.native_calls(leaf)
               if req.get("_meta", {}).get("callId") == one["execution_id"]]
    (_, reply), = primary
    stock_images = [b64decode(part["data"], validate=True) for part in reply["content"] if part["type"] == "image"]
    expected = [sha256(data).hexdigest() for data in stock_images]
    need(len(expected) == 1 and Counter(row["sha256"] for row in pictures)[expected[0]] == 1
         and len(app_by_execution) == 2 and app_by_execution[one["execution_id"]]["turn"] == q1["turn_id"]
         and app_by_execution[two["execution_id"]]["turn"] == q2["turn_id"], "Actual stock M4 PNG did not reach the auxiliary model")
    return {"status": "passed", "preflight": pin(gate), "actual_qualified_app": pin(leaf / "RESULT.json"),
            "fixed_same_board_model_photo": receipt["actual_model_user_front"],
            "actual_auxiliary_two_turns": receipt["count_actual_turns"], "raw_app": pin(raw),
            "actual_model_reads": accepted, "native_app_completion": app_by_execution, "actual_m4_model_image": pictures,
            "same_thread_observer": pin(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"),
            "formal_slots_consumed": 0}


def qualify(out, args):
    gate = read(args.gate)
    plan = read(checked(gate["plan"]))
    claim = ROOT / "consumer/AUXILIARY_CLAIM.json"
    need(args.approve and not claim.exists() and gate["status"] == "passed"
         and plan["controller"] == controller(), "No repeat or unqualified auxiliary owner")
    prompts = qualification_questions()
    put(claim, {"plan": gate["plan"], "gate": pin(args.gate), "prompts": prompts, "generation": str(out),
                "actual_model_session_cap": 1, "used_for_formal_question": False})
    slot = "artec_B"
    ready = read(checked(gate["slots"][slot]))
    result = execute_cell(out / slot, slot, plan["cases"][slot], "proof", hook, ready, gate["plan"], prompts)
    put(out / "COSTS.json", tally(out / slot))
    return put(out / "QUALIFIED.json", join_qualification(out / slot, result, args.gate))


def formal(out, args):
    gate = read(args.gate)
    plan = read(checked(gate["plan"]))
    actual = read(args.qualification)
    claim = ROOT / "consumer/FORMAL_CLAIM.json"
    need(args.approve and not claim.exists() and gate["status"] == "passed" and actual["status"] == "passed"
         and actual["preflight"] == pin(args.gate) and actual["formal_slots_consumed"] == 0
         and actual["actual_auxiliary_two_turns"] == 2 and plan["order"] == list(ORDER)
         and plan["controller"] == controller() and plan["frozen_first_front"] == photo_pin()
         and plan["questions"] == {k: list(v) for k, v in QUESTIONS.items()}
         and plan["budget"] == {"calls": CAP, "shared_ns": WINDOW_NS},
         "Formal qualification, actual original attachment, mixed meter or exact question missing")
    put(claim, {"plan": gate["plan"], "actual_paired_auxiliary": pin(args.qualification),
                "order": list(ORDER), "generation": str(out)})
    local_plan = put(out / "PLAN.json", plan)
    slots = {}
    for slot in ORDER:
        ready = read(checked(gate["slots"][slot]))
        leaf = out / slot
        report = execute_cell(leaf, slot, plan["cases"][slot], "formal", hook, ready, local_plan)
        slots[slot] = pin(leaf / "RESULT.json")
        if not cleaned(leaf, report):
            break
    reports = {slot: read(checked(p)) for slot, p in slots.items()}
    expected = {"artec_A", "artec_B"} & set(reports)
    photo_valid = all(r.get("actual_model_user_front") for s, r in reports.items() if s in expected)
    complete = set(reports) == set(ORDER) and photo_valid and all(r["status"] == "turns_completed" for r in reports.values())
    summary = put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "plan": local_plan,
                "slots": slots, "unlaunched": [slot for slot in ORDER if slot not in slots],
                "actual_turns": sum(r["count_actual_turns"] for r in reports.values())})
    put(out / "COSTS.json", {"summary": summary, "plan": local_plan, "slots": {s: tally(out / s) for s in slots},
        "auxiliary_actual": pin(args.qualification), "auxiliary_costs": pin(args.qualification.parent / "COSTS.json")})
    return complete


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("gate", "qualification", "formal"))
    cli.add_argument("generation")
    for key in ("engineering", "preflight-A", "preflight-B", "preflight-wind", "gate", "qualification"):
        cli.add_argument("--" + key, type=Path)
    cli.add_argument("--approve", action="store_true")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation escaped the slot root")
    root = ROOT / "consumer" / args.generation
    root.mkdir(parents=True, exist_ok=False)
    procedure = {"gate": ordinary_gate, "qualification": qualify, "formal": formal}[args.phase]
    raise SystemExit(0 if procedure(root, args) else 1)
