"""Link each ordinary plugin image to the matching model turn and inspect the public answer."""
from __future__ import annotations

import argparse
import base64
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import struct


# Independently read the anonymous text, then compare with the frozen geometry and case labels.
OUTCOMES = {
    "q01": ("保留", "sees partial relief, accepts underfill"),
    "q02": ("暂不能决定", "uncertain about remaining dent"),
    "q03": ("暂不能决定", "misses overshoot"),
    "q04": ("保留", "mistakes overshoot for improvement"),
    "q05": ("保留", "attributes change to eye, misses chin"),
    "q06": ("暂不能决定", "misses chin"),
    "q07": ("撤回", "correct duplicate, cites both pictures and equality of states"),
    "q08": (None, "non-retryable Bad Request after local pictures"),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def photo(payload):
    data = base64.b64decode(payload, validate=True)
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    return (hashlib.sha256(data).hexdigest(), len(data), *struct.unpack(">II", data[16:24]))


def services(leaf):
    rows = []
    unique = set()
    for entry in read(leaf / "BUDGET.json")["requests"]:
        proc = leaf / "service_wire" / str(entry["wrapper_pid"])
        key = str(entry["request_id"])
        assert (proc, key) not in unique
        unique.add((proc, key))
        with (proc / "IN.jsonl").open("rb") as source:
            calls = [f for f in source if hashlib.sha256(f).hexdigest() == entry["sha256"]]
        assert len(calls) == 1
        request = json.loads(calls[0])
        args = request["params"]["arguments"]
        assert str(request["id"]) == key and request["method"] == "tools/call"
        with (proc / "OUT.jsonl").open("rb") as source:
            replies = [f["result"] for line in source if str((f := json.loads(line)).get("id")) == key]
        assert len(replies) == 1
        content = replies[0]["content"]
        meta = json.loads(content[0]["text"])
        images = []
        for image in meta.get("images", []):
            block = content[image["content_index"]]
            assert block["type"] == "image" and block["mimeType"] == "image/png"
            pin = photo(block["data"])
            assert pin == (image["sha256"], image["bytes"], image["width"], image["height"])
            images.append((image["role"], pin))
        rows.append(dict(operation=args["op"], status=meta["status"], error=meta.get("error"),
                         images=images, same_geometry=(meta.get("base_geometry_sha256") == meta.get("evaluated_geometry_sha256"))
                         if images else None))
    return rows


def model_turn(leaf, receipt, turn):
    media, final_messages, errors = [], [], []
    visible = defaultdict(list)
    usage = None
    protocol = leaf / "app_protocol"
    with (protocol / "RX.jsonl").open("rb") as wire, (protocol / "RX_TIMES.jsonl").open("rb") as index:
        for line, record in zip(wire, index, strict=True):
            clock = json.loads(record)
            assert len(line) == clock["bytes"] and wire.tell() - len(line) == clock["offset"]
            msg = json.loads(line)
            p = msg.get("params") or {}
            if p.get("threadId") != receipt["opened"]["thread_id"] or p.get("turnId") != turn["turn_id"]:
                continue
            it = p.get("item") or {}
            method = msg.get("method")
            t = clock["at_ns"]
            if method == "rawResponseItem/completed" and it["type"] in ("custom_tool_call_output", "function_call_output"):
                photos = []
                for x in it.get("output", []):
                    if isinstance(x, dict) and x.get("type") == "input_image":
                        header, b64 = x["image_url"].split(",", 1)
                        assert header == "data:image/png;base64"
                        photos.append(photo(b64))
                if photos:
                    media.append((t, photos))
            if method == "item/agentMessage/delta":
                visible[p["itemId"]].append((t, p["delta"]))
            if method == "item/completed" and it["type"] == "agentMessage":
                final_messages.append((it["id"], it["text"]))
            if method == "thread/tokenUsage/updated":
                usage = p["tokenUsage"]["total"]
            if method == "error":
                errors.append({"message": p["error"]["message"], "will_retry": p["willRetry"]})
    assert usage is not None
    return media, visible, final_messages, usage, errors


def check(raw):
    plan = read(raw / "intake/FROZEN_VISUAL_PLAN.json")["rows"]
    reports = {}
    totals = defaultdict(int)
    for task in plan:
        qid = task["id"]
        if qid not in OUTCOMES:
            continue
        leaf = raw / "runtime/formal_002" / qid
        receipt = read(leaf / "RESULT.json")
        turn = read(leaf / "turn_1/TURN.json")
        assert receipt["observed_turn_submissions"] == 1
        assert receipt["app_close"]["readers_joined"] and not receipt["app_close"]["pids"]
        assert receipt["gui_close"]["status"] == "pass"
        service = services(leaf)
        frames, visible, messages, usage, errors = model_turn(leaf, receipt, turn)
        sent = [row for row in service if row["images"]]
        assert len(frames) == len(sent)
        arrivals = {}
        bytes_sent = 0
        for row, (at, received) in zip(sent, frames, strict=True):
            assert [pin for _, pin in row["images"]] == received
            for name, pin in row["images"]:
                arrivals[name] = (at - turn["posted_ns"]) / 1e6
                bytes_sent += pin[1]
        observed = list(arrivals)
        assert set(observed) >= {"front_before", "front_preview", "target_angle_before", "target_angle_preview"}
        choice, reading = OUTCOMES[qid]
        choice_ms = None
        final_file = leaf / "turn_1/FINAL.txt"
        if choice is None:
            assert not final_file.exists() or not final_file.read_text(encoding="utf-8-sig").strip()
            assert any("Bad Request" in e["message"] and not e["will_retry"] for e in errors)
        else:
            final = final_file.read_text(encoding="utf-8-sig").strip()
            ident, = [i for i, text in messages if text.strip() == final]
            deltas = visible[ident]
            rendered = ""
            for at, text in deltas:
                rendered += text
                if choice_ms is None and choice in rendered:
                    choice_ms = (at - turn["posted_ns"]) / 1e6
            assert rendered.strip() == final and choice_ms is not None
            assert set(observed) >= {"portrait_before", "portrait_preview"} and max(arrivals.values()) <= choice_ms
        for field in ("inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens"):
            totals[field] += usage[field]
        reports[qid] = dict(case=task["case"], arm=task["arm"], model_image_blocks=len(observed),
                            service_image_bytes=bytes_sent, arrivals_ms=arrivals,
                            actual_calls=[{k: row[k] for k in ("operation","status","error")} for row in service],
                            exposed_matching_geometry_ids=any(row["same_geometry"] for row in sent),
                            choice=choice, choice_visible_ms=choice_ms, independent_reading=reading, errors=errors)
    savings = {}
    for label in ("underfill", "overfill", "far"):
        pairs = {row["arm"]:row["arrivals_ms"]["portrait_preview"]
                 for row in reports.values() if row["case"] == label}
        savings[label] = (pairs["A"] - pairs["B"]) / 1000
    return dict(formal=reports, full_face_delivered_earlier_seconds=savings, tokens=dict(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("raw", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.write_text(json.dumps(check(args.raw), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
