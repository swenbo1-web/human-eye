"""Check the new event scorer using only previously sealed B02 and X3 originals."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality import evidence, interpret
from score import PLAN, TRUTH, read_slot
from timeline import RAW, checked, pin, read, require, save, SOURCE
from reconstruct import completed_app_calls, correlate, read_relay, received, text_streams

OLDER = RAW.parent / "M6-PLUGIN-FIRST-ANSWER-001"
OLDER_SCOPE = "7075c79b8aff6821e3cb37882b7123be2728cbf38972f34b93e05ef8afa8e50c"
DESKTOP = RAW.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION"


def selfcheck():
    plan = read(PLAN)
    truth = read(TRUTH)["cases"]
    p = DESKTOP / "consumer/live_001/RESULT.json"
    case = read_slot(plan["slots"][0], {"status": "pass", "receipt": pin(p)},
                     plan["cases"]["B02"], truth["B02"], read(checked(plan["catalog"])), None)
    expected = read(DESKTOP / "consumer/FIRST_USE.json")
    for left, right in [("first_scene_attempt_ns", "to_first_tool_ns"),
                        ("sufficient_evidence_ns", "to_sufficient_evidence_ns"),
                        ("first_correct_visible_ns", "to_complete_value_and_unit_ns"),
                        ("final_ns", "to_final_ns")]:
        require(case[left] == expected["times"][right], "B02 direct archived timeline mismatch")
    require(case["correct_and_grounded_final"], "Known correct historical B02 answer not identified")
    x3 = OLDER / "runtime/formal_001/s09"
    old = read(x3 / "RESULT.json")
    turn, = old["turns"]
    frames, refs = received(x3 / "app_protocol")
    opened, closed = turn["posted_ns"], turn["turn_terminal_ns"]
    app = completed_app_calls(frames, old["thread_id"], turn["turn_id"])
    relay = read_relay(x3, opened, closed)
    correlate(relay, app)
    qualified = []
    for row in relay:
        if (row["app"] and row["trace"] and row["public_body"] and row["ordinary_body"]
                and row["app"]["item"].get("status") == "completed"
                and row["trace"]["identity_check"]["actual"]["source_sha256"] == OLDER_SCOPE
                and (row["ordinary_body"].get("binding") or {}).get("runtime_source_sha256") == OLDER_SCOPE
                and row["ordinary_body"].get("trace_id") == row["public_body"].get("trace_id")
                and row["trace"]["trace_id"] == row["public_body"].get("trace_id")
                and all(row["public_body"].get(key) == row["ordinary_body"].get(key)
                        for key in ("result_kind", "status", "unit", "execution_authority", "focal",
                                    "nearest_objects", "distance_m", "coverage"))):
            qualified.append({"item_id": row["app"]["item"]["id"], "body": row["ordinary_body"],
                              "successful_scene_read": True,
                              "app_completed_ns": row["app"]["delivered_ns"],
                              "app_completed_frame": row["app"]["rx_frame_index"]})
    proof = evidence(qualified, truth["X3"], OLDER_SCOPE, old["geometry_unchanged"])
    texts = text_streams(frames, old["thread_id"], turn["turn_id"])
    final = [row for row in texts if row["item_id"] == turn["final"]["item_id"]][0]
    summary = interpret({"final": final, "streams": texts}, truth["X3"], proof)
    require(summary["correct_and_grounded_final"] and summary["first_correct_visible"],
            "Known complete historical X3 tied answer not identified")
    first = summary["first_correct_visible"]["prefix"]
    require(all(peer in first for peer in truth["X3"]["nearest_all"]), "Both tied peers required")
    return {
        "status": "pass", "new_model_requests": 0, "new_blender_processes": 0,
        "B02_006_direct": {"receipt": pin(p), "source": SOURCE, "value": case["answer"], "age_ns": {
            "first_scene_attempt": case["first_scene_attempt_ns"], "first_evidence": case["sufficient_evidence_ns"],
            "first_visible_correct": case["first_correct_visible_ns"]}},
        "X3_001_previous_relay": {"receipt": pin(x3 / "RESULT.json"), "source": OLDER_SCOPE, "wire": refs,
                                    "value": summary, "evidence": proof},
    }


if __name__ == "__main__":
    print(save(RAW / "score/ARCHIVE_SELFCHECK.json", selfcheck()))
