"""Preserve the actual model commit and post-deadline pending readback as separate facts."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

from app082 import need, pin, production, put, read


def observe(leaf):
    slot = read(leaf / "RESULT.json")
    ledger = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    phase = read(leaf / "PHASE_AND_BUDGET.json")
    frames = leaf / "app_protocol/RX.jsonl"
    timing = {row["offset"]: row["at_ns"] for _, row in production.stream(frames.with_name("RX_TIMES.jsonl"))}
    window = read(leaf / "MODEL_WINDOW.json")
    limit = window["absolute_deadline_ns"]
    turn = read(leaf / "turn_2/TURN.json")
    commits = [(req, body, wire) for req, body, wire in production.native_calls(leaf)
               if req["arguments"].get("op") == "commit" and body and body.get("status") == "saved"]
    (req, body, raw), = commits
    selected = Path(body["path"]).resolve(strict=True)
    actual = pin(selected)
    need(selected.is_relative_to((leaf / "delivery").resolve()) and actual["sha256"] == body["saved_sha256"]
         and actual["bytes"] == body["bytes"] and slot["status"] == "failed" and turn["status"] == "fail"
         and turn["final_ns"] is None and turn["turn_terminal_ns"] is None,
         "Original model file or distinct without-final timing evidence is unavailable")
    execution = req["_meta"]["callId"]
    meter, = [row for row in ledger["attempts"] if row["execution_id"] == execution]
    provider = meter["provider"]
    verified = read(leaf / "OPERATOR_READS_SAVED_IDENTITY.json")
    operator, = [row for row in phase["operator"]
                 if row["arguments"] == verified["request"] and row["phase"] == "post"]
    op_provider = operator["provider"]
    stock_business = []
    for track in (leaf / "m4_runtime/stock_wire").glob("human_eye_*/BUSINESS.jsonl"):
        for off, row in production.stream(track):
            if row["parameter_sha256"] in {provider["sha256"], op_provider["sha256"]}:
                stock_business.append({**row, "source": str(track), "offset": off})
    commit_stock, = [row for row in stock_business if row["parameter_sha256"] == provider["sha256"]]
    verify_stock, = [row for row in stock_business if row["parameter_sha256"] == op_provider["sha256"]]
    need(commit_stock["stock_sent"] and commit_stock["stock_returned"] and
         commit_stock["stock_sent_ns"] <= commit_stock["stock_returned_ns"] <= commit_stock["published_ns"] <= provider["wire_returned_ns"] < limit
         and not verify_stock["stock_sent"] and not verify_stock["stock_returned"] and verify_stock["started_ns"] >= limit
         and verified["body"]["writes"] == 0 and verified["body"]["reason"] == "paired_private_optics_or_deadline",
         "On-time stock commit and separately late no-stock verify were not distinguishable")
    client = None
    model = []
    resumed = []
    text = next(part["text"] for part in raw["content"] if part["type"] == "text")
    for offset, event in production.stream(frames):
        p = event.get("params") or {}
        item = p.get("item") or {}
        here = p.get("turnId")
        if event.get("method") == "item/completed" and item.get("id") == execution:
            content = (item.get("result") or {}).get("content")
            need(here == turn["turn_id"] and item["status"] == "completed" and content == raw["content"],
                 "Original App did not get the actual native commit result")
            client = {"offset": offset, "at_ns": timing[offset], "relative_to_deadline_ns": timing[offset] - limit}
        if here == turn["turn_id"] and event.get("method") == "rawResponseItem/completed":
            out = item.get("output")
            for data in out if isinstance(out, list) else ():
                seen = data.get("text", "")
                if (text == seen or (body["path"] in seen and body["saved_sha256"] in seen)) and timing[offset] >= provider["wire_returned_ns"]:
                    model.append({"offset": offset, "at_ns": timing[offset], "entire_native_body": text == seen,
                                  "relative_to_deadline_ns": timing[offset] - limit})
            if item.get("role") == "assistant" and timing[offset] >= provider["wire_returned_ns"]:
                resumed.append({"offset": offset, "at_ns": timing[offset], "type": item.get("type")})
    need(client and client["at_ns"] < limit, "App client did not receive commit before absolute deadline")
    return {"status": "model_file_saved_no_formal_terminal_readback_pending",
            "original_failed_slot_result": pin(leaf / "RESULT.json"), "window": window,
            "model_selected_disk_file": actual, "model_operational_commit": meter, "exact_commit_body": body,
            "actual_stock_commit": commit_stock, "actual_stock_commit_time_before_deadline_ns": limit - commit_stock["published_ns"],
            "commit_client_completed": client, "matching_actual_model_commit_receipts": model,
            "actual_model_assistant_items_after_commit": resumed, "model_final_answer": False,
            "post_operator_verification": operator, "post_operator_stock_verification": verify_stock,
            "post_operator_receipt": pin(leaf / "OPERATOR_READS_SAVED_IDENTITY.json"),
            "post_verification_reached_stock": False, "later_independent_cold_not_part_of_this_receipt": True,
            "new_blender_processes": 0, "new_model_calls": 0, "raw_app": pin(frames)}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("slot", type=Path)
    p = cli.parse_args().slot
    print(put(p / "REAL_MODEL_SAVE_PENDING_COLD.json", observe(p)))
