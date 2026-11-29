"""Read the received application stream, stdio packets and closed blind text marks."""

import base64
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018")
RT = ROOT / "runtime"
RUN = RT / "formal_001"
FOUR = {"appearance", "lighting", "surface", "normals"}
ORDERS = {
    "skin_surface": ["surface", "normals", "appearance", "lighting"],
    "final_appearance": ["appearance", "lighting", "surface", "normals"],
}


def load(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def stdio_packets(slot):
    linked = {}
    budget = load(slot / "BUDGET.json")
    for item in budget["requests"]:
        key = str(item["request_id"])
        path = slot / (item["namespace"] + "_wire") / str(item["wrapper_pid"])
        req, = [v for v in lines(path / "IN.jsonl") if str(v.get("id")) == key and v.get("method") == "tools/call"]
        resp, = [v for v in lines(path / "OUT.jsonl") if str(v.get("id")) == key]
        meta = req["params"]["_meta"]
        call = meta["callId"]
        assert call not in linked and item["admitted"] and req["params"]["name"] == item["tool"]
        linked[call] = (req["params"]["arguments"], resp["result"], meta["x-codex-turn-metadata"])
    return linked


def received(slot):
    source = slot / "app_protocol"
    raw = (source / "RX.jsonl").read_bytes().splitlines(keepends=True)
    times = lines(source / "RX_TIMES.jsonl")
    assert len(raw) == len(times)
    off = 0
    for data, clock in zip(raw, times):
        assert (off, len(data)) == (clock["offset"], clock["bytes"])
        off += len(data)
        yield clock["at_ns"], json.loads(data)


def check_image_references(content, call, seen, counts):
    # An in-memory reconstruction of the recorded content list. No new client behavior is inferred.
    restored = []
    for block in content:
        if block["type"] != "image":
            restored.append(block)
            continue
        buf = base64.b64decode(block["data"], validate=True)
        assert buf.startswith(b"\x89PNG\r\n\x1a\n")
        digest = hashlib.sha256(buf).digest()
        counts["image_count"] += 1
        counts["image_bytes"] += len(buf)
        if digest not in seen:
            seen[digest] = (call, block["data"])
            restored.append(block)
            continue
        first_call, first_payload = seen[digest]
        counts["already_sent_png_count"] += 1
        counts["already_sent_png_bytes"] += len(buf)
        if first_call != call:
            counts["repeat_from_earlier_reply_count"] += 1
            counts["repeat_from_earlier_reply_bytes"] += len(buf)
        restored.append({**block, "data": first_payload})
    assert restored == content
    counts["content_lists_reconstructed"] += 1


def evaluate_turn(slot, plan, turn_no, blind_id, marks, linked, frames, seen, counts):
    turn = load(slot / f"turn_{turn_no}" / "TURN.json")
    start = turn["posted_ns"]
    visible, calls, arrivals, fourth = [], [], {}, None
    blind = load(RT / "blind_review" / f"{blind_id}.json")
    running = defaultdict(str)
    anchors = {}
    independent = {
        reader: load(RT / "blind_review_marks" / reader / (blind_id + ".json"))["sufficient"]
        for reader in ("reader_01", "reader_02")
    }
    reader_times = {}
    question = plan["prompt"] if turn_no == 1 else plan["followup"]
    assert blind["question"] == question
    goal = plan["goal"] if turn_no == 1 else plan["other"]
    for ns, row in frames:
        p = row.get("params", {})
        if p.get("turnId") != turn["turn_id"]:
            continue
        t = (ns - start) / 1e9
        method, item = row.get("method"), p.get("item", {})
        if item.get("type") == "mcpToolCall":
            if method == "item/started":
                calls.append(item["id"])
                if len(calls) == 1:
                    first_call = t
                    first_args = item["arguments"]
            if method != "item/completed":
                continue
            args, out, meta = linked.pop(item["id"])
            assert args == item["arguments"] and meta["thread_id"] == p["threadId"]
            assert meta["turn_id"] == p["turnId"]
            assert meta["model"] == "gpt-5.6-sol" and meta["reasoning_effort"] == "medium"
            assert out["content"] == item["result"]["content"]
            body = json.loads(out["content"][0]["text"])
            err = bool(out.get("isError"))
            assert err == (item["status"] == "failed")
            counts["calls"] += 1
            if err:
                assert "evidence_ref" in args and "evidence" in args
                assert body["reason"] == "specify_one_evidence_section_purpose_or_reference"
                counts["argument_errors"] += 1
            elif body["status"] == "organized_observation":
                kinds = [part["evidence"] for part in body["sections"]]
                assert kinds == ORDERS[args["intent"]]
                for kind in kinds:
                    arrivals.setdefault(kind, t)
            else:
                assert body["evidence"] in FOUR
                arrivals.setdefault(body["evidence"], t)
            if fourth is None and set(arrivals) == FOUR:
                fourth = t
            check_image_references(out["content"], item["id"], seen, counts)
        elif method == "item/agentMessage/delta" or (method == "item/completed" and item.get("type") == "agentMessage"):
            delta = method.endswith("/delta")
            msg = p["itemId"] if delta else item["id"]
            txt = p["delta"] if delta else item["text"]
            running[msg] = running[msg] + txt if delta else txt
            index = len(visible) + 1
            evt = blind["events"][index - 1]
            assert (evt["row"], evt["message"], evt["text"], evt["kind"]) == (index, msg, txt, "delta" if delta else "completed")
            assert abs(evt["elapsed_ms"] - 1000*t) < 0.00001
            visible.append(t)
            for name in ("first", "complete"):
                anchor = marks[name]
                if index == anchor["row"]:
                    assert anchor["quote"] in running[msg], (slot.name, index, anchor["quote"])
                    anchors[name] = {"s": t, "evidence_delivered": sorted(arrivals), "quote": anchor["quote"]}
            for reader, mark in independent.items():
                if index == mark["row"]:
                    assert mark["quote"] in running[msg] and abs(mark["elapsed_ms"] - t*1000) < .01
                    reader_times[reader] = t
            if not delta and item.get("phase") == "final_answer":
                assert txt == blind["final"] == (slot / f"turn_{turn_no}" / "FINAL.txt").read_text(encoding="utf8").rstrip("\r\n")
                final = t
        elif method == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert len(visible) == len(blind["events"]) and calls and anchors["first"]["evidence_delivered"]
    assert first_call < anchors["first"]["s"] <= anchors["complete"]["s"] <= final
    assert len(reader_times) == 2
    if plan["arm"] == "B":
        assert first_args.get("intent") == goal
    return {"slot": slot.name, "turn": turn_no, "arm": plan["arm"], "family": plan["family"],
            "case": plan["case"], "goal": goal, "calls": len(calls), "first_args": first_args,
            "first_call_s": first_call, "four_received_this_turn_s": fourth,
            "first": anchors["first"], "complete": anchors["complete"], "reader_sufficiency_s": reader_times,
            "final_message_s": final}, usage


def main():
    plan = load(RT / "FORMAL_PLAN.json")
    frozen = {a["id"]: a for a in load(RUN / "ADJUDICATION.json")["decisions"]}
    marks = {}
    for file in (RT / "blind_mapping").glob("r*.json"):
        origin = load(file)
        marks[origin["slot"], origin["turn"]] = file.stem, frozen[file.stem]
    counters = {arm: Counter() for arm in "AB"}
    turns = []
    case_images = defaultdict(dict)
    thread_ids = set()
    for spec in plan["slots"]:
        slot = RUN / spec["id"]
        counts = counters[spec["arm"]]
        linked, frames, seen = stdio_packets(slot), list(received(slot)), {}
        res = load(slot / "RESULT.json")
        submitted = [v for v in lines(slot / "app_protocol/TX.jsonl") if v.get("method") == "turn/start"]
        assert len(submitted) == res["observed_turn_submissions"] == (2 if spec["other"] else 1)
        thread_id, = {q["params"]["threadId"] for q in submitted}
        assert thread_id not in thread_ids
        thread_ids.add(thread_id)
        app, gui = res["app_close"], res["gui_close"]
        assert app["exit_code"] == 0 and not app["pids"] and not app["forced"] and app["readers_joined"]
        assert gui["process_reaped"] and gui["exit_code"] == 0 and not gui["released_port"]["any_listener"]
        for f in slot.glob("evidence/**/MEASURED_PROCESSING.json"):
            data = load(f)
            counts["new_capture"] += int(data["new_capture"])
            counts["native_renders"] += data["native_render_count"]
        for n, request in enumerate(submitted, 1):
            assert request["params"]["input"][0]["text"] == (spec["prompt"] if n == 1 else spec["followup"])
            result, usage = evaluate_turn(slot, spec, n, *marks[slot.name, n], linked, frames, seen, counts)
            turns.append(result)
        assert not linked
        case_images[spec["case"]][spec["arm"]] = sorted(digest.hex() for digest in seen)
        counts.update({key: usage[key] for key in ("inputTokens", "cachedInputTokens", "outputTokens")})
    by_case = defaultdict(dict)
    for turn in turns:
        by_case[turn["family"], turn["case"], turn["turn"]][turn["arm"]] = turn
    pairs = []
    for (family, case, n), arms in by_case.items():
        a, b = arms["A"], arms["B"]
        pairs.append({"family": family, "case": case, "turn": n,
                      "complete_s_earlier": a["complete"]["s"] - b["complete"]["s"],
                      "reader_01_s_earlier": a["reader_sufficiency_s"]["reader_01"] - b["reader_sufficiency_s"]["reader_01"],
                      "reader_02_s_earlier": a["reader_sufficiency_s"]["reader_02"] - b["reader_sufficiency_s"]["reader_02"],
                      "final_message_s_earlier": a["final_message_s"] - b["final_message_s"],
                      "first_call_s_earlier": a["first_call_s"] - b["first_call_s"],
                      "calls": [a["calls"], b["calls"]]})
    first = [v for v in turns if v["turn"] == 1]
    assert len(first) == 20 and len(turns) == 24 and len(pairs) == 12
    primary = [p for p in pairs if p["turn"] == 1]
    summaries = {family: {key: median(p[key] for p in primary if p["family"] == family)
                          for key in ("complete_s_earlier", "reader_01_s_earlier", "reader_02_s_earlier",
                                      "final_message_s_earlier", "first_call_s_earlier")}
                 for family in sorted({v["family"] for v in primary})}
    refs = {arm: median(t["four_received_this_turn_s"] for t in first if t["arm"] == arm) for arm in "AB"}
    unique_sets_equal = {case: hashes["A"] == hashes["B"] for case, hashes in case_images.items()}
    output = {"arm_totals_including_followups": counters, "first_turn_four_evidence_median_s": refs,
              "family_pair_medians_A_minus_B_s": summaries, "same_distinct_png_set_by_case": unique_sets_equal,
              "distinct_png_hashes_by_case_and_arm": case_images, "pairs": pairs, "turns": turns}
    path = Path(__file__).with_name("INTERACTION.json")
    path.write_bytes((json.dumps(output, ensure_ascii=False, indent=2) + "\n").encode())
    print(counters, refs, summaries)


if __name__ == "__main__":
    main()
