"""Pin actual model-side discovery and the scene operations it preceded."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from run055 import ORDER, ROOT, SERVER, TOOL, need, pin, put, read, witness


def exact_frames(leaf, thread, turn):
    stamps = iter(row for _, row in witness.wire(leaf / "app_protocol/RX_TIMES.jsonl"))
    for mark, row in witness.wire(leaf / "app_protocol/RX.jsonl"):
        clock = next(stamps)
        need((mark["offset"], mark["bytes"]) == (clock["offset"], clock["bytes"]), "App receive offsets differ")
        frame = row.get("params") or {}
        if frame.get("threadId") == thread and frame.get("turnId") == turn:
            yield {**mark, "at_ns": clock["at_ns"]}, row.get("method"), frame.get("item") or {}
    need(next(stamps, None) is None, "Unmatched clock")


def image_parts(blocks):
    images = []
    for index, part in enumerate(blocks):
        if part.get("type") not in {"image", "input_image"}:
            continue
        value = part.get("data") or part.get("image_url")
        if not isinstance(value, str):
            images.append({"index": index, "original_bytes_available": False, "keys": sorted(part)})
            continue
        raw = base64.b64decode(value.rsplit(",", 1)[-1], validate=True)
        if not raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"):
            images.append({"index": index, "original_bytes_available": True, "kind": "other",
                           "sha256": sha256(raw).hexdigest(), "bytes": len(raw)})
            continue
        images.append({"index": index, "original_bytes_available": True, "kind": "PNG",
                       "sha256": sha256(raw).hexdigest(), "bytes": len(raw),
                       "size": [int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")]})
    return images


def check_slot(leaf):
    final, turn = read(leaf / "RESULT.json"), read(leaf / "turn_1/TURN.json")
    meter = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    thread_id, turn_id = final["opened"]["thread_id"], turn["turn_id"]
    tool = read(leaf / "VISIBLE_CATALOG.json")[SERVER][TOOL]
    descriptions = {
        "tool": tool["description"],
        **{field: tool["inputSchema"]["properties"][field]["description"]
           for field in ("profile_detail", "reference_ref")},
    }
    sent = {}
    discovered = []
    visible_items = []
    model_images = {}
    for mark, method, item in exact_frames(leaf, thread_id, turn_id):
        kind = item.get("type")
        if method == "rawResponseItem/completed" and kind == "custom_tool_call":
            source = item.get("input")
            sent[item["call_id"]] = {"mark": mark, "id": item["id"], "name": item["name"],
                                     "code_sha256": sha256(source.encode("utf8")).hexdigest() if isinstance(source, str) else None}
        if method == "rawResponseItem/completed" and kind == "custom_tool_call_output":
            blocks = item.get("output") or ()
            if isinstance(blocks, list):
                first = sent.get(item["call_id"])
                images = image_parts(blocks)
                if first and images:
                    model_images[first["id"]] = {"mark": mark, "images": images,
                                                 "call_id": item["call_id"], "natural_execution": first}
                text = "\n".join(row.get("text", "") for row in blocks if row.get("type") == "input_text")
                if any(value in text for value in descriptions.values()) and first and first["name"] == "exec":
                    match = {field: {"exact": value in text, "sha256": sha256(value.encode("utf-8")).hexdigest()}
                             for field, value in descriptions.items()}
                    discovered.append({"execution_group_input": first, "model_input": mark, "match": match,
                                       "call_id": item["call_id"]})
        if method == "item/completed" and kind == "mcpToolCall" and item.get("server") == SERVER:
            response = item.get("result") or {}
            visible_items.append({"id": item["id"], "tool": item["tool"], "at_ns": mark["at_ns"],
                                  "types": [row.get("type") for row in response.get("content", ())],
                                  "typed_images": image_parts(response.get("content", ())),
                                  "app_context_present": bool(item.get("appContext"))})
    ledger = {row["execution_id"]: row for row in meter["attempts"]}
    ordinary = {}
    for path in sorted((leaf / "service_wire").glob("*/IN.jsonl")):
        requests, _, responses = witness.pairs(path.parent, received="OUT.jsonl", sent="IN.jsonl")
        for line, request in requests:
            if request.get("method") != "tools/call":
                continue
            supplied = request["params"]
            identity = supplied.get("_meta") or {}
            execution = identity.get("callId")
            if execution not in ledger:
                continue
            out = responses[request["id"]][1].get("result") or {}
            blocks = out.get("content") or ()
            text = next((row["text"] for row in blocks if row.get("type") == "text"), "")
            try:
                body = json.loads(text)
            except json.JSONDecodeError:
                body = {}
            response = ledger[execution]["provider"]
            need(response and response["sha256"] == line["sha256"], "Execution/ordinary wire ledger join differs")
            ordinary[execution] = {"tool": supplied["name"], "arguments": supplied["arguments"], "status": body.get("status"),
                                   "error": body.get("error"), "reason": body.get("reason"), "input_frame": line,
                                   "wire": pin(path), "paired_status": body.get("bilateral_change", {}).get("status"),
                                   "images": image_parts(blocks), "image_roles": [{"role": row.get("role"), "sha256": row.get("sha256")}
                                                                               for row in body.get("images", ())],
                                   "is_error": out.get("isError")}
    attempts = sorted(ledger.values(), key=lambda row: row["ordinal"])
    app_items = {row["id"]: row for row in visible_items}
    actual_calls = []
    for row in attempts:
        execution = row["execution_id"]
        provider = ordinary.get(execution)
        model = model_images.get(row["model_group_id"])
        user_item = app_items.get(execution)
        provider_roles = (provider or {}).get("image_roles") or ()
        provenance = []
        for role in provider_roles:
            digest = role["sha256"]
            ready = (row["provider"] or {}).get("wire_returned_ns")
            later = [
                {"call_id": candidate["call_id"], "model_input": candidate["mark"], "natural_execution": candidate["natural_execution"]}
                for id_, candidate in model_images.items() if id_ != row["model_group_id"] and ready is not None
                and candidate["mark"]["at_ns"] >= ready and any(x.get("sha256") == digest for x in candidate["images"])
            ]
            provenance.append({**role,
                               "provider_has_bytes": any(x.get("sha256") == digest for x in provider["images"]),
                               "ordinary_model_input_exact": any(x.get("sha256") == digest for x in (model or {}).get("images", ())),
                               "later_models_received_exact_image": later,
                               "ordinary_app_item_has_typed_image": any(x.get("sha256") == digest
                                                                        for x in (user_item or {}).get("typed_images", ()))})
        actual_calls.append({**row, "ordinary": provider, "ordinary_model_group_input": model,
                             "app_item": user_item, "image_provenance": provenance})
    discovered_first = [row for row in discovered if not attempts or
                        row["model_input"]["at_ns"] <= attempts[0]["first_app_ns"]]
    expected = (leaf / "app_protocol/RX.jsonl", leaf / "app_protocol/RX_TIMES.jsonl")
    return {"thread": thread_id, "turn": turn_id, "catalogue": pin(leaf / "VISIBLE_CATALOG.json"),
            "discovered_text_in_actual_model_input_before_first_scene_attempt": discovered_first,
            "full_discovery": discovered, "actual_calls": actual_calls, "app_user_item_shapes": visible_items,
            "app_completed_result_types": dict(Counter(x for item in visible_items for x in item["types"])),
            "sources": [pin(path) for path in expected], "actual_submissions": final["observed_turn_submissions"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", default="formal_001")
    cli.add_argument("--out", required=True, type=Path)
    opts = cli.parse_args()
    folder = ROOT / "formal" / opts.generation
    rows = {}
    for name, arm, task in ORDER:
        if (folder / name / "RESULT.json").is_file():
            rows[name] = {"arm": arm, "case": task, **check_slot(folder / name)}
    put(opts.out, {"status": "pass" if len(rows) == len(ORDER) else "partial", "cases": rows,
                   "role": "transport only; actual visual text/files and task accuracy require independent scoring",
                   "counts": {"slots": len(rows), "request_limit_per_slot": 12}})


if __name__ == "__main__":
    main()

