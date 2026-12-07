"""Pin both actual readonly formal lanes, including each original image join."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path

from app092 import CONSUMER, checked, need, pin, put, read

FORMAL = CONSUMER / "formal_001"


def lines(file):
    with file.open("rb") as stream:
        while row := stream.readline():
            yield stream.tell() - len(row), json.loads(row)


def received_tool_media(leaf, start, actual_turn):
    stock = {}
    for path in sorted((leaf / "service_wire").glob("*/OUT.jsonl")):
        for offset, row in lines(path):
            parts = (row.get("result") or {}).get("content") or ()
            for part in parts:
                if part.get("type") == "image" and part.get("mimeType") == "image/png":
                    blob = b64decode(part["data"], validate=True)
                    digest = sha256(blob).hexdigest()
                    stock.setdefault(digest, []).append({"stock": str(path), "offset": offset, "request": row["id"],
                                                         "bytes": len(blob), "sha256": digest})
    rx = leaf / "app_protocol/RX.jsonl"
    times = {row["offset"]: row["at_ns"] for _, row in lines(rx.with_name("RX_TIMES.jsonl"))}
    arrived = []
    for offset, row in lines(rx):
        params = row.get("params") or {}
        payload = params.get("item") or {}
        output = payload.get("output")
        if (row.get("method") != "rawResponseItem/completed" or params.get("turnId") != actual_turn or
                payload.get("type") not in {"custom_tool_call_output", "function_call_output"} or
                not isinstance(output, list)):
            continue
        for part in output:
            if part.get("type") != "input_image":
                continue
            kind, data = part["image_url"].split(",", 1)
            blob = b64decode(data, validate=True)
            digest = sha256(blob).hexdigest()
            origins = stock.get(digest, [])
            need(kind == "data:image/png;base64" and origins and all(len(blob) == v["bytes"] for v in origins),
                 "Formal model was given a PNG without exact real stock evidence")
            arrived.append({"actual_model_rx_offset": offset, "arrived_ns_since_prompt": times[offset] - start,
                            "sources": origins, "bytes": len(blob), "sha256": digest})
    return arrived


def record(slot, observation):
    leaf = FORMAL / slot
    exact = read(leaf / "RESULT.json")
    model = observation["question_clock"]
    start, terminal = model["posted_ns"], model["turn_terminal_ns"]
    fact = observation.get("actual_model_received_measurement_fields", [])
    stock = read(leaf / "FORMAL_STOCK_AND_CLOCKS.json")
    received = received_tool_media(leaf, start, model["turn_id"])
    links = [x for x in observation["actual_original_links_in_final"] if x["exact_pinned_file"]]
    audited = observation["native_readonly_or_successful_changes"]
    need(exact["status"] == "turns_completed" and observation["model_questions"] == 1 and
         model["status"] == "pass" and len(observation["authentic_model_start_images"]["ordered_model_content"]) == 2 and
         audited["actual_geometry_still_exact"] and not (audited["write_calls_to_stock"] or audited["saved_blend_files"])
         and not stock["late_stock_dispatches"],
         "Formal 092 did not complete as exactly one genuine zero-write App turn")
    for row in links:
        need(checked(row["exact_pinned_file"]).suffix.lower() == ".png", "Readonly task published an unexpected file type")
    return {"actual_source": pin(leaf / "OWNED_INPUT.json"), "actual_receipt": pin(leaf / "RESULT.json"),
            "audit_phase_and_cost": observation["phase_and_real_cost"], "wire": observation["raw_app_protocol"],
            "model_start_photo_pin": exact["actual_model_user_front"], "actual_model_received_tool_images": received,
            "actual_model_received_useful_fields": fact, "actual_final_originals": links,
            "actual_final_text": observation["terminal_answer"], "start_ns": start,
            "first_factual_tool_reply_after_prompt_ns": min(
                (r["actual_model_wire"]["model_received_ns_from_actual_user_question"] for r in fact), default=None),
            "final_after_prompt_ns": model["final_ns"] - start, "terminal_after_prompt_ns": terminal - start,
            "real_host_window_ns": exact["wall_ns"], "actual_write_count": 0,
            "actually_forwarded_m6": stock["formal_outer_sent"], "actually_forwarded_m4": stock["formal_nested_sent"],
            "bad_ordinary_returns": [row for row in stock["formal_requests"] if row.get("status") == "error"],
            "usage": model["token_usage"][-1]["tokenUsage"]["total"], "release": observation["app_and_owned_close"]}


if __name__ == "__main__":
    audit = read(FORMAL / "AUDITED.json")
    need(set(audit["slots"]) == {"s02", "s03"} and not (FORMAL / "s01").exists() and
         not (CONSUMER / "FORMAL_CLAIM_s01.json").exists(), "Unexpected positive or extra formal lane")
    reports = {slot: record(slot, audit["slots"][slot]) for slot in ("s02", "s03")}
    need(reports["s02"]["start_ns"] < reports["s03"]["start_ns"], "Original formal order changed")
    print(put(CONSUMER / "FORMAL_092.json", {"source_audit": pin(FORMAL / "AUDITED.json"),
          "actual_formal_questions": 2, "positive": "unsubmitted_quality_threshold_not_met",
          "actual_formal": reports, "scoped_app_owners_released": True}), flush=True)
