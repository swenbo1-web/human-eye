"""Bind client-visible app-server events to original relay traffic on the shared QPC clock."""
from __future__ import annotations

import json
from pathlib import Path

from study import COMMON, SHORT, pin, read


TOOLS = {*COMMON, SHORT}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def received(protocol):
    rx = protocol / "RX.jsonl"
    clock = protocol / "RX_TIMES.jsonl"
    payload = rx.read_bytes()
    offset = 0
    last = 0
    frames = []
    for index, line in enumerate(clock.read_bytes().splitlines(), 1):
        tick = json.loads(line)
        stop = offset + tick["bytes"]
        if tick["offset"] != offset or tick["at_ns"] < last or stop > len(payload):
            raise ValueError("protocol bytes or monotonic timestamp diverges")
        raw = payload[offset:stop]
        if not raw.endswith(b"\n"):
            raise ValueError("receive record is not a complete protocol frame")
        frames.append({"index": index, "at_ns": tick["at_ns"], "offset": offset, "message": json.loads(raw)})
        offset, last = stop, tick["at_ns"]
    if offset != len(payload):
        raise ValueError("unclocked inbound protocol bytes")
    return frames, {"RX": pin(rx), "RX_TIMES": pin(clock)}


def completed_app_calls(frames, thread, turn):
    active, complete = {}, []
    for frame in frames:
        row = frame["message"]
        p = row.get("params") or {}
        item = p.get("item") or {}
        if p.get("threadId") != thread or p.get("turnId") != turn or item.get("type") != "mcpToolCall":
            continue
        if item.get("server") != "current_scene" or item.get("tool") not in TOOLS:
            continue
        key = item["id"]
        if row["method"] == "item/started":
            active[key] = (frame, item)
        elif row["method"] == "item/completed":
            opened = active.pop(key, None)
            complete.append({"item": item, "started_ns": opened[0]["at_ns"] if opened else None,
                             "delivered_ns": frame["at_ns"],
                             "rx_frame_index": frame["index"]})
    for frame, item in active.values():
        complete.append({"item": item, "started_ns": frame["at_ns"], "delivered_ns": None,
                         "rx_frame_index": frame["index"]})
    return complete


def body_from(value):
    if not isinstance(value, dict) or "error" in value:
        return None
    if "content" not in value and isinstance(value.get("result"), dict):
        value = value["result"]
    if value.get("isError"):
        return None
    structured = value.get("structuredContent")
    if isinstance(structured, dict) and ("result_kind" in structured or "facts" in structured):
        return structured
    for item in value.get("content", []):
        if item.get("type") != "text":
            continue
        try:
            parsed = json.loads(item["text"])
        except (KeyError, TypeError, ValueError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def last_packet(path):
    return read(path) if path.is_file() and path.stat().st_size else None


def read_relay(cell, posted, terminal):
    out = []
    for folder in sorted(cell.glob("scene_link_*")):
        log = folder / "AUDIT.jsonl"
        events = [json.loads(line) for line in log.read_bytes().splitlines() if line] if log.is_file() else []
        for clock in sorted(folder.glob("rpc_*/TIMING.json")):
            d = read(clock)
            first_ns = d["monotonic_received_ns"]
            if d["method"] != "tools/call" or not posted <= first_ns <= terminal:
                continue
            stage = clock.parent
            raw_tx, raw_rx = stage / "RELAY_TX.bin", stage / "RELAY_RX.bin"
            request = read(raw_tx)
            response = last_packet(raw_rx)
            params = request["params"]
            out_tx, out_rx = stage / "ORDINARY_TX.bin", stage / "ORDINARY_RX.bin"
            ordinary_request, ordinary_response = last_packet(out_tx), last_packet(out_rx)
            oid = str((ordinary_request or {}).get("id"))
            trace = [x for x in events if x.get("event") == "request_trace"
                     and str(x["trace"]["annotations"].get("mcp_request_id")) == oid]
            trace = trace[0] if len(trace) == 1 else None
            work = None
            if trace:
                found = [x.get("task_work") for x in events if x.get("event") == "observe"
                         and x.get("request_id") == trace.get("request_id")]
                if len(found) == 1:
                    work = found[0]
            files = {name: pin(path) for name, path in (
                ("relay_tx", raw_tx), ("relay_rx", raw_rx), ("ordinary_tx", out_tx),
                ("ordinary_rx", out_rx), ("blender_tx", stage / "BLENDER_TX.bin"),
                ("blender_rx", stage / "BLENDER_RX.bin"), ("clock", clock), ("audit", log)) if path.is_file()}
            out.append({
                "relay": folder.name, "tool": params["name"], "arguments": params.get("arguments", {}),
                "received_ns": first_ns, "relay_sent_ns": d["monotonic_sent_ns"],
                "raw_relay_fault": d.get("failed", False), "public_response": response,
                "public_body": body_from(response), "ordinary_body": body_from(ordinary_response),
                "ordinary_arguments": (ordinary_request or {}).get("params", {}).get("arguments"),
                "ordinary_error": (ordinary_response or {}).get("error"),
                "public_error": (response or {}).get("error"),
                "ordinary_reply_is_error": bool(((ordinary_response or {}).get("result") or {}).get("isError")),
                "trace": trace, "work": work, "files": files, "app": None,
            })
    return sorted(out, key=lambda r: (r["received_ns"], r["relay"], r["files"]["clock"]["path"]))


def correlate(relay_calls, app_calls):
    unmatched = set(range(len(relay_calls)))
    app_no_relay = []
    for app in app_calls:
        if app["delivered_ns"] is None:
            app_no_relay.append(app)
            continue
        item = app["item"]
        key = canonical(item.get("arguments") or {})
        choices = [i for i in sorted(unmatched) if relay_calls[i]["tool"] == item["tool"]
                   and canonical(relay_calls[i]["arguments"]) == key
                   and relay_calls[i]["relay_sent_ns"] <= app["delivered_ns"]]
        # An identical concurrent call may yield the same external result. Keep
        # its send ordering; require matching returned facts to assign delivery.
        body = body_from(item.get("result"))
        if body is not None:
            choices = [i for i in choices if canonical(relay_calls[i]["public_body"]) == canonical(body)]
        if choices:
            i = choices[0]
            unmatched.remove(i)
            relay_calls[i]["app"] = app
        else:
            app_no_relay.append(app)
    return app_no_relay


def text_streams(frames, thread, turn):
    items = {}
    for frame in frames:
        row = frame["message"]
        p = row.get("params") or {}
        if p.get("threadId") != thread or p.get("turnId") != turn:
            continue
        method = row.get("method")
        if method == "item/agentMessage/delta":
            key, chunk = p["itemId"], p.get("delta")
            if isinstance(chunk, str):
                state = items.setdefault(key, {"item_id": key, "chunks": [], "complete": None})
                state["chunks"].append({"at_ns": frame["at_ns"], "text": chunk, "rx_frame_index": frame["index"]})
        elif method == "item/completed" and p.get("item", {}).get("type") == "agentMessage":
            item = p["item"]
            state = items.setdefault(item["id"], {"item_id": item["id"], "chunks": [], "complete": None})
            state["complete"] = {"at_ns": frame["at_ns"], "text": item["text"], "phase": item.get("phase"),
                                 "rx_frame_index": frame["index"]}
    for item in items.values():
        exact = item["complete"] and item["chunks"] and (
            "".join(chunk["text"] for chunk in item["chunks"]) == item["complete"]["text"])
        item["stream_reconstructable"] = bool(exact)
    return list(items.values())

