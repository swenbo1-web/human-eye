"""Authenticate A's upper-only source independently of its ungrounded estimate."""
from pathlib import Path

from freeze057 import ROOT, pin, read, write
from audit057_formal import frames, official, require, text_parts, wire


def verify(leaf):
    associated = ROOT / "audit" / "S01_ASSOCIATED_001.json"
    actual = read(associated)
    calls = actual["all_actual_scene_calls"]
    successful, = [row for row in calls if row["args"].get("profile_detail") == "opposite_eye" and not row["provider_is_error"]]
    require(successful["origin_is_actual_same_model_turn"], "upper-only receipt is not from the actual model turn")
    app = leaf / "app_protocol"
    posted, _, _ = official(leaf)
    witnessed = []
    origin = successful["origin"]
    result = read(leaf / "RESULT.json")
    packets, _ = wire.ledger(leaf, result)
    packet, = [row for row in packets if row["clock"]["sequence"] == successful["provider_call"]["sequence"]]
    body = wire._packet_body(packet["provider_reply"])["opposite_eye_comparison"]
    matched, = [shape for shape in body["patch"]["paired_valid_rows"] if shape[0] == 1.25]
    require(matched == [1.25, 0, []] and body["binding"]["stage"] == "light", "actual current-only read had visible upper coverage")
    for clock, row in frames(app):
        params = row.get("params") or {}
        item = params.get("item") or {}
        if ((params.get("threadId"), params.get("turnId"), item.get("call_id")) != (origin["thread_id"], origin["turn_id"], origin["model_call_id"])
                or row.get("method") != "rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output", "function_call_output"}):
            continue
        for text in text_parts(item):
            if body["patch"] in wire._objects(text):
                witnessed.append({"native_raw_app_frame": clock, "actual_model_request": origin["model_call_id"],
                                  "since_question_ms": (clock["at_ns"]-posted)/1.e6})
    require(witnessed and not actual["actually_received_selected_facts"], "partial actual evidence state differs from scored result")
    return {"status": "valid_current_upper_only", "full_slot_association": pin(associated), "ordinary_request_sequence": packet["clock"]["sequence"],
            "exact_upper_row_in_current_stage": matched, "current_stage": body["binding"], "actual_model_rcvd": witnessed,
            "any_authenticated_paired_selected_lower_received": False}


if __name__ == "__main__":
    write(ROOT / "audit" / "A_UPPER_ONLY_001.json", verify(ROOT / "formal" / "formal_001" / "s01"))
