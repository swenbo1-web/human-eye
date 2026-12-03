"""Bind ordinary App replies to the exact model thread, turn, request and draft."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_select_by_measurement_043"))
import score043 as score
import final_audit043 as old_audit

STOCK = old_audit.prior
TOOL = "human_eye_local_refine"
TOOLS = {TOOL, "human_eye_scene_observe"}
CURRENT = ("target_angle_preview", "portrait_preview")
PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
ARCHIVE = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECT-BY-MEASUREMENT-043")


def require(value, message):
    if not value:
        raise ValueError(message)


def identify(leaf, opened):
    """Get the actual connection name from the App's admitted tool catalog."""
    catalog = old_audit.payload(opened["catalog"])
    require(len(catalog) == 1, "Expected one ordinary scene connection")
    (server, tool_catalog), = catalog.items()
    require(set(tool_catalog) == TOOLS, "The actual App catalog changed")
    admission = score.read(leaf / "PUBLIC_CONTEXT.json")["registration"]
    require(admission["source_triangle"] == 50570, "The registered source face changed")
    thread = opened["thread_id"]
    require(score.read(leaf / "THREAD_START.json")["thread"]["id"] == thread,
            "The live model thread does not match the opened host")
    return {"server": server, "thread": thread, "session": admission["session_id"], "catalog": opened["catalog"]}


def complete_prefix(directory, terminal):
    """Pair exact before-delivery App bytes with QPC through the requested event."""
    offset, previous = 0, None
    records = []
    with (directory / "RX.jsonl").open("rb") as raw, (directory / "RX_TIMES.jsonl").open("rb") as clocks:
        for line in clocks:
            if not line.endswith(b"\n"):
                break
            clock = json.loads(line)
            require(clock["offset"] == offset and clock["bytes"] > 0
                    and (previous is None or previous <= clock["at_ns"]), "Incomplete App clock chain")
            frame = raw.read(clock["bytes"])
            require(len(frame) == clock["bytes"] and frame.endswith(b"\n"), "Incomplete App byte frame")
            offset += len(frame)
            previous = clock["at_ns"]
            entry = {**clock, "sha256": sha256(frame).hexdigest()}, json.loads(frame)
            records.append(entry)
            if terminal(*entry):
                return records
    raise ValueError("Qualified terminal receipt is missing from the live App prefix")


def prefix(leaf, turn, identity):
    def terminal(clock, frame):
        data = frame.get("params") or {}
        if (frame.get("method") != "turn/completed" or data.get("threadId") != identity["thread"]
                or (data.get("turn") or {}).get("id") != turn["turn_id"]):
            return False
        require(clock["at_ns"] == turn["turn_terminal_ns"], "Actual turn terminal clock disagrees")
        return True
    return complete_prefix(leaf / "app_protocol", terminal)


def read_packets(leaf, budget, identity):
    rows = STOCK.wire_rows(leaf, budget, {(identity["server"], name) for name in TOOLS})
    by_relay = {}
    for row in rows:
        clock = row["clock"]
        by_relay.setdefault(clock["wrapper_pid"], {})[str(clock["request_id"])] = row
    for pid, requests in by_relay.items():
        source = STOCK.request_records(leaf / "service_wire" / str(pid) / "IN.jsonl", requests)
        for identifier, row in requests.items():
            raw, request = source[identifier]
            require(sha256(raw).hexdigest() == row["clock"]["sha256"], "Actual MCP request link changed")
            row["model_binding"] = request["params"].get("_meta") or {}
    return rows


def ordinary_batch(reply, draft, oracle, stage):
    chunks = reply["content"]
    body = json.loads(chunks[0]["text"])
    require(not reply.get("isError") and body["status"] == "preview_view"
            and body["preview_ref"] == draft["preview_ref"]
            and body["evaluated_geometry_sha256"] == oracle["geometry"][stage]
            and body["base_geometry_sha256"] == oracle["geometry"]["before"], "Wrong draft or photo comparison basis")
    pictures = {}
    for image in body["images"]:
        role, view, state = (image[key] for key in ("role", "view", "state"))
        if role not in score.ROLES:
            continue
        expected_state = "before" if state == "before" else stage
        expected = oracle["stages"][expected_state]["photos"]["images"][view]
        block = chunks[image["content_index"]]
        require(role == view + "_" + state and role not in pictures and state in ("before", "preview")
                and block["type"] == "image" and block["mimeType"] == "image/png", "Ambiguous ordinary picture role")
        raw = b64decode(block["data"], validate=True)
        digest = sha256(raw).hexdigest()
        require(raw.startswith(PNG_HEADER) and len(raw) == image["bytes"] == expected["bytes"]
                and digest == image["sha256"] == expected["sha256"]
                and image["preview_ref"] == draft["preview_ref"] and image["camera"] == expected["camera"]
                and image["evaluated_geometry_sha256"] == oracle["geometry"][expected_state],
                "The published pixels or role do not identify the expected original/current draft")
        pictures[role] = {**image, "actual_bytes": len(raw), "actual_sha256": digest, "endpoint": expected_state}
    return pictures


def model_items(frames, identity, turn):
    requests, outputs = {}, {}
    for clock, frame in frames:
        data = frame.get("params") or {}
        if (frame.get("method") != "rawResponseItem/completed"
                or (data.get("threadId"), data.get("turnId")) != (identity["thread"], turn["turn_id"])):
            continue
        item = data["item"]
        kind = item["type"]
        if kind in ("custom_tool_call", "function_call"):
            require(item["id"] not in requests, "Duplicate source model item ID")
            requests[item["id"]] = item["call_id"], clock
        if kind in ("custom_tool_call_output", "function_call_output"):
            require(item["call_id"] not in outputs, "Duplicate source model output call ID")
            outputs[item["call_id"]] = item, clock
    return requests, outputs


def matches_route(row, identity, turn):
    meta = row["model_binding"]
    route = meta.get("x-codex-turn-metadata") or {}
    return (meta.get("threadId") == identity["thread"] == route.get("thread_id")
            and route.get("turn_id") == turn["turn_id"]
            and row["server"] == identity["server"] and row["args"].get("session_id") == identity["session"]
            and route.get("model") == "gpt-5.6-sol" and route.get("reasoning_effort") == "medium"
            and route.get("sandbox_mode") == "read-only")


def model_pngs(item):
    output = item.get("output")
    if not isinstance(output, list):
        return {}
    images = {}
    for index, part in enumerate(output):
        url = part.get("image_url")
        if part.get("type") == "input_image" and isinstance(url, str) and url.startswith("data:image/png;base64,"):
            data = b64decode(url.split(",", 1)[1], validate=True)
            if data.startswith(PNG_HEADER):
                images[index] = sha256(data).hexdigest(), len(data)
    return images


def prove_turn(frames, packets, identity, turn, active, oracle):
    services = {row["ordinary_pid"] for row in packets if row["clock"]["wire_sent_ns"] is not None}
    require(len(services) == 1, "Multiple or missing ordinary services in the first turn")
    requests, outputs = model_items(frames, identity, turn)
    image_receipts, served = {}, []
    ref = (active or {}).get("preview_ref")
    geometry = (active or {}).get("evaluated_geometry_sha256")
    stages = {digest: key for key, digest in oracle["geometry"].items()}
    stage = stages.get(geometry)
    proof = {"thread_id": identity["thread"], "turn_id": turn["turn_id"], "ordinary_server": identity["server"],
             "ordinary_pid": next(iter(services)), "session_id": identity["session"], "draft_ref": ref,
             "actual_dose": stage, "images": image_receipts, "served_view_requests": served}
    if stage not in ("light", "subtle") or not ref:
        return proof
    generated = []
    for row in packets:
        clock = row["clock"]
        reply = row.get("provider_reply") or {}
        if not matches_route(row, identity, turn) or row["tool"] != TOOL or reply.get("isError") or not reply.get("content"):
            continue
        body = json.loads(reply["content"][0]["text"])
        if (row["args"].get("op") == "preview" and body.get("status") == "previewed"
            and body.get("preview_ref") == ref and body.get("evaluated_geometry_sha256") == geometry
            and clock["wire_returned_ns"] is not None and row["model_binding"].get("itemId") in requests):
            generated.append(clock["wire_returned_ns"])
    require(len(generated) == 1, "Active draft does not identify one successful original preview in this turn")
    for row in packets:
        clock = row["clock"]
        args = row["args"]
        reply = row.get("provider_reply") or {}
        if (row["tool"] != TOOL or args.get("op") != "view_preview" or args.get("preview_ref") != ref
            or not matches_route(row, identity, turn) or not reply.get("content") or reply.get("isError")
            or clock["wire_sent_ns"] is None or clock["wire_returned_ns"] is None
            or not (generated[0] <= clock["wire_sent_ns"] <= clock["wire_returned_ns"] <= turn["final_ns"])):
            continue
        pictures = ordinary_batch(reply, active, oracle, stage)
        served.append({"request_id": clock["request_id"], "relay_response_sha256": row["reply_sha256"],
                       "provider_png_roles": list(pictures), "returned_ns": clock["wire_returned_ns"]})
        model_id = row["model_binding"].get("itemId")
        source = requests.get(model_id)
        response = outputs.get(source[0]) if source else None
        if not source or not response:
            continue
        call_id, issued = source
        item, received = response
        if not (turn["posted_ns"] <= issued["at_ns"] <= clock["wire_sent_ns"]
                <= clock["wire_returned_ns"] <= received["at_ns"] <= turn["final_ns"]):
            continue
        decoded = model_pngs(item)
        for role, picture in pictures.items():
            found = [index for index, image in decoded.items()
                     if image == (picture["actual_sha256"], picture["actual_bytes"])]
            if len(found) != 1:
                continue
            image_receipts.setdefault(role, {"role": role, "bytes": picture["actual_bytes"], "sha256": picture["actual_sha256"],
                "endpoint": picture["endpoint"], "preview_ref": ref, "image_content_index": found[0],
                "thread_id": identity["thread"], "turn_id": turn["turn_id"], "model_item_id": model_id,
                "model_call_id": call_id, "ordinary_request_id": clock["request_id"], "clock": received,
                "relay_reply_sha256": row["reply_sha256"], "evaluated_geometry_sha256": picture["evaluated_geometry_sha256"]})
    return proof


def first_turn_gate(leaf, *, turn_path, budget_record, active_draft, opened):
    leaf = Path(leaf)
    try:
        turn = score.read(turn_path)
        identity = identify(leaf, opened)
        prompt = score.read(Path(turn_path).with_name("PROMPT.json"))
        require(prompt["threadId"] == identity["thread"], "Different first-question thread")
        if turn["status"] != "pass" or turn["terminal"]["status"] != "completed":
            return {"eligible": False, "reasons": ["first_turn_incomplete"], "images": {}}
        frames = prefix(leaf, turn, identity)
        packets = read_packets(leaf, budget_record, identity)
        proof = prove_turn(frames, packets, identity, turn, active_draft, score.load_oracle())
        reasons = [] if proof["actual_dose"] == "subtle" else ["native_subtle_draft_not_proven"]
        reasons.extend("actual_model_context_missing_" + role for role in CURRENT if role not in proof["images"])
        return {**proof, "eligible": not reasons, "reasons": reasons, "terminal_ns": turn["turn_terminal_ns"],
                "final_ns": turn["final_ns"], "ordinary_business_attempts": len(packets)}
    except (OSError, KeyError, ValueError, RuntimeError, AssertionError, TypeError):
        return {"eligible": False, "reasons": ["actual_app_media_proof_unavailable"], "images": {},
                "detail": traceback.format_exc()}


def history(output):
    rows, controls = {}, {}
    oracle = score.load_oracle()
    for name in ("s01", "s02", "s03", "s04"):
        wave = "formal_001" if name in ("s01", "s02") else "formal_remaining_001"
        leaf = ARCHIVE / "runtime" / wave / name
        result = score.read(leaf / "RESULT.json")
        turn_path = leaf / "turn_1/TURN.json"
        first = score.read(leaf / "FIRST_NATIVE.json")
        stage = first.get("draft")
        disposition = first.get("active") or {}
        if not stage and disposition.get("geometry") == oracle["geometry"]["light"]:
            stage = (score.read(leaf / "POST_SLOT.json")["drafts"])[disposition["preview_ref"]]
        budget = old_audit.payload(result["budget"])
        gate = first_turn_gate(leaf, turn_path=turn_path, budget_record=budget, active_draft=stage, opened=result["opened"])
        expected_light = name in ("s02", "s04")
        require(not gate["eligible"] and "native_subtle_draft_not_proven" in gate["reasons"],
                "One of the four frozen historical negatives did not reproduce")
        require((gate["actual_dose"] == "light") == expected_light and
                all((role in gate["images"]) == expected_light for role in CURRENT),
                "The archived App read-through did not recover the true light labels")
        rows[name] = {"runner": score.pin(leaf / "RESULT.json"), "native": score.pin(leaf / "FIRST_NATIVE.json"),
                      "app_raw": score.pin(leaf / "app_protocol/RX.jsonl"), "proof": gate}
        if not expected_light:
            continue
        identity = identify(leaf, result["opened"])
        turn = score.read(turn_path)
        frames = prefix(leaf, turn, identity)
        packets = read_packets(leaf, budget, identity)
        foreign = [row for row in frames if row[0]["offset"] != gate["images"][CURRENT[0]]["clock"]["offset"]]
        erased = prove_turn(foreign, packets, identity, turn, stage, oracle)
        require(erased["served_view_requests"] and not erased["images"], "Generated only media passed")
        wrong = []
        for clock, raw in frames:
            data = raw.get("params") or {}
            if clock["offset"] == gate["images"][CURRENT[0]]["clock"]["offset"]:
                raw = {**raw, "params": {**data, "threadId": "foreign-thread"}}
            wrong.append((clock, raw))
        require(not prove_turn(wrong, packets, identity, turn, stage, oracle)["images"], "Wrong-thread input image passed")
        foreign_item = []
        for clock, raw in frames:
            data = raw.get("params") or {}
            item = data.get("item") or {}
            if clock["offset"] == gate["images"][CURRENT[0]]["clock"]["offset"]:
                raw = {**raw, "params": {**data, "item": {**item, "call_id": "foreign-call"}}}
            foreign_item.append((clock, raw))
        require(not prove_turn(foreign_item, packets, identity, turn, stage, oracle)["images"], "Wrong-call image passed")
        wrong_session = {**identity, "session": "foreign-scene-session"}
        try:
            prove_turn(frames, packets, wrong_session, turn, stage, oracle)
        except ValueError as exc:
            require("original preview" in str(exc), "Wrong-scene control failed for an unrelated reason")
        else:
            raise ValueError("Wrong-scene input image passed")
        controls[name] = {"correct_same_clock_historical_light_received": True, "generated_only_rejected": True,
                          "foreign_thread_rejected": True, "foreign_call_rejected": True,
                          "foreign_scene_rejected": True, "light_for_subtle_rejected": True}
    score.put(output, {"status": "pass", "controller": score.pin(Path(__file__)), "four_043_raw_controls": rows,
                       "negative_controls_derived_in_memory": controls, "model_turns": 0, "new_blender_processes": 0})


def verify_history(receipt):
    """Validate the fresh four-case media control and each original raw pin."""
    artifact = score.read(receipt) if isinstance(receipt, (str, Path)) else receipt
    require(artifact["status"] == "pass" and artifact["controller"] == score.pin(Path(__file__))
            and artifact["model_turns"] == artifact["new_blender_processes"] == 0, "Historical controller changed")
    rows = artifact["four_043_raw_controls"]
    require(tuple(rows) == ("s01", "s02", "s03", "s04"), "Frozen 043 denominator changed")
    controls = artifact["negative_controls_derived_in_memory"]
    require(set(controls) == {"s02", "s04"}, "Missing true historical input-image cases")
    for name, row in rows.items():
        wave = "formal_001" if name in ("s01", "s02") else "formal_remaining_001"
        original = ARCHIVE / "runtime" / wave / name
        for label, path in (("runner", "RESULT.json"), ("native", "FIRST_NATIVE.json"), ("app_raw", "app_protocol/RX.jsonl")):
            require(row[label] == score.pin(original / path), "Historical wire original changed")
        proof = row["proof"]
        require(not proof["eligible"] and "native_subtle_draft_not_proven" in proof["reasons"],
                "Historical wrong or missing draft passed")
        if name in controls:
            require(proof["actual_dose"] == "light" and set(CURRENT) <= proof["images"].keys()
                    and all(controls[name].values()) and len(controls[name]) == 6, "Actual light image proof is missing")
        else:
            require(proof["actual_dose"] is None and not proof["images"], "No-edit control acquired a draft")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("history",))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    history(args.output)


if __name__ == "__main__":
    main()
