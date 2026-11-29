"""Read the first user turn of six frozen Pro studies using the client's monotonic clock."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

ROOT = Path("D:/HumanEye/runs")
STUDIES = [
    ("R2", "M6-R3-NEAREST-ANSWER-002-R2", 8),
    ("001", "M6-PLUGIN-FIRST-ANSWER-001", 20),
    ("002", "M6-PLUGIN-NEAREST-ENTRY-002", 1),
    ("003", "M6-PLUGIN-NEAREST-GUIDANCE-003", 10),
    ("005", "M6-PLUGIN-PAIR-DISPLAY-005", 8),
    ("006", "M6-PLUGIN-006-DESKTOP-ACTIVATION", 1),
]


def read(path):
    return json.loads(path.read_bytes())


def study_slots(root, count):
    if count == 1:
        return [root / "consumer/live_001"]
    formal = root / "runtime/formal_001"
    seals = read(formal / "SEALED_ANSWERS.json")["slots"]
    assert len(seals) == count
    slots = []
    for item in seals:
        pin = item.get("result", item)
        path = Path(pin["path"])
        assert path.parent.parent == formal and sha256(path.read_bytes()).hexdigest() == pin["sha256"]
        slots.append(path.parent)
    return slots


def receive_events(protocol):
    raw = (protocol / "RX.jsonl").read_bytes().splitlines(keepends=True)
    samples = (protocol / "RX_TIMES.jsonl").read_bytes().splitlines()
    offset, previous = 0, 0
    for frame, sample in zip(raw, samples, strict=True):
        clock = json.loads(sample)
        assert clock["offset"] == offset and clock["bytes"] == len(frame) and clock["at_ns"] >= previous
        offset += len(frame)
        previous = clock["at_ns"]
        yield previous, json.loads(frame)


def first_received(slot, first):
    """Use raw request bytes where the experiment recorded the MCP transport."""
    requests = []
    for path in slot.glob("scene_link_*/rpc_*/RELAY_TX.bin"):
        frame = read(path)
        if frame["method"] == "tools/call":
            clock = read(path.with_name("TIMING.json"))
            requests.append((clock["monotonic_received_ns"], frame["params"]))
    for clock_path in slot.glob("relay/*/CLOCKS.jsonl"):
        raw = clock_path.with_name("CLIENT_TX.bin").read_bytes()
        for line in clock_path.read_bytes().splitlines():
            clock = json.loads(line)
            if clock["direction"] == "client_tx" and clock.get("method") == "tools/call":
                offset = clock["offset"]
                frame = json.loads(raw[offset:offset + clock["nbytes"]])
                assert frame["method"] == "tools/call"
                requests.append((clock["at_ns"], frame["params"]))
    if requests:
        t, params = min(requests, key=lambda entry: entry[0])
        assert params["name"] == first["tool"] and params["arguments"] == first["arguments"]
        return t
    # The two direct-entry runs recorded elapsed service time and a bound return, without ingress frames.
    bound = read(slot / "turn_1/CALL_EVIDENCE.json")["calls"][0]
    assert bound["item_id"] == first["id"] and bound["body_trace_pairs"]
    return None


def first_turn(label, slot):
    result = read(slot / "RESULT.json")
    turn = read(slot / "turn_1/TURN.json")
    post = turn["posted_ns"]
    protocol = slot / "app_protocol"
    transmits = [json.loads(line) for line in (protocol / "TX.jsonl").read_bytes().splitlines()]
    query, = [frame["params"] for frame in transmits
              if frame.get("method") == "turn/start" and frame.get("id") == turn["request_id"]]
    assert query["threadId"] == result["thread_id"] and result["ready_ns"] <= post
    assert query["model"] == "gpt-5.6-sol" and query["effort"] == "medium"
    received = list(receive_events(protocol))
    turn_start, = [t for t, frame in received if frame.get("method") == "turn/started"
                   and frame["params"]["turn"]["id"] == turn["turn_id"]]
    events = [(t, frame["method"], frame["params"]) for t, frame in received
              if frame.get("params", {}).get("threadId") == result["thread_id"]
              and frame["params"].get("turnId") == turn["turn_id"]]
    notices = [p for _, m, p in events if m == "model/rerouted"]
    items = [(t, method, p["item"]) for t, method, p in events
             if method in ("item/started", "item/completed")]
    scene = [(t, m, i) for t, m, i in items if i.get("type") == "mcpToolCall" and i.get("server") == "current_scene"]
    start, first = next((t, i) for t, m, i in scene if m == "item/started")
    end, reply = next((t, i) for t, m, i in scene if m == "item/completed" and i["id"] == first["id"])
    received_at = first_received(slot, first)
    success_at = next((t for t, m, i in scene if m == "item/completed" and i["status"] == "completed"
                       and i.get("result") and not i["result"].get("isError", False)), None)
    messages = {i["id"] for _, _, i in items if i.get("type") == "agentMessage" and i.get("phase") == "commentary"}
    visible = [(t, p["itemId"]) for t, m, p in events if m == "item/agentMessage/delta"
               and p["itemId"] in messages and p.get("delta", "").strip() and t <= start]
    completed = [t for t, m, i in items if m == "item/completed" and i["id"] in messages and t <= start]
    usage = [(t, p["tokenUsage"]["last"]) for t, m, p in events if m == "thread/tokenUsage/updated"]
    before = [(t, u) for t, u in usage if t <= start]
    after = [(t, u) for t, u in usage if t > start]
    assert post <= turn_start <= start <= end <= turn["final_ns"]
    files = ("turn_1/TURN.json", "RESULT.json", "app_protocol/RX.jsonl", "app_protocol/RX_TIMES.jsonl", "app_protocol/TX.jsonl")
    return {
        "study": label, "slot": slot.name, "asset_or_case": result.get("case_id", result.get("family")),
        "arm": result.get("arm"), "relative_path": slot.relative_to(ROOT).as_posix(),
        "turn_id": turn["turn_id"], "model": query["model"], "effort": query["effort"],
        "reroute_events": len(notices), "first_scene_tool": first["tool"], "first_status": reply["status"],
        "ready_to_submit_ns": post - result["ready_ns"], "ack_ns": turn_start - post,
        "first_visible_commentary_ns": visible[0][0] - post if visible else None,
        "commentary_messages_before_call": len({item for _, item in visible}),
        "after_last_completed_commentary_ns": start - completed[-1] if completed else None,
        "call_start_ns": start - post, "first_call_wall_ns": end - start, "final_ns": turn["final_ns"] - post,
        "ingress_minus_client_start_ns": received_at - start if received_at is not None else None,
        "first_successful_tool_return_ns": success_at - post if success_at is not None else None,
        "first_attempt_to_first_success_ns": success_at - start if success_at is not None else None,
        "usage_updates_before_call": len(before),
        "last_usage_before_call": before[-1][1] if before else None,
        "first_usage_after_call": after[0][1] if after else None,
        "source_hashes": {name: sha256((slot / name).read_bytes()).hexdigest() for name in files},
    }


def distribution(rows, field):
    values = [r[field] / 1e9 for r in rows if r[field] is not None]
    if not values:
        return None
    return {"count": len(values), "median_s": median(values), "min_s": min(values), "max_s": max(values)}


def summary(rows):
    fields = ["ack_ns", "first_visible_commentary_ns", "after_last_completed_commentary_ns",
              "call_start_ns", "ingress_minus_client_start_ns", "first_call_wall_ns",
              "first_successful_tool_return_ns", "first_attempt_to_first_success_ns", "final_ns"]
    return {
        "count": len(rows), "times": {k: distribution(rows, k) for k in fields},
        "first_status": dict(Counter(r["first_status"] for r in rows)),
        "first_attempt_to_success_by_first_status": {
            status: distribution([r for r in rows if r["first_status"] == status], "first_attempt_to_first_success_ns")
            for status in sorted({r["first_status"] for r in rows})
        },
        "commentary_before_call": sum(r["commentary_messages_before_call"] > 0 for r in rows),
        "usage_before_call": sum(r["usage_updates_before_call"] > 0 for r in rows),
        "per_session_first_call_share_of_final_time_median": median(r["call_start_ns"] / r["final_ns"] for r in rows),
    }


def submitted_question(row):
    frames = (ROOT / row["relative_path"] / "app_protocol/TX.jsonl").read_bytes().splitlines()
    return next(frame["params"]["input"] for frame in map(json.loads, frames) if frame.get("method") == "turn/start")


def repeated_b02_question(rows):
    old, new = [next(r for r in rows if r["study"] == study) for study in ("002", "006")]
    assert submitted_question(old) == submitted_question(new)
    catalogs = [read(ROOT / row["relative_path"] / "VISIBLE_CATALOG.json") for row in (old, new)]
    assert len(catalogs[0]) == 6 and catalogs[0] == catalogs[1]
    return {
        "identical_question": True, "identical_six_tool_definitions": True,
        "002_first_call_s": old["call_start_ns"] / 1e9, "006_first_call_s": new["call_start_ns"] / 1e9,
        "difference_s": (old["call_start_ns"] - new["call_start_ns"]) / 1e9,
        "scope": "Separate historical studies and times. Descriptive repeat; no randomized model contrast."
    }


def paired_display_controls(rows):
    paired = {}
    for case in sorted({r["asset_or_case"] for r in rows}):
        pair = {r["arm"]: r for r in rows if r["asset_or_case"] == case}
        assert set(pair) == {"A", "B"}
        assert submitted_question(pair["A"]) == submitted_question(pair["B"])
        paired[case] = (pair["B"]["call_start_ns"] - pair["A"]["call_start_ns"]) / 1e9
    return paired


def main():
    rows = [first_turn(label, slot) for label, name, count in STUDIES for slot in study_slots(ROOT / name, count)]
    assert len(rows) == len({r["turn_id"] for r in rows}) == 48
    groups = {label: summary([r for r in rows if r["study"] == label]) for label, _, _ in STUDIES}
    controls = paired_display_controls([r for r in rows if r["study"] == "005"])
    output = {"scope": "First turns on functioning tool routes. R2 follow-ups, preflights and earlier blocked routes are separate.",
              "raw_root": str(ROOT), "all": summary(rows), "per_study": groups,
              "005_paired_seconds_B_minus_A_before_the_display_change": controls,
              "same_B02_question_on_002_and_006": repeated_b02_question(rows), "rows": rows}
    path = Path(__file__).with_name("HISTORICAL_TIMING.json")
    path.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"all": output["all"], "005_paired_seconds": controls,
                      "per_study_first_scene": {k: v["times"]["call_start_ns"] for k, v in groups.items()}}))


if __name__ == "__main__":
    main()
