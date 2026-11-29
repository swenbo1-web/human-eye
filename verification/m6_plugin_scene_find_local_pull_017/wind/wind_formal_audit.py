"""Reconcile 017 Wind's private submitted turns with their original transport and geometry evidence."""
from __future__ import annotations

import argparse
import ast
from base64 import b64decode
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from scene_audit import file_identity, inspect_pin, lines, read
from wind_boundary_audit import verify_rays

NATIVE = "blender_native"
OBS = "human_eye_observe"
CAP = 30
DURATION = 540_000_000_000


def absolute(path):
    return {"path": str(path), **file_identity(path)}


def timed(path, index):
    raw = path.read_bytes()
    cursor = 0
    out = []
    for row in lines(index.read_bytes()):
        start = row["offset"]
        assert start == cursor, path
        cursor += row["bytes"]
        part = raw[start:cursor]
        assert len(part) == row["bytes"], path
        out.append((row["at_ns"], {"offset": start, "bytes": row["bytes"], "sha256": sha256(part).hexdigest()},
                    json.loads(part)))
    assert cursor == len(raw), path
    return out


def source_stamp(source):
    return source[0]


def union_duration(intervals):
    boundaries = sorted(intervals)
    if not boundaries:
        return 0
    lo, hi = boundaries[0]
    covered = 0
    for a, b in boundaries[1:]:
        if a > hi:
            covered += hi - lo
            lo, hi = a, b
        else:
            hi = max(hi, b)
    return covered + hi - lo


def visible_items(all_frames, thread_id, turn_id):
    calls, messages, usage, events = {}, {}, [], []
    for frame in all_frames:
        at, note, event = frame
        method = event.get("method", "")
        args = event.get("params") or {}
        if args.get("threadId") not in (None, thread_id) or args.get("turnId") not in (None, turn_id):
            continue
        if method == "item/agentMessage/delta":
            row = messages.setdefault(args["itemId"], {"id": args["itemId"], "deltas": []})
            row["deltas"].append({"at_ns": at, "text": args["delta"], "frame": note})
        elif method in ("item/started", "item/completed"):
            item = args["item"]
            target = {"mcpToolCall": calls, "agentMessage": messages}.get(item["type"])
            if target is not None:
                row = target.setdefault(item["id"], {"id": item["id"], "deltas": []})
                row["started" if method == "item/started" else "completed"] = frame
        elif method == "thread/tokenUsage/updated":
            usage.append({"at_ns": at, "usage": args["tokenUsage"], "frame": note})
        elif (method.startswith("model/") or "rateLimit" in method or "serviceTier" in method or
              method in ("error", "turn/completed")):
            events.append({"at_ns": at, "method": method, "params": args, "frame": note})
    return calls, messages, usage, events


def artifacts(cell, budget):
    records = []
    config_cache = {}
    for row in budget["requests"]:
        wrapper = cell / row["namespace"] / str(row["wrapper_pid"])
        tx = (wrapper / "IN.jsonl").read_bytes()
        rx = (wrapper / "OUT.jsonl").read_bytes()
        route, = [r for r in lines((wrapper / "ROUTE.jsonl").read_bytes())
                  if r["request"] == row["sequence"] and "offset" in r]
        request_raw = tx[route["offset"]:route["offset"] + route["bytes"]]
        assert sha256(request_raw).hexdigest() == row["sha256"]
        request = json.loads(request_raw)
        assert str(request["id"]) == row["request_id"] and request["params"]["name"] == row["tool"]
        replies = [item for item in rx.splitlines(keepends=True) if str(json.loads(item).get("id")) == row["request_id"]]
        assert len(replies) <= 1
        reply_raw = replies[0] if replies else None
        result = json.loads(reply_raw) if reply_raw else None
        assert result is not None or row["wire_returned_ns"] is None
        assert row["admitted"] or result is None
        assert row["wire_sent_ns"] is None or row["wire_sent_ns"] < budget["gate"]["deadline_ns"]
        job = None
        if row["namespace"] == OBS and row["wire_sent_ns"] is not None:
            cached = config_cache.get(wrapper)
            if cached is None:
                setup = read(wrapper / "SPAWN.json")
                config = read(Path(setup["argv"][-1]))
                options = [w.parent for w in Path(config["root"]).glob("*/WIRE.jsonl")
                           if (w.parent / "MCP_IN.bin").read_bytes() == tx]
                owner, = options
                assert (owner / "MCP_OUT.bin").read_bytes() == rx
                cached = {w["id"]: (w, owner) for w in lines((owner / "WIRE.jsonl").read_bytes())
                          if w["method"] == "tools/call"}
                config_cache[wrapper] = cached
            pair = cached.get(request["id"])
            if pair:
                stamp, owner = pair
                assert row["wire_sent_ns"] <= stamp["opened_ns"] <= stamp["closed_ns"]
                assert row["wire_returned_ns"] is None or stamp["closed_ns"] <= row["wire_returned_ns"]
                job = owner / f"{stamp['call_index']:03d}"
                assert read(job / "MCP_REQUEST.json") == request
        records.append({"budget": row, "args": request["params"]["arguments"], "request_bytes": len(request_raw),
                        "reply": result, "reply_bytes": len(reply_raw) if reply_raw else 0,
                        "reply_sha256": sha256(reply_raw).hexdigest() if reply_raw else None,
                        "job": job, "forward_route": route["routing"]})
    return records


def reconcile_app_calls(calls, physical):
    unused = set(range(len(physical)))
    matched = {}
    for key, event in sorted(calls.items(), key=lambda kv: source_stamp(kv[1].get("started", kv[1].get("completed")))):
        initial = event.get("started")
        end = event.get("completed")
        px = (end or initial)[2]["params"]["item"]
        at = initial[0] if initial else None
        closed = end[0] if end else None
        target = []
        for i in sorted(unused):
            row = physical[i]
            ledger = row["budget"]
            if (ledger["namespace"], ledger["tool"], row["args"]) != (px["server"], px["tool"], px["arguments"]):
                continue
            if at is not None and int(ledger["decided_ns"]) + 15_000_000 < at:
                continue
            if closed is not None and ledger["wire_returned_ns"] is not None and ledger["wire_returned_ns"] > closed + 15_000_000:
                continue
            target.append(i)
        # Calls with identical repeated arguments are consumed in original relay admission order.
        if target:
            index = target[0]
            unused.remove(index)
            matched[key] = physical[index]
    return matched, [physical[i] for i in sorted(unused)]


def blocks(content):
    text = []
    images = []
    for item in content:
        if item["type"] == "text":
            text.append({"text": item["text"], "bytes": len(item["text"].encode("utf8"))})
        elif item["type"] == "image":
            data = b64decode(item["data"], validate=True)
            with Image.open(BytesIO(data)) as image:
                images.append({"mime": item["mimeType"], "bytes": len(data), "sha256": sha256(data).hexdigest(),
                               "width": image.width, "height": image.height, "format": image.format})
    return text, images


def observed_job(job, expected_pid, reply):
    if not job or not (job / "NATIVE_OBSERVED.json").is_file():
        return {"native_failure_evidence_path": str(job)} if job else None
    receipt = job / "NATIVE_OBSERVED.json"
    native = read(receipt)
    assert native["pid"] == expected_pid
    tx = (job / "NATIVE_TX.bin").read_bytes()
    rx = (job / "NATIVE_RX.bin").read_bytes()
    request, response = json.loads(tx), json.loads(rx)
    assert request["type"] == "execute_code" and repr(str(job / "COMMAND.json")) in request["params"]["code"]
    assert response["status"] == "success" and response["result"]["executed"]
    clock = read(job / "NATIVE_CLOCK.json")
    assert len(tx) == clock["request_bytes"] and len(rx) == clock["reply_bytes"]
    evidence = {"receipt": absolute(receipt), "clock": clock, "native_status": native["status"],
                "reason": native.get("reason"), "wall_ns": native["wall_ns"], "cpu_ns": native["cpu_ns"],
                "action": native.get("action"), "mode": native.get("mode"),
                "evaluated_version": native.get("live_version_sha256"), "actual_write": native.get("actual_write"),
                "layers": native.get("layers"), "render_count": native.get("render_count", 0)}
    if reply.get("isError"):
        evidence["provider_failed_after_native_receipt"] = True
        return evidence
    public = json.loads(reply["content"][0]["text"])
    assert public["status"] == native["status"]
    if native["status"] not in ("observed", "preview_adjusted"):
        return evidence
    encoded_path = job / "ENCODE.json"
    encoded = read(encoded_path)
    image_file = next(p for p in job.glob("*.png") if p.is_file())
    expected_image, = [item for item in reply["content"] if item["type"] == "image"]
    assert image_file.read_bytes() == b64decode(expected_image["data"], validate=True)
    evidence.update(encode=absolute(encoded_path), encoding_telemetry={k: encoded[k] for k in
                    ("wall_ns","process_cpu_ns") if k in encoded}, png=absolute(image_file))
    point = job / "NATIVE_EVALUATED.npz"
    evidence["evaluated"] = absolute(point)
    if native["status"] == "observed":
        checks = verify_rays(job)
        evidence["ray_check"] = checks["source_pixels"]
        evidence["camera_views"] = [row["view"] for row in native["frames"]]
        evidence["usable_layer_witnesses"] = [{"view": hit["view"], "pixel": hit["pixel"], "witness": hit["witness"]}
                       for hit in native["witnesses"] if hit["status"] == "principal_transition_observed"]
        evidence["specific_point_query"] = read(job / "COMMAND.json")["at"] is not None
    return evidence


def stock_code(tool, args, reply):
    if tool != "execute_blender_code":
        return None
    text = "\n".join(c["text"] for c in reply.get("content", []) if c["type"] == "text")
    try:
        syntax = ast.parse(args["code"])
    except (SyntaxError, KeyError):
        return {"parsed": False, "successful_native_execution": False}
    calls = sorted({node.func.attr for node in ast.walk(syntax) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)})
    native_success = not bool(reply.get("isError")) and text.startswith("Code executed successfully:")
    saved_paths = [match.group(1).strip('"') for match in re.finditer(r"(?m)^saved (.+?\.blend)(?:\s|$)", text, re.IGNORECASE)]
    movement = re.search(r"(?m)^edited_vertices (\d+) .+?max_lift_mm ([\d.eE+-]+)", text)
    return {"parsed": True, "interesting_calls": [name for name in calls if name in
            ("shape_key_add", "shape_key_remove", "save_as_mainfile", "save_mainfile", "render", "foreach_set", "update")],
            "successful_native_execution": native_success,
            "save_call": native_success and any(name in calls for name in ("save_as_mainfile", "save_mainfile")),
            "reported_saved_paths": saved_paths,
            "reported_created_nonzero_vertex_count": int(movement[1]) if movement else None,
            "reported_created_max_lift_mm": float(movement[2]) if movement else None,
            "native_failure_text": text if text.startswith("Error executing code:") else None,
            "literal_blend_targets": sorted({node.value for node in ast.walk(syntax) if isinstance(node, ast.Constant)
                                            and isinstance(node.value, str) and node.value.endswith(".blend")}),
            "code_sha256": sha256(args["code"].encode("utf8")).hexdigest()}


def review_calls(calls, matched, pid, start):
    out = []
    order = sorted(calls.values(), key=lambda item: source_stamp(item.get("started", item.get("completed"))))
    for event in order:
        started, completed = event.get("started"), event.get("completed")
        item = (completed or started)[2]["params"]["item"]
        backend = matched.get(item["id"])
        provider = (backend["reply"].get("result") if backend and backend["reply"] else None)
        actor = item.get("result", {}).get("content", []) if item.get("result") else []
        from_wire = provider.get("content", []) if provider else []
        app_text, app_images = blocks(actor)
        wire_text, wire_images = blocks(from_wire)
        row = {"app_item_id": item["id"], "server": item["server"], "tool": item["tool"],
               "app_status": item["status"], "app_error": item.get("error"),
               "app_started_ns": started[0] if started else None, "app_completed_ns": completed[0] if completed else None,
               "start_frame": started[1] if started else None, "completion_frame": completed[1] if completed else None,
               "observed_args_sha256": sha256(json.dumps(item["arguments"], sort_keys=True).encode()).hexdigest(),
               "app_text_bytes": sum(p["bytes"] for p in app_text), "app_images": app_images,
               "provider_text_bytes": sum(p["bytes"] for p in wire_text), "provider_images": wire_images,
               "app_content_matches_provider_exactly": actor == from_wire and provider is not None,
               "returned_after_absolute_deadline": completed is not None and completed[0] > start + DURATION}
        if backend:
            row.update(budget=backend["budget"], relay_input_bytes=backend["request_bytes"], full_relay_output_bytes=backend["reply_bytes"],
                       full_relay_output_sha256=backend["reply_sha256"], relay_routing=backend["forward_route"])
        if backend and provider:
            if item["server"] == OBS:
                row["geometry"] = observed_job(backend["job"], pid, provider)
                if row["geometry"] and row["geometry"].get("native_status") == "unknown":
                    row["classification"] = "explicit_geometry_unknown"
            else:
                row["native_source"] = stock_code(item["tool"], item["arguments"], provider)
        if (item["status"] in ("failed", "declined") or (provider and provider.get("isError")) or
                (backend and not backend["budget"]["admitted"]) or (row.get("native_source") or {}).get("native_failure_text")):
            row["classification"] = "failed_or_declined"
        out.append(row)
    return out


def seconds_after(at, start):
    return None if at is None else (at - start) / 1e9


def first_seen(records, condition, key="app_completed_ns"):
    hits = [row for row in records if row.get(key) is not None and condition(row)]
    if not hits:
        return None
    row = min(hits, key=lambda item: item[key])
    return {"item_id": row["app_item_id"], "at_ns": row[key], "tool": row["tool"]}


def stages(calls):
    valid = [c for c in calls if c["app_completed_ns"] and c["app_content_matches_provider_exactly"]
             and not c["returned_after_absolute_deadline"] and c["app_status"] == "completed"
             and c.get("classification") != "failed_or_declined"]
    result = {
        "first_tool_started": first_seen(calls, lambda _: True, "app_started_ns"),
        "first_confirmed_scene_reply": first_seen(valid, lambda c: c["tool"] in ("get_scene_info", "look", "execute_blender_code", "observe_eye_region")),
        "first_common_front_oblique_tool_image": first_seen(valid, lambda c: bool(c.get("app_images")) and
                   {"front","target_angle"}.issubset(set((c.get("geometry") or {}).get("camera_views", [])))),
        "first_current_source_transition_witness": first_seen(valid, lambda c: bool((c.get("geometry") or {}).get("usable_layer_witnesses"))),
        "first_explicit_current_source_point_witness": first_seen(valid, lambda c: bool((c.get("geometry") or {}).get("usable_layer_witnesses"))
                    and bool((c.get("geometry") or {}).get("specific_point_query"))),
        "first_confirmed_plugin_nonzero_pull": first_seen(valid, lambda c:
                   ((c.get("geometry") or {}).get("actual_write") or {}).get("maximum_current_world_displacement_m", 0.) > 0.),
        "first_successful_stock_save_call": first_seen(valid, lambda c: (c.get("native_source") or {}).get("save_call", False)),
        "first_reported_stock_nonzero_edit": first_seen(valid, lambda c:
                    ((c.get("native_source") or {}).get("reported_created_nonzero_vertex_count") or 0) > 0),
    }
    supported = sorted((r for r in valid if (r.get("geometry") or {}).get("evaluated")),
                       key=lambda row: row["app_completed_ns"])
    delta_readback = None
    if supported:
        initial = supported[0]["geometry"]
        with np.load(inspect_pin(initial["evaluated"]), allow_pickle=False) as base:
            base_points = base["points"]
            base_matrix = base["matrix_world"]
            topology = base["native_triangles"]
        for latest in supported[1:]:
            evidence = latest["geometry"]
            with np.load(inspect_pin(evidence["evaluated"]), allow_pickle=False) as current:
                points = current["points"]
                if points.shape != base_points.shape:
                    continue
                changed = int(np.count_nonzero(np.any(points != base_points, axis=1)))
                same_topology = np.array_equal(topology, current["native_triangles"])
                same_transform = np.array_equal(base_matrix, current["matrix_world"])
            if changed:
                world_delta = (points-base_points) @ base_matrix[:3,:3].T if same_transform else None
                delta_readback = {"item_id": latest["app_item_id"], "tool": latest["tool"], "at_ns": latest["app_completed_ns"],
                                  "changed_evaluated_vertices": changed, "base": initial["evaluated"], "current": evidence["evaluated"],
                                  "same_source_topology": same_topology, "same_object_transform": same_transform,
                                  "max_evaluated_world_displacement_scene_units": float(np.linalg.norm(world_delta,axis=1).max())
                                  if world_delta is not None else None}
                break
    result["first_confirmed_changed_evaluated_surface"] = delta_readback
    return result


def slot(path, plan, frozen_slot):
    leaf, cell = read(path), path.parent
    assert leaf["slot"] == frozen_slot["id"] and leaf["arm"] == frozen_slot["arm"]
    if leaf.get("owned_input"):
        assert file_identity(inspect_pin(leaf["owned_input"])) == file_identity(inspect_pin(frozen_slot["asset"]))
    txfile = cell / "app_protocol" / "TX.jsonl"
    if not txfile.exists():
        assert leaf["observed_turn_submissions"] == 0
        return {"receipt": absolute(path), "status": leaf["status"], "actual_submissions": 0}
    tx = lines(txfile.read_bytes())
    submissions = [row for row in tx if row.get("method") == "turn/start"]
    assert len(submissions) == leaf["observed_turn_submissions"] <= 1
    if not submissions:
        return {"receipt": absolute(path), "status": leaf["status"], "actual_submissions": 0,
                "intent_exists": (cell / "SUBMISSION_INTENT.json").exists(), "startup_failure": leaf.get("failure")}
    prompt, = submissions
    assert prompt["params"] == read(cell / "turn_1" / "PROMPT.json")
    assert prompt["params"]["input"][0]["text"] == plan["prompt"]
    guide = Path(prompt["params"]["input"][1]["path"])
    assert guide.resolve().is_relative_to(cell.resolve())
    assert file_identity(guide) == file_identity(inspect_pin(plan["guide"]))
    turn = read(inspect_pin(leaf["turn"]))
    begin = turn["posted_ns"]
    assert turn["request_id"] == prompt["id"]
    budget = read(inspect_pin(leaf["budget"]))
    start = budget["gate"]["begin_ns"]
    assert budget["gate"]["cap"] == CAP and budget["gate"]["deadline_ns"] - start == DURATION
    assert budget["gate"]["deadline_ns"] == turn["absolute_tool_deadline_ns"]
    assert budget["admitted"] <= CAP and budget["forwarded"] <= budget["admitted"]
    files = cell / "app_protocol"
    all_frames = timed(files / "RX.jsonl", files / "RX_TIMES.jsonl")
    thread_requests = [row for row in tx if row.get("method") == "thread/start"]
    thread_request, = thread_requests
    thread_response, = [event[2]["result"] for event in all_frames if event[2].get("id") == thread_request["id"]]
    assert thread_response["thread"]["id"] == prompt["params"]["threadId"]
    ack = next((row for row in all_frames if row[2].get("id") == prompt["id"]), None)
    assert (ack is None and turn.get("ack_ns") is None) or ack[0] == turn["ack_ns"]
    calls, messages, usage, events = visible_items(all_frames, prompt["params"]["threadId"], turn["turn_id"])
    physical = artifacts(cell, budget)
    link, unbound = reconcile_app_calls(calls, physical)
    reviewed = review_calls(calls, link, leaf["owned_blender_pid"], start)
    markers = stages(reviewed)
    if turn.get("final"):
        final_event = messages[turn["final"]["item_id"]]["completed"]
        assert final_event[0] == turn["final_ns"]
        assert inspect_pin(turn["final"]["artifact"]).read_text(encoding="utf8") == final_event[2]["params"]["item"]["text"]
    transcripts = []
    for message in messages.values():
        end = message.get("completed")
        text = end[2]["params"]["item"]["text"] if end else None
        deltas = message["deltas"]
        transcripts.append({"id": message["id"], "phase": end[2]["params"]["item"].get("phase") if end else None,
                            "completed_ns": end[0] if end else None, "completed_text": text,
                            "deltas": deltas, "deltas_match_complete": "".join(d["text"] for d in deltas) == text})
    until = turn["turn_terminal_ns"] or turn["controller_end_ns"]
    active = [(max(begin,c["app_started_ns"]), min(until,c["app_completed_ns"] or until)) for c in reviewed
              if c["app_started_ns"] is not None and begin <= c["app_started_ns"] < until]
    tool_ns = union_duration((a,b) for a,b in active if a <= b)
    for marker in markers.values():
        if marker:
            marker["seconds_after_prompt"] = seconds_after(marker["at_ns"], begin)
    assert leaf["app_close"]["exit_code"] == 0 and leaf["app_close"]["readers_joined"] and not leaf["app_close"]["pids"]
    assert leaf["gui_close"]["process_reaped"] and not leaf["gui_close"]["released_port"]["any_listener"]
    copies = [absolute(inspect_pin(pin)) for pin in leaf.get("candidate_saves", [])]
    save_links = []
    for copy in copies:
        store = Path(copy["path"]).resolve()
        hit = next((row for row in reviewed if (row.get("native_source") or {}).get("save_call") and
                    any(Path(name).resolve() == store for name in row["native_source"]["reported_saved_paths"])), None)
        save_links.append({"candidate": copy, "source_call_id": hit["app_item_id"] if hit else None,
                           "app_stock_save_reply_ns": hit["app_completed_ns"] if hit else None,
                           "same_input_directory": store.parent == Path(leaf["owned_input"]["path"]).resolve().parent})
    cpu = [absolute(p) | {"telemetry": read(p)} for p in (cell / "APP_CPU.json", cell / "CONTROLLER_CPU.json",
           cell / "native" / "GUI_CPU.json") if p.exists()]
    return {"receipt": absolute(path), "status": leaf["status"], "actual_submissions": len(submissions),
            "model_requested": prompt["params"]["model"], "effort_requested": prompt["params"]["effort"],
            "model_reported_by_open_thread": thread_response["model"],
            "effort_reported_by_open_thread": thread_response["reasoningEffort"],
            "usage_final_visible": usage[-1]["usage"]["total"] if usage else None,
            "host_and_account": leaf["opened"]["hello"], "observed_turn_id": turn["turn_id"],
            "clock": {"posted_ns": begin, "ack_ns": turn["ack_ns"], "terminal_ns": turn["turn_terminal_ns"],
                      "final_ns": turn["final_ns"], "deadline_ns": turn["absolute_tool_deadline_ns"],
                      "from_prompt_to_terminal_s": seconds_after(until, begin), "turn_stop_ns": until,
                      "from_prompt_to_final_s": seconds_after(turn["final_ns"], begin),
                      "first_tool_wait_s": (markers["first_tool_started"] or {}).get("seconds_after_prompt"),
                      "observed_tool_window_union_s": tool_ns / 1e9,
                      "residual_non_tool_ns_includes_model_host_stream_and_overhead": until - begin - tool_ns,
                      "close_from_turn_stop_s": seconds_after(leaf["end_ns"], until),
                      "owned_total_s": seconds_after(leaf["end_ns"], leaf["began_ns"]),
                      "app_close_ns": leaf["app_close"]["closed_ns"], "owned_result_terminal_ns": leaf["end_ns"]},
            "objective_stages": markers, "messages": transcripts, "usage": usage, "routing_events_and_errors": events,
            "terminal_state": (turn.get("terminal") or {}).get("status"), "execution_failure": turn.get("failure"),
            "budget": {key: budget[key] for key in ("admitted", "forwarded", "returned", "budget_rejects")},
            "app_tool_item_count": len(reviewed), "unmatched_budget_sequences": [row["budget"]["sequence"] for row in unbound],
            "raw_calls_projected_exactly": sum(row["app_content_matches_provider_exactly"] for row in reviewed),
            "actual_native_or_tool_failure_rows": [row["app_item_id"] for row in reviewed if row.get("classification") == "failed_or_declined"],
            "visible_tool_output_image_bytes": sum(image["bytes"] for row in reviewed for image in row["app_images"]),
            "visible_tool_output_text_bytes": sum(row["app_text_bytes"] for row in reviewed),
            "tool_event_counts": dict(Counter(c["tool"] for c in reviewed)), "calls": reviewed,
            "raw_app_rx_bytes": (files/"RX.jsonl").stat().st_size, "raw_app_tx_bytes": txfile.stat().st_size,
            "process_cpu_receipts": cpu, "candidate_physical_pins": copies, "observed_stock_save_matches": save_links,
            "physical_file_quality_blind_verification_separate": True,
            "app_closed": leaf["app_close"]["readers_joined"], "gui_reaped": leaf["gui_close"]["process_reaped"],
            "blend_copy_unchanged": leaf["gui_close"]["owned_copy_unchanged"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("terminal", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    terminal = args.terminal.resolve(strict=True)
    receipt = read(terminal)
    plan = read(inspect_pin(receipt["plan"]))
    rows = []
    for frozen_slot, result in zip(plan["slots"], receipt["slots"], strict=True):
        assert all(frozen_slot[key] == result[key] for key in ("id", "arm", "asset"))
        row = slot(inspect_pin(result["receipt"]), plan, frozen_slot) if result.get("receipt") else {
            "status": result["status"], "actual_submissions": 0}
        rows.append({"slot": result["id"], "private_arm": result["arm"], **row})
    assert sum(r["actual_submissions"] for r in rows) == receipt["actual_submissions"] <= 2
    with args.out.open("x", encoding="utf8", newline="\n") as out:
        json.dump({"status": "audited", "terminal": absolute(terminal), "slots": rows, "planned_slots": 2,
                   "total_submissions": receipt["actual_submissions"], "paid_api": receipt["paid_api"]},
                  out, ensure_ascii=False, allow_nan=False)
        out.write("\n")
    print(f"Audited {len(rows)} slots, {receipt['actual_submissions']} submissions.")


if __name__ == "__main__":
    main()
