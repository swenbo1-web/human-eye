"""Recover B's actual four model pictures, streamed choice and unsaved deadline outcome."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from pathlib import Path

from app085 import need, pin, previous, production, put, read


def seal(leaf, out):
    window = read(leaf / "MODEL_WINDOW.json")
    begin, limit = window["begin_ns"], window["absolute_deadline_ns"]
    q2 = read(leaf / "turn_2/TURN.json")
    raw = leaf / "app_protocol/RX.jsonl"
    clocks = {r["offset"]: r["at_ns"] for _, r in production.stream(raw.with_name("RX_TIMES.jsonl"))}
    native = list(production.native_calls(leaf))
    (_, prepared, _), = [entry for entry in native if entry[0]["arguments"].get("op") == "prepare_reference_trial"]
    (request, view, _), = [entry for entry in native if entry[0]["arguments"].get("op") == "view_preview"]
    roles = {row["sha256"]: row for row in view["images"] if row["role"] in previous.DECISION_ROLES}
    required = previous.DECISION_ROLES
    app_reply, interrupted = None, None
    seen, streamed, text = {}, [], ""
    retained_stream = None
    condition = "我选择保留"
    for offset, event in production.stream(raw):
        method, params = event.get("method"), event.get("params") or {}
        at = clocks[offset]
        item = params.get("item") or {}
        if method == "item/completed" and item.get("id") == request["_meta"]["callId"]:
            app_reply = {"offset": offset, "at_ns": at, "status": item.get("status")}
        if method == "rawResponseItem/completed" and params.get("turnId") == q2["turn_id"]:
            output = item.get("output")
            for row in output if isinstance(output, list) else ():
                if row.get("type") != "input_image":
                    continue
                mime, data = row["image_url"].split(",", 1)
                png = b64decode(data, validate=True)
                digest = sha256(png).hexdigest()
                if mime == "data:image/png;base64" and (role := roles.get(digest)):
                    need(role["bytes"] == len(png) and role["preview_ref"] == view["preview_ref"],
                         "A required model PNG no longer proves this ordinary draft")
                    seen[role["role"]] = {"offset": offset, "at_ns": at, "sha256": digest, "bytes": len(png)}
        if method == "item/agentMessage/delta" and params.get("turnId") == q2["turn_id"] and required <= seen.keys():
            text += params["delta"]
            streamed.append({"offset": offset, "at_ns": at, "text": params["delta"]})
            if retained_stream is None and condition in text:
                retained_stream = streamed[-1]
        if method == "turn/completed" and params["turn"]["id"] == q2["turn_id"]:
            interrupted = {"offset": offset, "at_ns": at, "status": params["turn"]["status"]}
    need(app_reply and set(seen) == required and retained_stream and streamed and interrupted
         and max(r["at_ns"] for r in seen.values()) < streamed[0]["at_ns"] <= retained_stream["at_ns"] < limit
         and interrupted["status"] == "interrupted" and interrupted["at_ns"] >= limit
         and "复核，再另存副本" in text, "Actual B model input or streamed keep decision did not bind to its original cutoff")
    reached = [entry[0] for entry in native if entry[0]["arguments"].get("op") in ("review", "commit", "revert")]
    (attempt,) = reached
    need(attempt["arguments"]["op"] == "revert" and "callId" not in attempt["_meta"]
         and attempt["arguments"]["preview_ref"] == view["preview_ref"] and not list((leaf / "delivery").glob("*.blend")),
         "A B real model review or disposition reached the ordinary service unexpectedly")
    denied = []
    for source in (leaf / "m4_runtime/stock_wire").glob("*/BUSINESS.jsonl"):
        denied.extend({"file": pin(source), "raw_offset": offset, **r} for offset, r in production.stream(source)
                      if r.get("route_failure") and r["started_ns"] >= limit and not r["stock_sent"])
    (post_only,) = denied
    main = leaf / "OWNER_EXIT.json"
    companion = leaf / "m4_native/TERMINAL_OWNERSHIP.json"
    need(read(main)["status"] == read(companion)["status"] == "pass", "B private draft window failed to close")
    return put(out, {"status": "verbal_keep_before_shared_deadline_without_selected_delivery", "unchanged_failed_slot": pin(leaf / "RESULT.json"),
            "raw_actual_app": pin(raw), "absolute_window": pin(leaf / "MODEL_WINDOW.json"), "preview_ref": view["preview_ref"],
            "physical_source_triangle": prepared["source_region"]["region_ref"]["source_triangle_indices"],
            "actual_short_ref": prepared["selected_observation_ref"], "four_started_in_model_at": seen,
            "actual_app_reply_before_shared_deadline_ns": limit - app_reply["at_ns"],
            "actual_photo_model_offset_from_begin_ns": {role: value["at_ns"] - begin for role, value in seen.items()},
            "first_visible_assessment": streamed[0], "on_time_streamed_keep": retained_stream,
            "streamed_assessment_text": text, "turn_interrupted": interrupted,
            "no_model_review_or_save_sent": True, "no_delivered_blender": True,
            "post_operator_revert_refused_before_stock": post_only,
            "main_private_exit": pin(main), "companion_private_exit": pin(companion),
            "new_scene_requests": 0, "new_model_turns": 0})


def seal_saved(leaf, out):
    window = read(leaf / "MODEL_WINDOW.json")
    begin, limit = window["begin_ns"], window["absolute_deadline_ns"]
    q2 = read(leaf / "turn_2/TURN.json")
    rows = list(production.native_calls(leaf))
    (selected,) = [row for row in rows if row[0]["arguments"].get("op") == "commit"]
    request, body, packet = selected
    (prepared,) = [row[1] for row in rows if row[0]["arguments"].get("op") == "prepare_reference_trial"]
    (view,) = [row[1] for row in rows if row[0]["arguments"].get("op") == "view_preview"]
    (reviewed,) = [row[1] for row in rows if row[0]["arguments"].get("op") == "review"]
    existing = Path(body["path"]).resolve(strict=True)
    saved = pin(existing)
    need(body["status"] == "saved" and saved["sha256"] == body["saved_sha256"] and saved["bytes"] == body["bytes"]
         and body["preview_ref"] == view["preview_ref"] == reviewed["preview_ref"]
         and reviewed["status"] == "reviewed" and reviewed["checks"]["status"] == "pass"
         and existing.is_relative_to((leaf / "delivery").resolve()), "Actual saved file or protected review changed provenance")
    execution = request["_meta"]["callId"]
    meter = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    (commit_provider,) = [r["provider"] for r in meter["attempts"] if r["execution_id"] == execution]
    phase = read(leaf / "PHASE_AND_BUDGET.json")
    (post_verify,) = [op for op in phase["operator"] if op["arguments"]["op"] == "verify_delivery"]
    need(post_verify["phase"] == "post" and post_verify["arguments"]["operation_id"] == body["operation_id"],
         "Post-only audit verification did not address the actual saved file")
    marks = {}
    for source in (leaf / "m4_runtime/stock_wire").glob("*/BUSINESS.jsonl"):
        for offset, row in production.stream(source):
            marks[row["parameter_sha256"]] = {"file": pin(source), "offset": offset, **row}
    commit = marks[commit_provider["sha256"]]
    post = marks[post_verify["provider"]["sha256"]]
    need(commit["stock_sent"] and commit["stock_returned"] and commit["published_ns"] < limit
         and post["started_ns"] > limit and not post["stock_sent"] and not post["stock_returned"],
         "Actual model save and late operator-only refusal lost their distinct deadlines")
    model_calls = [r["provider"] for r in meter["attempts"] if (r["provider"] or {}).get("wire_sent_ns") is not None]
    need(len(model_calls) == 10 and all(marks[r["sha256"]]["stock_sent"] and marks[r["sha256"]]["stock_returned"]
                                       for r in model_calls), "Formal model and post carrier meters differ from actual stock")
    nested = read(leaf / "INTERNAL_M4_BUSINESS.json")
    need(nested["formal_nested_sent"] == nested["formal_nested_replied"] == 3, "Three distinct physical child operations expected")
    roles = {row["sha256"]: row for row in view["images"] if row["role"] in previous.DECISION_ROLES}
    content, = [part["text"] for part in packet["content"] if part["type"] == "text"]
    raw = leaf / "app_protocol/RX.jsonl"
    stamps = {row["offset"]: row["at_ns"] for _, row in production.stream(raw.with_name("RX_TIMES.jsonl"))}
    images, released, announced = {}, [], []
    client = terminal = None
    for offset, frame in production.stream(raw):
        meta = frame.get("params") or {}
        item = meta.get("item") or {}
        at = stamps[offset]
        if meta.get("turnId") == q2["turn_id"] and frame.get("method") == "item/completed" and item.get("id") == execution:
            need(item["status"] == "completed" and (item.get("result") or {})["content"] == packet["content"], "Client body differs from real save")
            client = {"at_ns": at, "offset": offset}
        if meta.get("turnId") == q2["turn_id"] and frame.get("method") == "rawResponseItem/completed":
            output = item.get("output")
            for part in output if isinstance(output, list) else ():
                if part.get("type") == "input_image":
                    data = b64decode(part["image_url"].split(",", 1)[1], validate=True)
                    digest = sha256(data).hexdigest()
                    if (role := roles.get(digest)) and role["bytes"] == len(data):
                        images[role["role"]] = {"offset": offset, "at_ns": at, "sha256": digest, "bytes": len(data)}
                if part.get("text") == content:
                    released.append({"offset": offset, "at_ns": at, "before_cutoff_ns": limit-at})
            if item.get("role") == "assistant" and item.get("phase") == "commentary":
                text = "".join(part.get("text", "") for part in item.get("content", ()))
                if "决定保留" in text:
                    announced.append({"offset": offset, "at_ns": at, "text": text})
        if frame.get("method") == "turn/completed" and (meta.get("turn") or {}).get("id") == q2["turn_id"]:
            terminal = {"at_ns": at, "offset": offset, "status": meta["turn"]["status"]}
    need(set(images) == previous.DECISION_ROLES and max(i["at_ns"] for i in images.values()) < commit["stock_sent_ns"]
         and client and released and announced and client["at_ns"] < released[0]["at_ns"] < limit
         and announced[-1]["at_ns"] < commit["stock_sent_ns"] and terminal and terminal["status"] == "interrupted"
         and q2["status"] == "fail" and q2["final_ns"] is None and terminal["at_ns"] >= limit,
         "Four actual model images, verbal selection, received save body and eventual interruption do not bind")
    return put(out, {"status": "on_time_model_save_and_receipt_no_final_or_ordinary_cold_in_window",
            "original_incomplete_slot": pin(leaf / "RESULT.json"), "saved": saved, "actual_save_response": body,
            "actual_before_after_model_picture_roles": images, "source": prepared["source_region"]["region_ref"]["source_triangle_indices"],
            "on_time_explicit_visible_decision": announced, "actual_commit_stock": commit,
            "actual_commit_in_app": client, "actual_commit_in_model": released, "terminal": terminal,
            "post_operator_verify_did_not_reach_stock": post, "real_formal_m6_business": len(model_calls),
            "real_formal_inner_m4_business": nested["formal_nested_sent"], "post_carrier_count_separate": 1,
            "actual_release_delay_since_start_ns": released[0]["at_ns"]-begin, "await_independent_cold": True,
            "new_scene_requests": 0, "new_model_turns": 0})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("leaf", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--saved", action="store_true")
    args = cli.parse_args()
    print((seal_saved if args.saved else seal)(args.leaf, args.out))
