"""Recompute formal 023 image provenance and visible timing before visual grading."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter
import ctypes
from hashlib import sha256
import json
from pathlib import Path
import random
from time import perf_counter_ns
import traceback

import run023 as run


def clean_relay(root, app_close):
    stop = root/"CLOSE.json"
    if stop.is_file():
        close = run.read(stop)
        run.need(close["downstream_exit"] == 0 and close["readers_finished"] and not close["issues"]
                 and not close["pending_tool_ids"], "Unqualified server cleanup")
        return {"scope": "individual_relay_and_child_exit", "receipt": run.pin(stop)}
    # The App closes its entire job after its normal exit. Some detached relay
    # pipes disappear before the child's Python close receipt can be written.
    run.need(app_close["exit_code"] == 0 and app_close["readers_joined"] and not app_close["forced"]
             and not app_close["pids"], "App did not confirm its job was empty")
    spawn = run.read(root/"SPAWN.json")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    absent = []
    for pid in (spawn["wrapper"], spawn["downstream"]):
        handle = kernel.OpenProcess(0x1000, False, pid)
        if handle:
            kernel.CloseHandle(handle)
            raise RuntimeError(f"Recorded private PID {pid} is still present")
        run.need(ctypes.get_last_error() == 87, f"Could not verify absence of PID {pid}")
        absent.append(pid)
    return {"scope": "empty_app_job_and_absent_recorded_pids", "pids_absent": absent,
            "individual_exit_code_available": False}


def responses(leaf, budget, app_close):
    output, readers = [], {}
    for entry in budget["requests"]:
        run.need(entry["namespace"] == run.SERVER and entry["tool"] == run.TOOL, "Unowned relay request")
        root = leaf / "service_wire" / str(entry["wrapper_pid"])
        if root not in readers:
            inbound = {str(row["id"]): (row, raw) for raw in (root/"IN.jsonl").read_bytes().splitlines(keepends=True)
                       if (row := json.loads(raw)).get("method") == "tools/call"}
            outbound = {str(row["id"]): (row, raw) for raw in (root/"OUT.jsonl").read_bytes().splitlines(keepends=True)
                        if "id" in (row := json.loads(raw))}
            readers[root] = inbound, outbound, clean_relay(root, app_close)
        incoming, outgoing, cleanup = readers[root]
        rid = entry["request_id"]
        request, raw_request = incoming[rid]
        run.need(sha256(raw_request).hexdigest() == entry["sha256"], "Relayed request digest differs")
        found = outgoing.get(rid)
        data = found[0].get("result") if found else None
        run.need(entry.get("wire_returned_ns") is None or data is not None, "Observed downstream reply was lost")
        output.append({"clock": entry, "server": run.SERVER, "tool": run.TOOL,
            "args": request["params"]["arguments"], "provider_reply": data,
            "wire_out": run.pin(root/"OUT.jsonl"), "cleanup": cleanup, "wire_tx_bytes": len(raw_request),
            "wire_rx_bytes": len(found[1]) if found else 0})
    return output


def exact_model_frames(events, thread, turn):
    frames = []
    for timestamp, frame in events:
        if frame.get("method") != "rawResponseItem/completed":
            continue
        params = frame["params"]
        if params["threadId"] != thread or params["turnId"] != turn:
            continue
        raw = params["item"]
        rows = raw.get("output")
        if raw.get("type") not in {"custom_tool_call_output", "function_call_output"} or type(rows) is not list:
            continue
        images = [r for r in rows if r.get("type") == "input_image"]
        if not images:
            continue
        decoded = []
        for image in images:
            header, payload = image["image_url"].split(",", 1)
            run.need(header == "data:image/png;base64", "Model history contained another media representation")
            data = b64decode(payload, validate=True)
            decoded.append({"sha256": sha256(data).hexdigest(), "bytes": len(data),
                            "dimensions": run.repair.r1.read_dimensions(data), "detail": image.get("detail")})
        frames.append({"time": timestamp, "call_id": raw.get("call_id"), "images": decoded})
    return frames


def attach(qualified, model_frames, tool_end_ns):
    desired = [r["sha256"] for r in qualified["images"].values()]
    window = []
    for frame in model_frames:
        if tool_end_ns is None or frame["time"]["at_ns"] < tool_end_ns - 20_000_000:
            continue
        for offset in range(len(frame["images"]) - len(desired) + 1):
            segment = frame["images"][offset:offset+len(desired)]
            if [row["sha256"] for row in segment] == desired:
                window.append((frame, offset))
    if not window:
        return None
    earliest, offset = min(window, key=lambda x: x[0]["time"]["at_ns"])
    return {**earliest, "mcp_segment_start": offset, "mcp_segment_end": offset+len(desired)}

def audit_slot(file, destination):
    destination.mkdir(exist_ok=True)
    receipt = run.read(file)
    leaf = file.parent
    fields = {"receipt": run.pin(file), "state": receipt["status"], "post_count": receipt["observed_turn_submissions"],
              "total_ms": (receipt["ended_ns"]-receipt["began_ns"])/1e6,
              "cleanup": {k: receipt.get(k) for k in ("app_close", "gui_close")},
              "process_costs": {name: run.read(leaf/path) for name,path in
                  (("app","APP_CPU.json"),("blender","native/GUI_CPU.json"),("controller","CONTROLLER_CPU.json"))
                  if (leaf/path).is_file()}}
    if receipt["observed_turn_submissions"] != 1 or not receipt.get("turns"):
        return fields
    turn, = [run.read(run.repair.checked(ref)) for ref in receipt["turns"]]
    posted = turn["posted_ns"]
    wire = run.prior.prior.wire if hasattr(run.prior.prior, "wire") else None
    if wire is None:
        # Read the unchanged archived App envelope parser from 018.
        src = run.SETUP.HERE / "observe" / "audit_formal_wire.py"
        wire = run.SETUP.ctl.load("draft023_wire_reader", src)
    inbound = wire.app_frames(leaf/"app_protocol")
    thread = receipt["opened"]["thread_id"]
    rows, summaries, ack, notices = wire.session_events(inbound, thread)
    budget = run.read(run.repair.checked(receipt["budget"]))
    ports, gaps = wire.match_app(rows, responses(leaf, budget, receipt["app_close"]))
    run.need(not gaps, "MCP reply not linked to unique actual App item")
    model_frames = exact_model_frames(inbound, thread, turn["turn_id"])
    calls = []
    for item in ports:
        if item["server"] != run.SERVER:
            continue
        up = item.get("upstream")
        end = item["end"]
        stamp = None if end is None else end["at_ns"]
        got = item["result"]
        exact = up and got and got["content"] == (up["provider_reply"] or {}).get("content")
        entry = {"received_ms": None if stamp is None or posted is None else (stamp-posted)/1e6,
                 "arguments": item["args"], "status": item["status"], "server_exact": bool(exact),
                 "item": item["item_id"], "pictures": [], "service_bytes": up["wire_rx_bytes"] if up else 0}
        if up and up["provider_reply"] and not up["provider_reply"].get("isError") and item["args"].get("op") == "view_preview":
            qualified = run.role_frames(up["provider_reply"], destination/f"view_{len(calls)+1:02d}")
            evidence = attach(qualified, model_frames, stamp)
            entry.update(view_set=qualified["view_set"], pictures=qualified["images"],
                         image_bytes=qualified["payload_bytes"], model_content=evidence,
                         model_evidence_ms=(evidence["time"]["at_ns"]-posted)/1e6 if evidence and posted else None,
                         completion_event_only_text=bool(got and len(got["content"])==1 and got["content"][0]["type"]=="text"))
        if up:
            cb = up["clock"]
            start, back = cb["wire_sent_ns"], cb["wire_returned_ns"]
            entry["relay_cleanup"] = up["cleanup"]
            entry["provider_wall_ms"] = None if None in (start, back) else (back-start)/1e6
        calls.append(entry)
    visible = run.read(run.repair.checked(turn["visible"]))
    messages = [{"ms": (x["at_ns"]-posted)/1e6, "event": x["event"], "item": x["item_id"],
                 "text": x["text"], "phase": x.get("phase")} for x in visible] if posted is not None else []
    last_usage = turn["token_usage"][-1]["tokenUsage"] if turn["token_usage"] else None
    elapsed = lambda stamp: None if None in (stamp, posted) else (stamp-posted)/1e6
    by_role = {}
    for call in calls:
        for role in call["pictures"]:
            if call["model_evidence_ms"] is not None:
                by_role.setdefault(role, call["model_evidence_ms"])
    summary = {"decision_stream": messages, "images_first_received_ms": by_role,
               "actual_calls": calls, "final_ms": elapsed(turn.get("final_ns")), "turn_end_ms": elapsed(turn.get("turn_terminal_ns")),
               "model_image_events": model_frames, "usage": last_usage, "errors": turn.get("errors", []), "model_notifications": turn.get("model_notifications", []),
               "host_metadata": turn.get("host_metadata"), "billing": "Existing Pro account; dollar costs not provided by App relay",
               "prompt": run.pin(leaf/"turn_1/PROMPT.json"), "turn": run.pin(leaf/"turn_1/TURN.json")}
    return {**fields, **summary}


def audit(formal, output):
    output.mkdir(exist_ok=False)
    start = perf_counter_ns()
    data = run.read(formal)
    reports = []
    order = [x["id"] for x in data["slots"] if x["observed_turn_submissions"] == 1]
    random.Random(23199).shuffle(order)
    anon = {key: f"T{n:02}" for n, key in enumerate(order, 1)}
    anonymized = []
    for slot in data["slots"]:
        neutral = anon.get(slot["id"])
        row = {**slot, "anonymous": neutral}
        if exact := slot.get("receipt"):
            try:
                report = audit_slot(run.repair.checked(exact), output/(neutral or slot["id"]))
            except (OSError, RuntimeError, ValueError, KeyError, AssertionError):
                report = {"state": "wire_audit_failed", "audit_error": traceback.format_exc(), "receipt": exact}
            row["audit"] = report
            if neutral is not None and "decision_stream" in report:
                anonymized.append({
                    "id": neutral, "case": slot["case"], "messages": report["decision_stream"],
                    "available": report["images_first_received_ms"], "closed": report["turn_end_ms"]})
        reports.append(row)
    anonymized.sort(key=lambda x: x["id"])
    run.put(output/"ANONYMOUS_TEXT.json", anonymized)
    run.put(output/"AUDIT.json", {"source": run.pin(formal), "rows": reports,
        "anonymous_text": run.pin(output/"ANONYMOUS_TEXT.json"), "analysis_ns": perf_counter_ns()-start,
        "observed_states": dict(Counter(x["status"] for x in reports))})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("formal", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot", action="store_true")
    a = parser.parse_args()
    if a.pilot:
        a.output.mkdir(exist_ok=False)
        report = audit_slot(run.repair.checked(run.read(a.formal)["receipt"]), a.output)
        run.put(a.output/"MODEL_ROUTE.json", report)
    else:
        audit(a.formal, a.output)
