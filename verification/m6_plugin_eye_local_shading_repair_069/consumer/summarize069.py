"""Join actual model receipts, media and visible text to the user submission clock."""
from collections import defaultdict
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from run069 import ROOT, pin, read, put, old
from consumer069 import media_parts, stream


def relative(data, field, posted):
    value = data.get(field)
    return None if value is None else (value - posted) / 1e9


def trace(leaf):
    record = read(leaf / "RESULT.json")
    marked = leaf / "turn_1/TURN.json"
    answer = {"actual_turns": record.get("count_actual_turns"), "transport_status": record.get("turn_status"),
              "publication_status": record["status"], "whole_slot_wall_s": record["wall_ns"]/1e9,
              "native_state_exactly_restored": record.get("native_exact_restored"),
              "original": pin(leaf/"RESULT.json")}
    if not marked.is_file():
        return answer
    turn, observed = read(marked), record.get("actual_input_audit", {})
    posted = turn["posted_ns"]
    timing = {key: relative(turn, key, posted) for key in ("ack_ns", "final_ns", "turn_terminal_ns", "controller_end_ns")}
    inventories = ("actual_model_input_two_native_measurements", "actual_model_input_image_blocks", "actual_model_tool_starts")
    for name in inventories:
        answer[name] = [{**item, "posted_to_event_s": relative(item,"at_ns",posted)} for item in observed.get(name, ())]
    groups = defaultdict(list)
    for event in read(leaf/"turn_1/VISIBLE.json"):
        if event["event"] == "item/agentMessage/delta":
            groups[event["item_id"]].append(event)
    visible = [{"start_s": relative(group[0],"at_ns",posted), "end_s": relative(group[-1],"at_ns",posted),
                "text": "".join(item["text"] for item in group)} for group in groups.values()]
    usage = observed.get("actual_usage_frames", [])
    answer.update(visible=visible, times_s=timing, final=turn.get("final"),
                  token_usage_at_end=usage[-1] if usage else None, counters=turn.get("tools"))
    return answer


def all_images(leaf):
    received = {}
    for routes in (leaf / "service_wire").glob("*/IN.jsonl"):
        requests = {frame["id"]: frame for _,frame in stream(routes) if frame.get("method") == "tools/call"}
        for _, frame in stream(routes.with_name("OUT.jsonl")):
            request = requests.get(frame.get("id"))
            if request is None:
                continue
            blocks = frame.get("result", {}).get("content", [])
            for block in blocks:
                if block["type"] == "image" and block.get("mimeType") == "image/png":
                    digest = sha256(b64decode(block["data"], validate=True)).hexdigest()
                    received[digest] = {"tool": request["params"]["name"],
                                        "op": request["params"]["arguments"].get("op"),
                                        "business_id": request["id"]}
    app = leaf / "app_protocol"
    posted = read(leaf / "turn_1/TURN.json")["posted_ns"]
    clock = {row["offset"]:row["at_ns"] for _,row in stream(app / "RX_TIMES.jsonl")}
    result = []
    for offset, row in stream(app / "RX.jsonl"):
        item = row.get("params", {}).get("item", {})
        if row.get("method") != "rawResponseItem/completed" or item.get("type") not in (
                "custom_tool_call_output", "function_call_output"):
            continue
        content = item.get("output") or item.get("content") or []
        for image in media_parts(content) if isinstance(content, list) else ():
            result.append({**image, "posted_to_event_s": (clock[offset]-posted)/1e9,
                           "matched_provider": received.get(image["sha256"])})
    return result


if __name__ == "__main__":
    formal = ROOT / "consumer" / sys.argv[1]
    summary = read(formal / "SUMMARY.json")
    paths = {slot: old.checked(record).parent for slot,record in summary["slots"].items()}
    if sys.argv[2:] == ["all-images"]:
        put(formal / "MODEL_ALL_IMAGES.json", {slot: all_images(path) for slot,path in paths.items()})
    else:
        result = {slot: trace(path) for slot,path in paths.items()}
        put(formal / "MODEL_EVIDENCE.json", {"status": summary["status"], "actual_model_turns": summary["actual_model_turns"],
                                            "posted_clock": "app-server monotonic", "slots": result})
