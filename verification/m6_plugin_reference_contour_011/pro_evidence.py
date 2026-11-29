"""Reconcile observed app frames with the owned service receipts and clocks."""
from __future__ import annotations

from base64 import b64decode
from hashlib import file_digest, sha256
import json
from pathlib import Path
from time import perf_counter_ns


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def interval(a, b):
    return b - a if a is not None and b is not None else None


def file_pin(path):
    return pin(path) if path.is_file() else None


def app_items(turn):
    for call in (turn or {}).get("tools", []):
        item = call["item"]
        content = (item.get("result") or {}).get("content") or []
        texts = [block["text"] for block in content if block.get("type") == "text"]
        images = []
        for block in content:
            if block.get("type") == "image" and "data" in block:
                raw = b64decode(block["data"], validate=True)
                images.append({"bytes": len(raw), "sha256": sha256(raw).hexdigest()})
        yield {
            "item_id": item["id"], "name": item["tool"], "arguments": item["arguments"], "status": item["status"],
            "closed_ns": call["closed_ns"], "begin_ns": call["begin_ns"], "images": images,
            "text_bytes": sum(len(text.encode("utf8")) for text in texts),
            "json_text_sha256": sha256(texts[0].encode("utf8")).hexdigest() if len(texts) == 1 else None,
        }


def native_calls(root):
    result = []
    for job in sorted((root / "business").glob("[0-9][0-9][0-9]")):
        req = read(job / "MCP_REQUEST.json")
        rsp = read(job / "MCP_REPLY_META.json") if (job / "MCP_REPLY_META.json").is_file() else None
        stages = []
        for clock in sorted(job.glob("*/CLOCK.json")):
            stage = read(clock)
            receipt = clock.parent / "BLENDER_RESULT.json"
            stage.update(operation=clock.parent.name, clock=pin(clock), receipt=file_pin(receipt),
                         raw_tx=file_pin(clock.parent / "NATIVE_TX.bin"), raw_rx=file_pin(clock.parent / "NATIVE_RX.bin"))
            if receipt.is_file():
                observed = read(receipt)
                stage["pid"] = observed.get("owned_blender_pid")
                stage["backend_metrics"] = {k: observed[k] for k in ("vertex_count", "triangle_count", "object_count",
                    "capture_ns", "stage_ns", "metrics", "timings_ns", "vertices", "triangles", "objects")
                    if k in observed and not (k == "objects" and isinstance(observed[k], list))}
            stages.append(stage)
        name = req["params"]["name"]
        args = req["params"].get("arguments", {})
        entry = {"name": name, "arguments": args, "request": pin(job / "MCP_REQUEST.json"),
                 "response": file_pin(job / "MCP_REPLY_META.json"), "native": stages, "business_index": int(job.name)}
        if rsp:
            compact = json.dumps(rsp["result"], ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf8")
            entry.update(begin_ns=rsp["begin_ns"], end_ns=rsp["end_ns"], images=rsp["images"],
                         body_bytes=len(compact), body_sha256=sha256(compact).hexdigest(),
                         mcp_result_bytes=rsp["result_bytes"], body_status=rsp["result"].get("status"),
                         tool_error=rsp["is_error"])
        result.append(entry)
    return result


def build(folder, result, turn):
    began = perf_counter_ns()
    root = folder / "server"
    calls, from_app = native_calls(root), list(app_items(turn))
    for row in from_app:
        candidates = [call for call in calls if call["name"] == row["name"] and call["arguments"] == row["arguments"]
                      and call.get("body_sha256") == row["json_text_sha256"] and call.get("images") == row["images"]
                      and call.get("end_ns", row["closed_ns"]+1) <= row["closed_ns"]]
        row["matching_service_calls"] = [call["business_index"] for call in candidates]
    indexed = {n for row in from_app for n in row["matching_service_calls"]}
    closed = root / "STDIO_CLOSED.json"
    if closed.is_file():
        end = read(closed)
        if end["calls"] != len(calls) or end["normal_eof"] is not True:
            raise ValueError("Native stdio closure count does not match actual requests")
    staging = [pin(path) for path in sorted((root / "delivery").glob("*/PROCESS.json"))]
    terminal = (turn or {}).get("turn_terminal_ns")
    stream_path = folder / "turn_1/STREAM_BINDING.json"
    visible_stream = read(stream_path)["ordered_message_events"] if stream_path.is_file() else []
    posted = (turn or {}).get("posted_ns")
    records = (turn or {}).get("token_usage_notifications", [])
    usage = records[-1]["tokenUsage"]["total"] if records else None
    if usage and (usage["inputTokens"] + usage["outputTokens"] != usage["totalTokens"]):
        raise ValueError("Visible provider usage delta cannot be reconciled")
    imgs = [img for row in from_app for img in row["images"]]
    unique = {row["sha256"]: row["bytes"] for row in imgs}
    call_durations = [row["end_ns"] - row["begin_ns"] for row in calls if "end_ns" in row]
    backend = [stage for row in calls for stage in row["native"]]
    report = {"slot": result["slot"], "arm": result["arm"], "observed_turn_submissions": result["observed_turn_submissions"],
              "first_scene_attempt_ns": next((row["at_ns"] for row in (turn or {}).get("started_tool_attempts", [])), None),
              "first_completed_scene_tool_ns": next((row["closed_ns"] for row in from_app if row["status"] == "completed"), None),
              "first_visible_agent_delta_ns": next((row["at_ns"] for row in visible_stream if row["event"].endswith("/delta")), None),
              "first_grounded_correct_decision_ns": None,
              "earliest_client_received_delivery_ns": next((row["closed_ns"] for row in from_app if row["name"]=="blender_deliver"
                    and any(calls[n-1].get("body_status")=="delivery_complete" for n in row["matching_service_calls"])), None),
              "final_ns": (turn or {}).get("final_ns"), "terminal_ns": terminal,
              "phase_ns": {"gui_start": interval(result["began_ns"], result.get("gui_ready_ns")),
                           "client_and_service_ready": interval(result.get("gui_ready_ns"), result.get("ready_ns")),
                           "ready_to_submit": interval(result.get("ready_ns"), posted),
                           "prompt_through_terminal": interval(posted, terminal),
                           "terminal_through_close": interval(terminal, result["end_ns"]),
                           "attempt_wall": interval(result["began_ns"], result["end_ns"])},
              "service": {"stdio_close": file_pin(closed), "unmatched_business_calls": [row["business_index"]
                           for row in calls if row["business_index"] not in indexed],
                           "completed_call_wall_ns_sum": sum(call_durations),
                           "completed_call_count": len(call_durations), "service_calls": calls},
              "client": {"app_tool_items": from_app,
                         "response_text_bytes": sum(r["text_bytes"] for r in from_app),
                         "images_received": len(imgs), "unique_image_count": len(unique), "repeat_image_count": len(imgs) - len(unique),
                         "png_bytes_received": sum(i["bytes"] for i in imgs), "png_unique_bytes": sum(unique.values()),
                         "protocol_tx": file_pin(folder / "app_protocol/TX.jsonl"), "protocol_rx": file_pin(folder / "app_protocol/RX.jsonl"),
                         "protocol_rx_clock": file_pin(folder / "app_protocol/RX_TIMES.jsonl")},
              "native": {"observed_backend_job_count": len(backend), "native_socket_wall_ns_sum": sum(r["end_ns"] - r["start_ns"] for r in backend),
                         "native_socket_tx_rx_bytes": [sum(r[k] for r in backend) for k in ("tx_bytes", "rx_bytes")],
                         "render_and_readback_jobs": staging, "committed": file_pin(root / "COMMITTED.json"),
                         "delivery": file_pin(root / "DELIVERY.json"), "frontend_copy": result["input_blend"]},
              "visible_token_usage": usage, "internal_provider_charge": None, "added_paid_api_calls": 0,
              "semantic_outcome_scope": "Decision correctness and adoption are settled independently from text, actual tool payloads, and the hidden scorer."}
    report["reconciliation_ns"] = perf_counter_ns() - began
    with (folder / "OPERATIONS.json").open("x", encoding="utf8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    return report
