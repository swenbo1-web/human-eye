"""Recompute the actual first auxiliary image failure without another model turn."""
from argparse import ArgumentParser
from pathlib import Path
import sys

from app080 import ROOT, checked, need, old, pin, put, read
from cost079 import tally


def audit(leaf):
    result = read(leaf / "RESULT.json")
    attempts = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    first, second = attempts["attempts"]
    provider = first["provider"]
    fallback = second["provider"]
    need(result["status"] == "failed" and result["actual_auxiliary_turns"] == 1 and attempts["forwarded"] == attempts["returned"] == 1
         and first["ordinal"] == 1 and first["app_status"] == "failed" and provider["admitted"] == 1
         and second["ordinal"] == 2 and fallback["reason"] == "budget"
         and fallback["wire_sent_ns"] is None and fallback["wire_returned_ns"] is None,
         "Do not treat the actual model-qualified failure as a missing model turn")
    raw_tool = list(old.old.native_calls(leaf))
    ((request, body, _),) = raw_tool
    need(request["_meta"]["callId"] == first["execution_id"] and
         body["error"] == "guided_reference_comparison_arguments_invalid" and body["execution_status"] == "not_executed"
         and body["host_mutation_started"] is False, "Original rejected execution unavailable")
    original = request["arguments"]
    need(original.get("pictures") == "none", "Actual first model request differs")
    candidate = checked(result["candidate"])
    sys.path.insert(0, str(candidate.parent / "src"))
    from human_eye_plugin.local_refine_guided_reference import request as validate

    try:
        session = original["session_id"]
        validate(original, session, session, True)
    except ValueError as exc:
        need(str(exc) == body["error"], "Actual pinned production parser rejection mismatch")
    else:
        raise ValueError("Original failed arguments unexpectedly pass pinned parser")
    fixed = {key: value for key, value in original.items() if key != "pictures"}
    parsed, _ = validate(fixed, session, session, True)
    phone = leaf / "app_protocol/RX.jsonl"
    denial = None
    exact_received_images = 0
    for offset, frame in old.old.stream(phone):
        params = frame.get("params") or {}
        item = params.get("item") or {}
        if frame.get("method") == "item/completed" and item.get("id") == second["execution_id"]:
            denial = {"offset": offset, "text": item["result"]["content"][0]["text"]}
        if frame.get("method") == "rawResponseItem/completed" and params.get("turnId") == attempts["turn_id"]:
            blocks = item.get("output")
            if isinstance(blocks, list):
                exact_received_images += sum(1 for _ in old.host.media_parts(blocks))
    need(denial and denial["text"] == "The 1-call review budget has been used. No downstream tool was called."
         and exact_received_images == 0, "Model did not receive the expected real cap or zero image state")
    return {"status": "qualification_failed", "first_break": "model_supplied_unrelated_top_level_pictures",
            "request_preserved": original, "native_reply": body, "service_executions": attempts,
            "isolated_pinned_parser_accepts_removing_only_pictures": all(parsed[k] == fixed[k] for k in ("target","reference","op","feature")),
            "parser_control_did_not_change_or_repeat_actual_model_call": True, "denial_in_actual_app": denial,
            "actual_model_received_png_count": exact_received_images, "raw_app": pin(phone), "cohort": tally(leaf),
            "unauthorized_stroke_trials": 0, "formal_slots_consumed": 0}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    leaf = ROOT / "consumer" / cli.parse_args().generation
    print(put(leaf / "FAILURE_AUDIT.json", audit(leaf)))
