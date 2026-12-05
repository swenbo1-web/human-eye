"""Join the original 082 auxiliary run after its non-scientific cardinality check failed."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

from app082 import M4, NATIVE, ROOT, checked, cleaned, need, photo_pin, pin, production, put, read
from launch082 import controller


def join(original, gate_path):
    leaf = original / "artec_B"
    result = read(leaf / "RESULT.json")
    gate = read(gate_path)
    plan = read(checked(gate["plan"]))
    advance = read(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json")
    owner = read(leaf / "m4_native/TERMINAL_OWNERSHIP.json")
    q1, q2 = [read(leaf / f"turn_{n}/TURN.json") for n in (1, 2)]
    attached = read(checked(result["actual_model_user_front"]))
    need(plan["controller"] == controller() and gate["status"] == "passed" and result["status"] == "turns_completed"
         and result["count_actual_turns"] == 2 and cleaned(leaf, result) and owner["status"] == "pass"
         and owner["process_reaped"] and not owner["released_port"]["owned_listener"]
         and attached["images"][0]["sha256"] == photo_pin()["sha256"] and attached["present_before_first_mcp"]
         and attached["turn_id"] == q1["turn_id"] and advance["first_budget_consumed_preserved"]
         and advance["previous_turn_id"] == q1["turn_id"] and advance["second_turn_id"] == q2["turn_id"]
         and advance["actual_transport_ack"]["frame"]["id"] == q2["request_id"],
         "Unchanged source, original user photo, second-turn continuation or owned closure not proved")
    budget = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    live = budget["attempts"]
    need(budget["registered_cap"] == 18 and budget["forwarded"] == budget["returned"] == len(live) == 3
         and [row["server"] for row in live] == [M4, NATIVE, NATIVE]
         and [row["ordinal"] for row in live] == [1, 2, 3]
         and len({row["execution_id"] for row in live}) == 3 and all(r["provider"]["admitted"] for r in live)
         and q1["turn_terminal_ns"] < q2["posted_ns"] <= q2["ack_ns"] <= live[1]["provider"]["wire_sent_ns"],
         "Original Q2 consumed count or live ordered independent executions not preserved")
    by_id = {item["execution_id"]: item for item in live}
    native = {}
    for request, body, raw in production.native_calls(leaf):
        meta = request["_meta"]
        key = meta["callId"]
        row = by_id[key]
        turn = q1 if row["server"] == M4 else q2
        t0 = row["provider"]["wire_sent_ns"]
        t1 = row["provider"]["wire_returned_ns"]
        need(not raw["isError"] and meta["x-codex-turn-metadata"]["turn_id"] == turn["turn_id"]
             and turn["posted_ns"] <= t0 <= t1 <= turn["turn_terminal_ns"],
             "An actual business reply belongs to the wrong App turn")
        native[key] = {"turn": turn["turn_id"], "status": body["status"], "request": request["arguments"],
                       "content": raw["content"], "clock": row["provider"]}
    need(len(native) == 3 and native[live[0]["execution_id"]]["request"]["query"]["mode"] == "native_appearance"
         and all(native[r["execution_id"]]["request"]["op"] == "reference_gallery" for r in live[1:]),
         "The ordinary stock protocols did not perform the planned real reads")
    stock = native[live[0]["execution_id"]]
    image, = [b64decode(part["data"], validate=True) for part in stock["content"] if part["type"] == "image"]
    actual = leaf / "app_protocol/RX.jsonl"
    marks = {row["offset"]: row["at_ns"] for _, row in production.stream(actual.with_name("RX_TIMES.jsonl"))}
    closure, model_photo, model_error = {}, [], []
    for offset, packet in production.stream(actual):
        p = packet.get("params") or {}
        item = p.get("item") or {}
        key = item.get("id")
        if packet.get("method") == "item/completed" and key in native:
            item_content = item.get("result", {}).get("content", ())
            need(item["status"] == "completed" and item_content and p["turnId"] == native[key]["turn"]
                 and item["server"] == by_id[key]["server"], "App completion changed the actual native reply identity")
            closure[key] = {"offset": offset, "at_ns": marks[offset], "provider": item["server"], "turn": p["turnId"]}
        if packet.get("method") != "rawResponseItem/completed" or not isinstance(item.get("output"), list):
            continue
        for part in item["output"]:
            if part.get("type") == "input_image" and p.get("turnId") == q1["turn_id"]:
                header, encoded = part["image_url"].split(",", 1)
                if header == "data:image/png;base64" and b64decode(encoded, validate=True) == image:
                    model_photo.append({"offset": offset, "at_ns": marks[offset], "sha256": sha256(image).hexdigest(),
                                       "bytes": len(image), "after_actual_m4_service_return": marks[offset] >= stock["clock"]["wire_returned_ns"]})
            elif part.get("type") in ("input_text", "text") and "atob is not defined" in part.get("text", ""):
                model_error.append({"offset": offset, "at_ns": marks[offset], "same_q2": p.get("turnId") == q2["turn_id"]})
    single, = model_photo
    need(single["after_actual_m4_service_return"] and set(closure) == set(native) and
         model_error and any(v["same_q2"] for v in model_error), "M4 image raw or actual repeated M6 JS failure not retained")
    return {"status": "passed", "preflight": pin(gate_path), "actual_qualified_app": pin(leaf / "RESULT.json"),
            "fixed_same_board_model_photo": result["actual_model_user_front"], "raw_app": pin(actual),
            "same_thread_observer": pin(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"),
            "actual_auxiliary_two_turns": 2, "actual_model_reads": live, "actual_m4_model_image": model_photo,
            "native_app_completion": closure, "actual_q2_handler_failure_then_repeat": model_error,
            "qualification_costs": pin(original / "COSTS.json"), "formal_slots_consumed": 0,
            "same_original_run_no_model_replay": True, "qualified_controller": plan["controller"],
            "initial_audit_issue": "The actual two turns completed; original offline join assumed only two provider calls, while the model repeated M6 in Q2."}


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("auxiliary", type=Path)
    p.add_argument("gate", type=Path)
    args = p.parse_args()
    need(args.auxiliary.resolve().is_relative_to((ROOT / "consumer").resolve()), "Audit path is outside the owned cycle")
    print(put(args.auxiliary / "QUALIFIED_RECOVERED.json", join(args.auxiliary, args.gate)))
