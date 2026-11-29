"""Reconcile 013 app-server events with the leased broker and its native receipts."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_reference_contour_011/pro_evidence.py"
spec = importlib.util.spec_from_file_location("contour_011_evidence_primitives", PRIOR)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)


def owned_instance(scope):
    lease = scope / "BUSINESS_OWNER.json"
    if not lease.is_file():
        if any(path.is_dir() for path in scope.glob("instances/*/business/[0-9][0-9][0-9]")):
            raise ValueError("business receipts exist without a lease")
        return None
    data = legacy.read(lease)
    base = (scope / "instances").resolve(strict=True)
    owner = (scope / data["relative_instance"]).resolve(strict=True)
    if owner.parent != base or owner.name != str(data["pid"]):
        raise ValueError("business owner outside the instance scope")
    if legacy.read(owner / "INSTANCE.json")["pid"] != data["pid"]:
        raise ValueError("business lease and broker identity mismatch")
    for sibling in base.iterdir():
        if sibling != owner and any(sibling.glob("business/[0-9][0-9][0-9]")):
            raise ValueError("more than one broker executed business")
    return owner


def instance_wire(path):
    files = {key: path / name for key, name in (("journal", "WIRE.jsonl"), ("tx", "MCP_IN.bin"),
                                                ("rx", "MCP_OUT.bin"), ("closed", "STDIO_CLOSED.json"),
                                                ("identity", "INSTANCE.json"))}
    if not files["journal"].is_file():
        return {"broker": str(path), "artifacts": {k: legacy.file_pin(p) for k, p in files.items()},
                "request_count": None, "tools_calls": None}
    rows = [json.loads(row) for row in files["journal"].read_bytes().splitlines()]
    size = {k: f.stat().st_size for k, f in files.items() if f.is_file()}
    progress = [0, 0]
    calls = []
    with files["tx"].open("rb") as tx, files["rx"].open("rb") as rx:
        for i, row in enumerate(rows, 1):
            if ([row["input_offset"], row["output_offset"]] != progress or row["n"] != i):
                raise ValueError("broker wire offsets lost a frame")
            request = json.loads(tx.read(row["input_bytes"]))
            wire_reply = rx.read(row["output_bytes"])
            response = json.loads(wire_reply) if wire_reply else None
            if (request.get("id") != row["id"] or request.get("method") != row["method"]
                    or response is not None and response.get("id") != row["id"]):
                raise ValueError("broker wire request/response identity mismatch")
            if row["method"] == "tools/call" and row["id"] is not None:
                calls.append({"request_id": row["id"], "name": request["params"]["name"],
                              "received_ns": row["received_ns"], "sent_ns": row["before_reply_ns"],
                              "input_bytes": row["input_bytes"], "output_bytes": row["output_bytes"],
                              "rpc_error": response.get("error") if response else None})
            progress = [progress[0] + row["input_bytes"], progress[1] + row["output_bytes"]]
    if progress != [size["tx"], size["rx"]]:
        raise ValueError("broker archived incomplete wire frames")
    return {"broker": str(path), "artifacts": {k: legacy.file_pin(p) for k, p in files.items()},
            "request_count": len(rows), "tools_calls": calls,
            "rx_tx_bytes": [size["tx"], size["rx"]]}


def transport_pairs(calls, completed):
    """Bind ordered one-to-one matches without folding repeated equal replies together."""
    seen = set()
    for item in completed:
        possible = [call["business_index"] for call in calls
                    if call["business_index"] not in seen and call["name"] == item["name"]
                    and call["arguments"] == item["arguments"]
                    and call.get("body_sha256") == item["json_text_sha256"]
                    and call.get("images") == item["images"]
                    and call.get("body_sha256") is not None
                    and call["end_ns"] <= item["closed_ns"]]
        item["matching_service_candidates"] = possible
        item["matching_service_calls"] = possible if len(possible) == 1 else []
        seen.update(item["matching_service_calls"])
    return seen


def build(folder, result, turn):
    began = perf_counter_ns()
    scope = folder / "server"
    owner = owned_instance(scope)
    streams = [instance_wire(p) for p in sorted((scope / "instances").glob("*")) if p.is_dir()]
    calls = legacy.native_calls(owner) if owner is not None else []
    by_number = {row["business_index"]: row for row in calls}
    if owner and (close := legacy.file_pin(owner / "STDIO_CLOSED.json")):
        observed = legacy.read(close["path"])
        if observed["calls"] != len(calls) or observed["normal_eof"] is not True:
            raise ValueError("business owner closure count differs from native requests")
    else:
        close = None
    for call in calls:
        meta = call["response"]
        if meta:
            body = legacy.read(meta["path"])["result"]
            call["evidence_ref"] = body.get("evidence_ref")
            call["focus_summary"] = {k: body.get("focus", {}).get(k) for k in ("side", "direction", "window")
                                     if isinstance(body.get("focus"), dict)}
            call["candidate_proposal_reference"] = body.get("proposal")
        for stage in call["native"]:
            if stage.get("pid") is not None and stage["pid"] != result.get("owned_blender_pid"):
                raise ValueError("native reply PID differs from the owned Blender")
    completed = list(legacy.app_items(turn))
    seen = transport_pairs(calls, completed)
    terminal = (turn or {}).get("turn_terminal_ns")
    posted = (turn or {}).get("posted_ns")
    usage_events = (turn or {}).get("token_usage_notifications", [])
    usage = usage_events[-1]["tokenUsage"]["total"] if usage_events else None
    if usage and usage["totalTokens"] != usage["inputTokens"] + usage["outputTokens"]:
        raise ValueError("visible provider usage delta cannot be reconciled")
    app_images = [img for row in completed for img in row["images"]]
    unique = {row["sha256"]: row["bytes"] for row in app_images}
    raw_stream = folder / "turn_1/STREAM_BINDING.json"
    stream = legacy.read(raw_stream)["ordered_message_events"] if raw_stream.is_file() else []
    stages = [stage for call in calls for stage in call["native"]]
    deliveries = [row for row in completed if row["name"] == "blender_deliver"
                  and any(by_number[n].get("body_status") == "delivery_complete" for n in row["matching_service_calls"])]
    reopens = [legacy.pin(p) for p in sorted((owner / "delivery").glob("*/PROCESS.json"))] if owner else []
    report = {
        "slot": result["slot"], "arm": result["arm"], "mode": result["mode"],
        "requested_model": {"model": result["model"], "effort": result["effort"]},
        "app_reported_route_events": (turn or {}).get("model_changes", []),
        "observed_turn_submissions": result["observed_turn_submissions"],
        "first_scene_attempt_ns": next((r["at_ns"] for r in (turn or {}).get("started_tool_attempts", [])), None),
        "first_completed_scene_tool_ns": next((r["closed_ns"] for r in completed if r["status"] == "completed"), None),
        "first_visible_agent_delta_ns": next((r["at_ns"] for r in stream if r["event"].endswith("/delta")), None),
        "first_grounded_correct_decision_ns": None,
        "earliest_client_received_delivery_ns": next((r["closed_ns"] for r in deliveries), None),
        "final_ns": (turn or {}).get("final_ns"), "terminal_ns": terminal,
        "phase_ns": {"gui_start": legacy.interval(result["began_ns"], result.get("gui_ready_ns")),
                     "client_and_service_ready": legacy.interval(result.get("gui_ready_ns"), result.get("ready_ns")),
                     "ready_to_submit": legacy.interval(result.get("ready_ns"), posted),
                     "prompt_through_terminal": legacy.interval(posted, terminal),
                     "terminal_through_close": legacy.interval(terminal, result["end_ns"]),
                     "attempt_wall": legacy.interval(result["began_ns"], result["end_ns"])},
        "service": {"business_lease": legacy.file_pin(scope / "BUSINESS_OWNER.json"),
                    "instances": streams, "stdio_close": close, "service_calls": calls,
                    "unmatched_business_calls": [row["business_index"] for row in calls if row["business_index"] not in seen],
                    "completed_call_count": sum("end_ns" in row for row in calls),
                    "completed_call_wall_ns_sum": sum(row["end_ns"] - row["begin_ns"] for row in calls if "end_ns" in row)},
        "client": {"app_tool_items": completed,
                   "response_text_bytes": sum(r["text_bytes"] for r in completed),
                   "images_received": len(app_images), "unique_image_count": len(unique),
                   "repeat_image_count": len(app_images) - len(unique),
                   "png_bytes_received": sum(i["bytes"] for i in app_images), "png_unique_bytes": sum(unique.values()),
                   "protocol_tx": legacy.file_pin(folder / "app_protocol/TX.jsonl"),
                   "protocol_rx": legacy.file_pin(folder / "app_protocol/RX.jsonl"),
                   "protocol_rx_clock": legacy.file_pin(folder / "app_protocol/RX_TIMES.jsonl")},
        "native": {"observed_backend_job_count": len(stages),
                   "native_socket_wall_ns_sum": sum(r["end_ns"] - r["start_ns"] for r in stages),
                   "native_socket_tx_rx_bytes": [sum(r[k] for r in stages) for k in ("tx_bytes", "rx_bytes")],
                   "render_and_readback_jobs": reopens,
                   "committed": legacy.file_pin(owner / "COMMITTED.json") if owner else None,
                   "delivery": legacy.file_pin(owner / "DELIVERY.json") if owner else None,
                   "frontend_copy": result.get("owned_input"),
                   "published_input": result["input_blend"]},
        "visible_token_usage": usage, "internal_provider_charge": None, "added_paid_api_calls": 0,
        "semantic_outcome_scope": "Correctness, first grounded decision, acceptable delivery and adoption require independent review.",
        "reconciliation_ns": perf_counter_ns() - began,
    }
    with (folder / "OPERATIONS.json").open("x", encoding="utf8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    return report
