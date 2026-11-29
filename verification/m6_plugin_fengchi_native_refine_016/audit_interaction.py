"""Bind actual 016 app items to original native stdio, local evidence and audit captures."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit_capture import pin, read, save
from audit_versions import Snapshot, compare_target, domain

SERVICES = {
    "blender_native": {"get_addon_status", "get_scene_info", "look", "execute_blender_code"},
    "human_eye_observe": {"observe_eye_region"},
}


def compact(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def timed_file(raw_path, stamps_path):
    stamps = (json.loads(x) for x in stamps_path.read_bytes().splitlines())
    with raw_path.open("rb") as stream:
        for note in stamps:
            if stream.tell() != note["offset"]:
                raise ValueError("noncontiguous_timed_archive")
            raw = stream.read(note["bytes"])
            if len(raw) != note["bytes"]:
                raise ValueError("truncated_timed_archive")
            yield {**note, "raw_sha256": sha256(raw).hexdigest(), "decoded": json.loads(raw)}
        if stream.read(1):
            raise ValueError("timed_archive_contains_unexplained_bytes")


def native_components(attempt):
    rows, archive = [], []
    for seq in sorted((attempt / "connector").glob("*/SPAWN.json")):
        owner = seq.parent
        pending = {}
        txpath, rxpath = owner / "TX.jsonl", owner / "RX.jsonl"
        txclock, rxclock = owner / "TX_CLOCK.jsonl", owner / "RX_CLOCK.jsonl"
        for note in timed_file(txpath, txclock):
            message = note["decoded"]
            if message.get("method") == "tools/call":
                pending[message["id"]] = note
        bindings = {item["native_request_id"]: path for path in sorted(owner.glob("audit_*/BINDING.json"))
                    if (item := read(path))}
        for note in timed_file(rxpath, rxclock):
            msg = note["decoded"]
            key = msg.get("id")
            request = pending.pop(key, None)
            if request:
                audit = bindings.get(key)
                params = request["decoded"]["params"]
                rows.append({"request": request["decoded"], "reply": msg, "rpc_id": key,
                    "name": params["name"], "arguments": params.get("arguments", {}),
                    "server": "blender_native", "request_ns": request["at_ns"], "native_rx_ns": note["at_ns"],
                    "forwarded_ns": note["forwarded_ns"], "reply_sha256": note["raw_sha256"],
                    "response_bytes": note["bytes"], "archive": pin(seq),
                    "request_frame": {k: v for k, v in request.items() if k != "decoded"},
                    "reply_frame": {k: v for k, v in note.items() if k != "decoded"},
                    "audit": pin(audit) if audit else None})
        archive.append({"pid": int(owner.name), "process": pin(seq), "tx": pin(txpath), "rx": pin(rxpath),
                        "txclock": pin(txclock), "rxclock": pin(rxclock),
                        "close": pin(owner / "CLOSE.json") if (owner / "CLOSE.json").exists() else None,
                        "unanswered_requests": [value["decoded"] for value in pending.values()]})
    return rows, archive


def raw_slice(stream, offset, size):
    stream.seek(offset)
    raw = stream.read(size)
    if len(raw) != size:
        raise ValueError("incomplete_native_observer_archive")
    return raw, json.loads(raw)


def observer_components(attempt):
    rows, archive = [], []
    for wire in sorted((attempt / "observer").glob("*/WIRE.jsonl")):
        owner = wire.parent
        txpath, rxpath = owner / "MCP_IN.bin", owner / "MCP_OUT.bin"
        jobs = 0
        with txpath.open("rb") as tx, rxpath.open("rb") as rx:
            for note in (json.loads(row) for row in wire.read_bytes().splitlines()):
                request_raw, req = raw_slice(tx, note["input_offset"], note["input_bytes"])
                response_raw, resp = raw_slice(rx, note["output_offset"], note["output_bytes"])
                if req.get("method") != note["method"] or req["id"] != resp["id"] or req["id"] != note["id"]:
                    raise ValueError("mismatched_observer_rpc_frame")
                if req["method"] == "tools/call":
                    jobs += 1
                    folder = owner / f"{jobs:03d}"
                    assert read(folder / "MCP_REQUEST.json") == req
                    rows.append({"request": req, "reply": resp, "rpc_id": req["id"], "name": req["params"]["name"],
                                 "arguments": req["params"].get("arguments", {}), "server": "human_eye_observe",
                                 "request_ns": note["received_ns"], "native_rx_ns": note["before_reply_ns"],
                                 "forwarded_ns": note["before_reply_ns"], "reply_sha256": sha256(response_raw).hexdigest(),
                                 "response_bytes": len(response_raw), "archive": pin(wire), "audit": None,
                                 "request_frame": {"offset": note["input_offset"], "bytes": len(request_raw),
                                                   "sha256": sha256(request_raw).hexdigest()},
                                 "reply_frame": {"offset": note["output_offset"], "bytes": len(response_raw),
                                                 "sha256": sha256(response_raw).hexdigest()},
                                 "observer_native": pin(folder / "NATIVE_OBSERVED.json") if (folder / "NATIVE_OBSERVED.json").exists() else None,
                                 "observer_clock": pin(folder / "NATIVE_CLOCK.json") if (folder / "NATIVE_CLOCK.json").exists() else None,
                                 "observer_encode": pin(folder / "ENCODE.json") if (folder / "ENCODE.json").exists() else None,
                                 "observer_error": pin(folder / "ERROR.json") if (folder / "ERROR.json").exists() else None})
        archive.append({"pid": int(owner.name), "wire": pin(wire), "tx": pin(txpath), "rx": pin(rxpath),
                        "close": pin(owner / "CLOSED.json") if (owner / "CLOSED.json").exists() else None})
    return rows, archive


def matches_projection(actual, provider, is_error=False):
    if actual == provider:
        return "exact_content_blocks"
    if len(actual) != 1 or actual[0].get("type") != "text":
        return None
    serialized = compact({"content": provider, "isError": is_error})
    alternate = compact({"content": provider})
    displayed = actual[0].get("text", "")
    if displayed in (serialized, alternate):
        return "exact_serialized_content"
    marker = list(re.finditer(r"…([0-9]+) chars truncated…", displayed))
    if len(marker) == 1:
        span = marker[0]
        front, back = displayed[:span.start()], displayed[span.end():]
        if any(s.startswith(front) and s.endswith(back) and len(s) == len(front)+len(back)+int(span[1])
               for s in (serialized, alternate)):
            return "exact_visible_serialized_prefix_suffix_with_host_truncation"
    return None


def app_events(attempt, turn):
    timed = timed_file(attempt / "app_protocol/RX.jsonl", attempt / "app_protocol/RX_TIMES.jsonl")
    frames, chunks, messages, completed = [], {}, [], {}
    for item in timed:
        msg = item.pop("decoded")
        params = msg.get("params") or {}
        if params.get("turnId") != turn["turn_id"]:
            continue
        method = msg.get("method")
        frames.append({**item, "method": method})
        if method == "item/agentMessage/delta":
            chunks.setdefault(params["itemId"], []).append({**item, "delta": params["delta"]})
        if method == "item/completed":
            result = params["item"]
            if result["type"] == "mcpToolCall":
                completed[result["id"]] = {**item, "item": result}
            if result["type"] == "agentMessage" and result.get("phase") in (None, "commentary", "final_answer"):
                deltas = chunks.pop(result["id"], [])
                messages.append({"complete": item, "id": result["id"], "phase": result.get("phase"),
                                 "text": result["text"], "deltas": deltas,
                                 "exact_deltas": bool(deltas) and "".join(r["delta"] for r in deltas) == result["text"]})
    return frames, messages, completed


def image_archive(content, output, label):
    evidence = []
    for i, block in enumerate(content):
        if block["type"] != "image":
            continue
        data = b64decode(block["data"], validate=True)
        with Image.open(BytesIO(data)) as image:
            size, extension = image.size, str(image.format).lower()
            if extension not in {"png", "jpeg", "webp"}:
                raise ValueError("unrecognized_actual_tool_image_format")
            image.verify()
        path = output / f"{label}_{i+1:02d}.{extension}"
        with path.open("xb") as stream:
            stream.write(data)
        evidence.append({"native_png_or_jpeg": pin(path), "dimensions": size,
                         "provider_mimeType": block.get("mimeType")})
    return evidence


def call_record(index, tool, finish, raw, image_root):
    subject = tool["item"]
    tool_name = subject["tool"]
    server = subject["server"]
    app_response = subject.get("result") or {}
    received = app_response.get("content", [])
    matches = []
    for source in raw:
        if source["server"] != server or source["name"] != tool_name or source["arguments"] != subject.get("arguments"):
            continue
        meta = source["request"]["params"].get("_meta") or {}
        if meta.get("callId") and meta["callId"] != subject["id"]:
            continue
        if source["native_rx_ns"] > tool["closed_ns"]:
            continue
        result = source["reply"].get("result") or {}
        primary = result.get("content") or []
        if matched := matches_projection(received, primary, result.get("isError", False)):
            matches.append((source, matched))
    actual = {"index": index, "item_id": subject["id"], "tool": tool_name, "server": server,
              "arguments": subject.get("arguments"), "app_status": subject["status"],
              "request_began_ns": tool["begin_ns"], "app_received_ns": tool["closed_ns"],
              "app_completion_frame": {k: v for k, v in finish.items() if k != "item"} if finish else None,
              "app_projection_bytes": len(compact(received).encode("utf8")),
              "app_direct_image_blocks": sum(x.get("type") == "image" for x in received),
              "provider_internal_image_visibility": None, "num_wire_matches": len(matches)}
    if len(matches) != 1:
        return actual
    source, match = matches[0]
    body = source["reply"].get("result") or {}
    content = body.get("content") or []
    texts = [part["text"] for part in content if part["type"] == "text"]
    service_error = next((text for text in texts if text.lstrip().startswith(("Error:", "Error ", "Code execution failed"))), None)
    actual.update(match=match, raw={k: v for k, v in source.items() if k not in {"request", "reply"}},
                  images=image_archive(content, image_root, f"frame{index:02d}"),
                  native_content_text=texts, native_content_text_bytes=sum(len(text.encode("utf8")) for text in texts),
                  actual_error=body.get("isError", False) or source["reply"].get("error") or service_error,
                  service_text_reports_error=service_error is not None)
    raw.remove(source)
    return actual


def version_evidence(attempt, calls, snapshot_baseline, target, allowed):
    first = Snapshot(snapshot_baseline)
    permitted = domain(allowed, "near_target_eye", first.meshes[target]["mesh"]["vertices"])
    previous = first
    rows = []
    for call in calls:
        record = call.get("raw")
        audit = record.get("audit") if record else None
        if not audit:
            continue
        stamp = read(audit["path"])
        assert stamp["native_request_id"] == record["rpc_id"] and stamp["reply_sha256"] == record["reply_sha256"]
        assert stamp["native_rx_ns"] == record["native_rx_ns"] <= stamp["capture_started_ns"] <= stamp["capture_ended_ns"]
        assert stamp["capture_ended_ns"] <= record["forwarded_ns"]
        if not stamp.get("capture"):
            rows.append({"status": "unknown", "binding": audit, "item_id": call["item_id"],
                         "reason": "capture_failed_before_native_read"})
            continue
        path = Path(audit["path"]).parent / "snapshot/RESULT.json"
        ver = Snapshot(path)
        assert ver.receipt == stamp["capture"]
        assert ver.receipt["expected_pid"] == first.receipt["expected_pid"]
        assert stamp["capture_started_ns"] <= ver.receipt["began_ns"] <= ver.receipt["end_ns"] <= stamp["capture_ended_ns"]
        overlap = stamp["possible_concurrent_native_execute"]
        eligible_time = ver.receipt["began_ns"] >= previous.receipt["end_ns"] and not overlap
        rows.append({"status": "observed" if ver.capable and eligible_time else "unknown",
                     "item_id": call["item_id"], "actual_native_reply_error": call.get("actual_error"),
                     "actual_nonzero_observed_at_ns": ver.receipt["end_ns"] if ver.capable and eligible_time else None,
                     "client_observed_at_ns": call["app_received_ns"],
                     "binding": audit, "snapshot": pin(path), "possible_overlap": overlap,
                     "absolute_vs_initial": compare_target(first, ver, target, permitted),
                     "increment_vs_previous_capture": compare_target(previous, ver, target, permitted),
                     "own_capture_wall_ns": ver.receipt["end_ns"] - ver.receipt["began_ns"],
                     "snapshot_blender_cpu_ns": ver.receipt.get("proof", {}).get("native_cpu_ns"),
                     "snapshot_sidecar_cpu_ns": ver.receipt["client_cpu_ns"]})
        previous = ver
    scoped = next((row for row in rows if row["status"] == "observed" and
                   row["absolute_vs_initial"]["status"] == "effective_scope_qualified" and
                   row["increment_vs_previous_capture"]["status"] == "effective_scope_qualified"), None)
    first_change = next((row for row in rows if row["status"] == "observed" and
                         row["absolute_vs_initial"]["status"] in {"nonzero_observed", "effective_scope_qualified"}), None)
    return {"baseline": pin(snapshot_baseline), "layers_domain": pin(allowed), "rows": rows,
            "first_nonzero": first_change, "first_scope_qualified_draft": scoped}


def audit(attempt, output, baseline=None, target=None, allowed=None):
    output.mkdir(parents=True, exist_ok=False)
    images = output / "observed_images"
    images.mkdir()
    native, native_archives = native_components(attempt)
    observer, observer_archives = observer_components(attempt)
    raw = native + observer
    turn_path = attempt / "turn_1/TURN.json"
    turn = read(turn_path)
    frames, text, observed = app_events(attempt, turn)
    calls = []
    for index, tool in enumerate(turn["tools"], 1):
        item = tool["item"]
        exact = observed.get(item["id"])
        if exact:
            assert exact["item"] == item and exact["at_ns"] == tool["closed_ns"]
        calls.append(call_record(index, tool, exact, raw, images))
    result = {"status": "raw_interaction_audited", "source": pin(__file__),
              "turn": pin(turn_path), "posted_ns": turn["posted_ns"],
              "final_ns": turn.get("final_ns"), "terminal_ns": turn.get("turn_terminal_ns"),
              "runtime_archives": native_archives+observer_archives,
              "matched_tool_calls": sum(row["num_wire_matches"] == 1 for row in calls),
              "app_count": len(calls), "started_tool_attempts": turn.get("started_tool_attempts"),
              "app_clocked_frames": frames,
              "unmatched_business_requests": [{k: value for k, value in record.items() if k not in {"request", "reply"}}
                                              for record in raw],
              "model_as_reported": turn.get("model_changes"), "token_usage": turn.get("token_usage_notifications"),
              "user_text_streams": text, "calls": calls,
              "opaque_visual_review_needed": True, "format_clock_source": "local Windows performance counter"}
    if baseline is not None:
        result["versions"] = version_evidence(attempt, calls, baseline, target, allowed)
    save(output / "RESULT.json", result)
    print(pin(output / "RESULT.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--target")
    parser.add_argument("--domain", type=Path)
    args = parser.parse_args()
    if bool(args.baseline) != bool(args.target and args.domain):
        parser.error("--baseline requires --target and --domain")
    audit(args.attempt, args.output, args.baseline, args.target, args.domain)
