"""Replay actual observed app tool payloads against archived broker completions."""
from __future__ import annotations

from base64 import b64decode
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
RUNTIME = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime")
FORMAL = RUNTIME / "formal_recovery_001"
spec = importlib.util.spec_from_file_location("contour013_accounting", HERE / "model_evidence.py")
account = importlib.util.module_from_spec(spec)
spec.loader.exec_module(account)
pin, read = account.legacy.pin, account.legacy.read


def compact(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def read_wire(owner):
    """Read frame boundaries from the actual broker offset table."""
    index = [json.loads(line) for line in (owner / "WIRE.jsonl").read_bytes().splitlines()]
    calls = []
    with (owner / "MCP_IN.bin").open("rb") as tx, (owner / "MCP_OUT.bin").open("rb") as rx:
        for note in index:
            if note["method"] != "tools/call":
                continue
            tx.seek(note["input_offset"])
            rx.seek(note["output_offset"])
            request = json.loads(tx.read(note["input_bytes"]))
            raw = rx.read(note["output_bytes"])
            reply = json.loads(raw)
            if request["id"] != note["id"] or reply["id"] != request["id"]:
                raise ValueError("stale correlated result ID")
            calls.append({"index": len(calls) + 1, "name": request["params"]["name"],
                          "arguments": request["params"].get("arguments", {}), "reply": reply,
                          "native_bytes": len(raw), "received_ns": note["received_ns"], "sent_ns": note["before_reply_ns"]})
    return calls


def equivalent_content(app_blocks, broker_result):
    content = broker_result.get("content")
    if not isinstance(content, list):
        return None
    if app_blocks == content:
        return "exact_content_blocks"
    if len(app_blocks) != 1 or app_blocks[0].get("type") != "text":
        return None
    visible = app_blocks[0]["text"]
    # Image-bearing response display is a JSON string with the protocol fields in this order.
    expanded = compact({"content": content, "isError": broker_result.get("isError", False)})
    if visible == expanded:
        return "exact_serialized_content"
    marker = list(re.finditer(r"…([0-9]+) chars truncated…", visible))
    if len(marker) != 1:
        return None
    span = marker[0]
    first, last = visible[:span.start()], visible[span.end():]
    removed = int(span[1])
    if len(first) + removed + len(last) == len(expanded) and expanded.startswith(first) and expanded.endswith(last):
        return "exact_serialized_prefix_suffix_with_host_truncation"
    return None


def stage(folder):
    raw_source = folder / "turn_1/TURN.json"
    if not raw_source.is_file():
        return {"status": "unavailable", "note": "no observed provider turn terminal"}
    turn = read(raw_source)
    owner = account.owned_instance(folder / "server")
    service = read_wire(owner) if owner is not None else []
    consumed = set()
    outcomes = []
    for call in turn["tools"]:
        item = call["item"]
        app_result = item.get("result") or {}
        app_blocks = app_result.get("content") or []
        candidates = []
        for native in service:
            if (native["index"] in consumed or native["name"] != item["tool"]
                    or native["arguments"] != item["arguments"] or native["sent_ns"] > call["closed_ns"]
                    or "result" not in native["reply"]):
                continue
            if matching := equivalent_content(app_blocks, native["reply"]["result"]):
                candidates.append((native, matching))
        record = {"tool": item["tool"], "item_id": item["id"], "status": item["status"],
                  "begin_ns": call["begin_ns"], "client_complete_ns": call["closed_ns"],
                  "actual_app_projection_bytes": len(compact(app_blocks).encode("utf8")),
                  "app_direct_image_blocks": sum(block.get("type") == "image" for block in app_blocks),
                  "matching_candidate_count": len(candidates), "provider_native_image_bytes": None}
        if len(candidates) == 1:
            native, method = candidates[0]
            consumed.add(native["index"])
            result = native["reply"]["result"]
            images = []
            text = []
            for block in result["content"]:
                if block.get("type") == "image":
                    raw = b64decode(block["data"], validate=True)
                    images.append({"sha256": sha256(raw).hexdigest(), "png_bytes": len(raw)})
                if block.get("type") == "text":
                    text.append(block["text"])
            body = json.loads(text[0]) if len(text) == 1 else {}
            record.update(match=method, service_index=native["index"], service_rpc_id=native["reply"]["id"],
                          raw_mcp_reply_bytes=native["native_bytes"], visible_source_text_bytes=sum(len(s.encode("utf8")) for s in text),
                          emitted_images=images, body_status=body.get("status"), tool_error=result.get("isError", False))
        outcomes.append(record)
    all_images = [img for row in outcomes for img in row.get("emitted_images", [])]
    unique = {img["sha256"]: img["png_bytes"] for img in all_images}
    return {"status": "replayed", "turn": pin(raw_source), "business_lease": pin(folder / "server/BUSINESS_OWNER.json") if owner else None,
            "tool_calls": outcomes, "unmatched_broker_calls": [row["index"] for row in service if row["index"] not in consumed],
            "actual_app_projection_bytes": sum(row["actual_app_projection_bytes"] for row in outcomes),
            "source_text_bytes": sum(row.get("visible_source_text_bytes", 0) for row in outcomes),
            "images_emitted_by_matched_broker_results": len(all_images),
            "unique_images_emitted_by_matched_broker_results": len(unique),
            "png_bytes_emitted_by_matched_broker_results": sum(img["png_bytes"] for img in all_images),
            "unique_png_bytes_emitted_by_matched_broker_results": sum(unique.values()),
            "native_png_bytes_known_at_provider": None,
            "earliest_client_received_commit_ns": next((row["client_complete_ns"] for row in outcomes
                if row["tool"] == "blender_apply" and row.get("body_status") == "saved_and_independently_reopened"
                and not row.get("tool_error")), None),
            "earliest_client_received_delivery_ns": next((row["client_complete_ns"] for row in outcomes
                if row["tool"] == "blender_deliver" and row.get("body_status") == "delivery_complete" and not row.get("tool_error")), None)}


def main():
    top = read(FORMAL / "RESULT.json")
    started = perf_counter_ns()
    rows = []
    for row in top["slots"]:
        ref = row.get("receipt")
        attempt = Path(ref["path"]).parent if ref else None
        replay = stage(attempt) if attempt else {"status": "unrun"}
        op = attempt / "OPERATIONS.json" if attempt else None
        operation = read(op) if op is not None and op.is_file() else {}
        costs = [read(ref["path"]) for ref in row.get("attempts", [])]
        rows.append({"slot": row["id"], "arm": row["arm"], "pair": row["pair"],
                     "model_submissions": row["observed_turn_submissions"], "formal_status": row["status"],
                     "per_attempt_wall_ns": [cost["end_ns"] - cost["began_ns"] for cost in costs],
                     "operations": pin(op) if operation else None,
                     "visible_token_usage": operation.get("visible_token_usage"),
                     "phases_ns": operation.get("phase_ns"), **replay})
    arms = {}
    for arm in "AB":
        selected = [row for row in rows if row["arm"] == arm]
        counts = ["actual_app_projection_bytes", "source_text_bytes",
                  "images_emitted_by_matched_broker_results", "unique_images_emitted_by_matched_broker_results",
                  "png_bytes_emitted_by_matched_broker_results", "unique_png_bytes_emitted_by_matched_broker_results"]
        usage = [row["visible_token_usage"] for row in selected if row["visible_token_usage"]]
        tokens = sorted(set().union(*(set(item) for item in usage)))
        arms[arm] = {"formal_slots": len(selected), "model_submissions": sum(row["model_submissions"] or 0 for row in selected),
                     "replayed_turns": sum(row["status"] == "replayed" for row in selected),
                     "app_completed_tool_items": sum(len(row.get("tool_calls", [])) for row in selected),
                     "payload_matched_tool_items": sum(sum("match" in item for item in row.get("tool_calls", [])) for row in selected),
                     "payload_sums": {name: sum(row.get(name, 0) for row in selected) for name in counts},
                     "observed_usage_slots": len(usage), "visible_token_sums": {
                         key: sum(item.get(key, 0) for item in usage) for key in tokens},
                     "attempt_wall_ns": sum(sum(row["per_attempt_wall_ns"]) for row in selected)}
    result = {"status": "complete", "mode": top["mode"], "formal": pin(FORMAL / "RESULT.json"),
              "slots": rows, "arms": arms, "reconciliation_ns": perf_counter_ns() - started,
              "scope": "Per-item client observation and exact broker payload evidence. Provider-side image expansion unavailable."}
    output = RUNTIME / "RECONCILED_TRANSPORT.json"
    with output.open("x", encoding="utf8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, allow_nan=False, indent=2)
        handle.write("\n")
    print(pin(output), flush=True)


if __name__ == "__main__":
    main()
