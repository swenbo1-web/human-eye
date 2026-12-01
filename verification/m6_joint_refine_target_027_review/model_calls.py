"""Reconcile real MCP requests, App events, model-visible images and single-strength feasibility."""
import base64
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import sqlite3
import struct
from types import SimpleNamespace

import numpy as np


def read(path):
    return json.loads(path.read_bytes())


def jsonl(path):
    with path.open(encoding="utf8") as source:
        yield from (json.loads(line) for line in source)


def png(data):
    raw = base64.b64decode(data, validate=True)
    assert raw.startswith(b"\x89PNG\r\n\x1a\n") and raw[12:16] == b"IHDR"
    return sha256(raw).hexdigest(), struct.unpack(">II", raw[16:24])


def production(slot):
    rows, metadata = {}, {}
    for source in (slot / "service_wire").glob("*/IN.jsonl"):
        pid = int(source.parent.name)
        responses = {row["id"]: row for row in jsonl(source.parent / "OUT.jsonl") if "id" in row}
        for msg in jsonl(source):
            method = msg.get("method")
            if method == "tools/call":
                key = (pid, str(msg["id"]))
                assert key not in rows
                rows[key] = (msg["params"], responses[msg["id"]]["result"])
            elif method in ("resources/list", "resources/templates/list"):
                metadata[(pid, method)] = responses[msg["id"]].get("error", {}).get("code")
    db = sqlite3.connect((slot / "BUDGET.sqlite").as_uri()+"?mode=ro&immutable=1", uri=True)
    try:
        db.row_factory = sqlite3.Row
        ledger = list(db.execute("SELECT * FROM requests ORDER BY sequence"))
    finally:
        db.close()
    assert len(ledger) == len(rows) and all(r["admitted"] == 1 for r in ledger)
    result, sent_images = [], []
    for clock in ledger:
        request, reply = rows[(clock["wrapper_pid"], clock["request_id"])]
        assert request["name"] == clock["tool"] and clock["wire_returned_ns"] >= clock["wire_sent_ns"]
        content = reply["content"]
        assert content[0]["type"] == "text"
        for block in content[1:]:
            assert block["type"] == "image" and block["mimeType"] == "image/png"
            sent_images.append(png(block["data"]))
        result.append({"name": request["name"], "args": request["arguments"], "body": json.loads(content[0]["text"]),
                       "sent": clock["wire_sent_ns"], "back": clock["wire_returned_ns"], "error": reply["isError"]})
    return result, sent_images, metadata


def client(slot, turn):
    tools, images, metadata, declaration = [], [], [], False
    terminal = usage = None
    root = slot / "app_protocol"
    with (root / "RX.jsonl").open("rb") as source:
        for tag, line in zip(jsonl(root / "RX_TIMES.jsonl"), source, strict=True):
            assert tag["bytes"] == len(line) and source.tell() - len(line) == tag["offset"]
            msg = json.loads(line)
            params = msg.get("params") or {}
            method = msg.get("method")
            if method == "turn/completed" and params["turn"]["id"] == turn:
                assert terminal is None
                terminal = (params["turn"]["status"], tag["at_ns"])
            if params.get("turnId") != turn:
                continue
            item = params.get("item") or {}
            if method == "item/completed" and item.get("type") == "mcpToolCall":
                assert item["server"] == "human_eye"
                if item["tool"].startswith("human_eye_"):
                    tools.append((item["tool"], item["arguments"]))
                else:
                    metadata.append((item["tool"], item.get("error")))
            if method == "thread/tokenUsage/updated":
                usage = params["tokenUsage"]["total"]
            if method == "rawResponseItem/completed" and item.get("type") in ("custom_tool_call_output", "function_call_output"):
                blocks = item.get("output")
                if isinstance(blocks, str):
                    blocks = [{"type": "input_text", "text": blocks}]
                for block in blocks:
                    if block.get("type") == "input_image":
                        header, encoded = block["image_url"].split(",", 1)
                        assert header == "data:image/png;base64"
                        images.append(png(encoded))
                    elif "layer?" in block.get("text", "") and "target_id?" in block["text"]:
                        declaration = True
    assert declaration and terminal and usage
    return tools, images, metadata, terminal, usage


def native_state(slot, when):
    row = read(slot / ("NATIVE_" + when + ".json"))
    assert row["origin"] == "actual_unmodified_addon_TCP_queue" and row["response"]["status"] == "success"
    assert row["response"]["result"]["executed"] and row["error"] is None
    prefix, payload = row["response"]["result"]["result"].split("=", 1)
    assert prefix == "QA021"
    return json.loads(payload)


def audit_slots(raw, refinement_type):
    out, light_calls = {}, None
    reported = read(raw / "MODEL_RESULT.json")
    for name, tri in (("s01", 37742), ("s02", 37742), ("s03", 14244)):
        slot = raw / "runtime/formal_001" / name
        turn = read(slot / "turn_1/TURN.json")
        rows, images, native_meta = production(slot)
        app, received, meta, terminal, usage = client(slot, turn["turn_id"])
        assert [(r["name"], r["args"]) for r in rows] == app
        assert Counter(images) == Counter(received) and all(dim == (512, 512) for _, dim in received)
        assert native_state(slot, "BEFORE") == native_state(slot, "AFTER")
        assert read(slot / "ACTUAL_DELIVERY.json")["status"] == "no_saved_draft"
        orig = read(slot / "RESULT.json")
        assert orig["observed_turn_submissions"] == 1 and orig["gui_close"]["exit_code"] == 0
        assert orig["gui_close"]["process_reaped"] and orig["app_close"]["readers_joined"]
        catalog = read(slot / "VISIBLE_CATALOG.json")["human_eye"]["human_eye_local_refine"]["inputSchema"]
        assert set(catalog["required"]) == {"op", "session_id"}
        cfg = read(slot / "LIVE_026.json")["local_refine"]
        assert cfg["trial_limits"] == {"strengths": ["light", "moderate"], "attempts": 2}
        region = next(r for r in rows if r["name"] == "human_eye_scene_observe" and r["body"].get("region_ref", {}).get("source_triangle_indices") == [tri])
        binds = [r for r in rows if r["args"].get("op") == "bind"]
        ok = [r for r in binds if r["body"]["status"] == "bound"]
        bad = [r for r in binds if r["body"].get("error") == "local_refine_operation_arguments_invalid"]
        variants = Counter((tuple(sorted({"region_ref", "evidence_ref", "goal", "layer", "protect"} - r["args"].keys())),
                            tuple(sorted(r["args"].keys() - {"op", "session_id", "region_ref", "evidence_ref", "goal", "layer", "protect"})))
                           for r in bad)
        head = binds[0]
        assert head["args"]["region_ref"] == region["body"]["region_ref"]
        pair = {}
        if name in ("s01", "s03"):
            # Run the original product argument parser only. Live capture/ownership remains a separate check.
            ctx = SimpleNamespace(session_id=cfg["session_id"], review_file=None, sparse_targets=cfg["sparse_targets"],
                                  spec={"registration": cfg["registration"]})
            clean = dict(head["args"])
            assert clean.pop("target_id") == "guide"
            try:
                refinement_type._request(ctx, head["args"], cfg["session_id"])
            except ValueError as exc:
                assert str(exc) == head["body"]["error"]
            else:
                raise AssertionError("Historical first bind should have failed")
            assert refinement_type._request(ctx, clean, cfg["session_id"])["region_ref"] == region["body"]["region_ref"]
            assert head["args"]["evidence_ref"] == region["body"]["region_ref"]["region_id"]
            if ok:
                assert clean == ok[0]["args"]
            pair = {"only_extra_first_field": "target_id", "original_parser_accepts_without_it": True,
                    "equals_later_actual_success_args": clean == ok[0]["args"] if ok else None}
        assert all("next_requests" not in r["body"] and "required_arguments" not in r["body"] for r in bad)
        zero = turn["posted_ns"]
        to_s = lambda stamp: (stamp-zero)/1e9
        successful_measures = [r for r in rows if r["args"].get("op") == "measure_sparse" and r["body"].get("status") == "measured"]
        previews = [r for r in rows if r["args"].get("op") == "preview"]
        assert all(r["body"].get("status") != "previewed" for r in previews)
        assert terminal[0] == reported["slots"][name]["terminal_status"] and usage == reported["slots"][name]["usage"]
        for tool, error in meta:
            assert tool in ("list_mcp_resources", "list_mcp_resource_templates") and "-32601" in error["message"]
        if meta:
            assert all(-32601 in (v for (_, key), v in native_meta.items() if key == method)
                       for method in ("resources/list", "resources/templates/list"))
        out[name] = {"first_valid_region_s": to_s(region["back"]), "first_bind_reply_s": to_s(head["back"]),
                     "first_successful_bind_s": to_s(ok[0]["back"]) if ok else None,
                     "first_successful_measure_s": to_s(successful_measures[0]["back"]) if successful_measures else None,
                     "bind_attempts": len(binds), "generic_bind_rejections": len(bad), "successful_binds": len(ok),
                     "generic_bind_missing_extra": [{"missing": list(k[0]), "extra": list(k[1]), "count": n} for k,n in variants.items()],
                     "first_bind_replay": pair, "scene_calls": len(rows), "tool_error_count": sum(r["error"] for r in rows),
                     "ordinary_images_matched_in_model_input": len(received), "host_metadata_attempts_failed": len(meta),
                     "terminal": terminal[0], "terminal_s": to_s(terminal[1]), "usage": usage,
                     "new_preview": False, "saved": False, "geometry_unchanged": True}
        if name == "s01":
            assert len(previews) == len(successful_measures) == 1
            light_calls = (ok[0]["body"], successful_measures[0]["body"], previews[0]["body"])
    return out, light_calls


def check_light(raw, calls, arrays, checked, propose):
    bound, measured, refused = calls
    observed = refused["surface_estimate"]
    assert refused["reason"] == "sparse_joint_feasibility_unconfirmed" and refused["wrote_shape_key"] is False
    assert observed["joint"]["bounded_projection_sweeps"] == 512
    evidence = measured["target_evidence"]
    assert evidence["status"] == "qualified" and evidence["geometry_sha256"] == refused["base_geometry_sha256"]
    # Nonnegative weights certificate. Each vertex contributes at most once to the sum of all outward moves.
    multipliers = [Fraction(278, 100), Fraction(46, 100)]
    coefs = Counter()
    lower = Fraction(0)
    for point, weight, target in zip(evidence["points"], multipliers, observed["joint"]["conservative_target_mm"], strict=True):
        assert abs(target - (point["interval_mm"][0] - observed["coordinate_rounding_reserve_mm"])) < 1e-12
        for vertex, bary in zip(point["vertices"], point["barycentric"], strict=True):
            coefs[vertex] += weight * Fraction(bary)
        lower += weight * (Fraction(target) - Fraction("1e-9"))
    ceiling = Fraction(observed["fixed_lift_budget_mm"])
    assert min(coefs.values()) >= 0 and max(coefs.values()) <= 1 and lower > ceiling
    quality = read(raw / "scoring/holdout/QUALITY.json")
    score = read(checked(quality["actual"]))
    src = read(checked(score["before_input"]))
    before = arrays(src["native_before"]["arrays"])
    actual = arrays(score["independent_reopen"]["arrays"])
    reg = read(checked(src["native_before"]["proof"]))["registration"]
    axis = np.array(reg["view_direction_outward"])
    axis /= np.linalg.norm(axis)
    replay = {}
    for strength in ("light", "moderate"):
        delta, detail = propose(evidence, before["world"], axis, before["weights"], before["edges"], before["edge_lengths_m"],
                                reg["units_m"], bound["strength_caps_mm"][strength] / 1000, observed["slope_limit"],
                                observed["coordinate_rounding_reserve_mm"] / 1000)
        entry = {"status": detail["status"], "reason": detail.get("reason")}
        if strength == "light":
            assert delta is None and detail["reason"] == refused["reason"]
        else:
            assert delta is not None and detail["status"] == "proposed"
            local = (before["local"].astype(float) + np.linalg.solve(before["matrix"][:3,:3], delta.T).T).astype(np.float32)
            assert local.tobytes() == actual["local"].tobytes()
            entry["matches_engineering_file_all_vertices"] = len(local)
        replay[strength] = entry
    return {"scope": "The two prescribed conservative targets, with nonnegative original axial strokes",
            "light_total_ceiling_mm": float(ceiling), "two_targets_total_lower_bound_mm": float(lower),
            "minimum_shortfall_mm": float(lower-ceiling), "max_combined_barycentric_coefficient": float(max(coefs.values())),
            "nonnegative_certificate_weights": [str(x) for x in multipliers], "original_kernel_read_only_replay": replay}
