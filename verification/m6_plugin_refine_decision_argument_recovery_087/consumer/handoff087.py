"""Carry an actual failed ordinary request as user evidence, without synthesizing a model turn."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

from replay087 import ROOT, checked, need, pin, prior, put, read

ROLES = prior.CASEBOOK["requested_picture_roles"]
SCHEMA = ROOT / "consumer/app_schema_001/v2/TurnStartParams.json"


def stage(leaf, ref, view, pictures, attempted, rejected, records):
    published = {row["role"]: row for row in view["reviewed_draft"]["pictures"]}
    need(view["reviewed_draft"]["preview_ref"] == ref and list(published) == ROLES,
         "Recovery must carry the actual decision view in the frozen role order")
    outgoing = {"preview_ref": ref, "issued_actions": view["reviewed_draft"]["choices"],
                "originals": list(published.values()), "attempted_request": {"tool": prior.TOOL, "arguments": attempted},
                "rejection": rejected}
    summary = json.dumps(outgoing, ensure_ascii=False, separators=(",", ":"))
    inputs = [{"type": "text", "text": summary, "text_elements": []}]
    paths = {}
    mounted = leaf / "work/draft_images"
    mounted.mkdir(exist_ok=False)
    for role in ROLES:
        photo = pictures[role]["published"]
        need(photo is not None and photo["sha256"] == published[role]["sha256"], "Missing actual current ordinary original")
        source = checked(photo)
        existing = pin(source)
        path = mounted / f"{role}.png"
        with path.open("xb") as sink:
            sink.write(source.read_bytes())
        attached = pin(path)
        need(all(existing[key] == attached[key] for key in ("bytes", "sha256")), "Mounted image bytes changed")
        inputs.append({"type": "localImage", "path": attached["path"]})
        paths[role] = {"ordinary_published": existing, "attached": attached}
    return put(leaf / "RECOVERY_INPUT_PARTS.json", {"parts": inputs, "role_order": ROLES, "originals": paths,
               "raw_inputs": records, "handoff_origin": "operator_attached_real_same_arm_app_tool_receipts",
               "no_previous_model_turn": True, "text_sha256": sha256(summary.encode()).hexdigest()})


def native_turn_parts(bundle):
    return read(checked(bundle))["parts"]


def schema_proof():
    schema = read(SCHEMA)
    items = schema["properties"]["input"]
    need(items["type"] == "array" and items.get("maxItems", 6) >= 6, "Actual App schema does not allow one evidence bundle and its question")
    variants = schema["definitions"]["UserInput"]["oneOf"]
    names = {choice["properties"]["type"]["enum"][0] for choice in variants}
    need({"text", "localImage"} <= names, "Ordinary input schema did not expose text and local image variants")
    return pin(SCHEMA)


def zero_model_recipient(app, opened, leaf, bundle):
    sent = read(checked(bundle))
    schema = schema_proof()
    primary = sent["parts"][0]["text"]
    need(json.loads(primary)["rejection"]["isError"] is True and
         len(sent["parts"]) == 5 and sent["role_order"] == ROLES,
         "Prepared zero-model recipient input omitted actual rejection or real pictures")
    content = [{"type": "input_text", "text": primary}]
    for role in ROLES:
        blob = checked(sent["originals"][role]["attached"]).read_bytes()
        content.append({"type": "input_image", "image_url": "data:image/png;base64," + b64encode(blob).decode("ascii")})
    frame = {"threadId": opened["thread_id"], "items": [{"type": "message", "role": "user", "content": content}]}
    started = perf_counter_ns()
    reply = app.request("thread/inject_items", frame, timeout_s=20)
    observed = perf_counter_ns()
    thread = app.request("thread/read", {"threadId": opened["thread_id"], "includeTurns": False}, timeout_s=20)
    need(thread["thread"]["id"] == opened["thread_id"], "Engineering recipient thread changed")
    return put(leaf / "ORDINARY_CONTROLLED_HANDOFF_RECIPIENT.json", {
        "thread_id": opened["thread_id"], "ordinary_recipient_ack": reply, "ack_ns": observed, "wall_ns": observed-started,
        "bundle": bundle, "input_schema": schema, "actual_role": "user", "zero_inference": True,
        "request_in_actual_app_provenance": str(leaf / "app_protocol/TX.jsonl"),
        "used_only_for_engineering": True, "model_input_not_claimed": True})


def assert_recipient(leaf, record, bundle):
    wanted = read(checked(bundle)); witness = read(checked(record))
    tx = leaf / "app_protocol/TX.jsonl"
    rows = [row for _, row in prior.production.stream(tx) if row.get("method") in ("thread/inject_items", "turn/start")]
    need(len(rows) == 1 and rows[0]["method"] == "thread/inject_items", "Engineering recipient consumed a model turn or repeated evidence")
    row, = rows
    frame = row["params"]
    message, = frame["items"]
    actual = message["content"]
    need(frame["threadId"] == witness["thread_id"] and message["role"] == "user" and
         actual[0]["text"] == wanted["parts"][0]["text"] and len(actual) == 5,
         "Ordinary App recipient did not get the exact current user evidence")
    for role, part in zip(ROLES, actual[1:], strict=True):
        check_image(part, wanted["originals"][role]["attached"])
    rx = leaf / "app_protocol/RX.jsonl"
    need(any(reply.get("id") == row["id"] and reply.get("result") == witness["ordinary_recipient_ack"]
             for _, reply in prior.production.stream(rx)), "Actual ordinary App never acknowledged the evidence bundle")
    return {"app_tx": pin(tx), "app_rx": pin(rx), "actual_request_id": row["id"], "originals": wanted["originals"],
            "model_receipt_claimed": False}


def check_image(content, expected):
    mime, encoded = content["image_url"].split(",", 1)
    decoded = b64decode(encoded, validate=True)
    need(content["type"] == "input_image" and mime == "data:image/png;base64" and len(decoded) == expected["bytes"]
         and sha256(decoded).hexdigest() == expected["sha256"], "Original actual App image bytes or order changed")


def actual_model_receipt(leaf, bundle, question):
    turn = read(leaf / "turn_1/TURN.json")
    source = read(checked(bundle))
    rx = leaf / "app_protocol/RX.jsonl"
    timestamps = {row["offset"]: row["at_ns"] for _, row in prior.production.stream(rx.with_name("RX_TIMES.jsonl"))}
    rows = []
    for offset, frame in prior.production.stream(rx):
        params = frame.get("params") or {}
        item = params.get("item") or {}
        if frame.get("method") != "rawResponseItem/completed" or item.get("role") != "user" or params.get("turnId") != turn["turn_id"]:
            continue
        content = item.get("content", [])
        if not content or content[0].get("text") != question:
            continue
        need(content[1].get("text") == source["parts"][0]["text"], "Model received changed menu or rejection bytes")
        photos = [(i, row) for i, row in enumerate(content) if row.get("type") == "input_image"]
        for role, (index, photo) in zip(ROLES, photos, strict=True):
            need(index > 1, "Model picture arrived before the evidence text")
            check_image(photo, source["originals"][role]["attached"])
        rows.append({"offset": offset, "received_at_ns": timestamps[offset], "ordered_images": source["originals"],
                     "real_turn_id": turn["turn_id"], "exact_evidence_text_sha256": source["text_sha256"]})
    return put(leaf / "ACTUAL_MODEL_RECOVERY_INPUT.json", {"status": "observed" if rows else "unobserved", "rows": rows,
               "bundle": bundle, "app_rx": str(rx), "engineered_previous_model_turn": False})
