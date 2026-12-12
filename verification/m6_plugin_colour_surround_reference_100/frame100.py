"""Cross-check the raw model frame using the original App call ID, separately for each occurrence."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from intake100 import ROOT, OLD, pin, read


def png(block):
    payload = block.get("data") or block["image_url"].split(",", 1)[1]
    binary = b64decode(payload, validate=True)
    assert binary.startswith(b"\x89PNG\r\n\x1a\n")
    return sha256(binary).hexdigest()


def fields(texts, body):
    selected = {k: body[k] for k in ("status", "reason", "classification", "strict_photo_constraint",
                                     "next_requests", "rendered_fit", "surround_reference") if k in body}
    for view, data in body.get("surround_reference", {}).get("views", {}).items():
        selected[view + ".regions"] = data["regions"]
        selected[view + ".witness"] = data["witness"]
    record = {}
    for name, part in selected.items():
        if part is None:
            continue
        matches = []
        for spaces in (None, (",", ":")):
            encoded = json.dumps(part, ensure_ascii=False, separators=spaces)
            fragment = '"' + name.split(".")[-1] + '":' + (" " if not spaces else "") + encoded
            matches.extend(i for i, text in enumerate(texts) if fragment in text)
        record[name] = sorted(set(matches))
    return record


def frame_join(slot):
    cost = read(slot / "COSTS.json")["turns"][0]
    start = cost["posted_ns"]
    calls, outputs, arrives = {}, {}, {}
    archive = slot / "app_protocol/RX.jsonl"
    with archive.open("rb") as rx, (slot / "app_protocol/RX_TIMES.jsonl").open("rb") as times:
        offset = 0
        for sample, line in zip(times, rx, strict=True):
            stamp = json.loads(sample)
            assert stamp["offset"] == offset and stamp["bytes"] == len(line)
            offset += len(line)
            message = json.loads(line)
            params = message.get("params") or {}
            item = params.get("item") or {}
            if message.get("method") == "item/completed" and item.get("type") == "mcpToolCall":
                arrives[item["id"]] = stamp["offset"]
            if message.get("method") != "rawResponseItem/completed":
                continue
            edge = (params["threadId"], params["turnId"])
            if item.get("type") == "custom_tool_call":
                calls[item["id"]] = (edge, item["call_id"], stamp["offset"])
            if item.get("type") == "custom_tool_call_output":
                parts = item["output"]
                if isinstance(parts, str):
                    parts = [{"type":"input_text", "text":parts}]
                images = [png(part) for part in parts if part["type"] == "input_image"]
                texts = [part["text"] for part in parts if part["type"] == "input_text"]
                outputs.setdefault((edge, item["call_id"]), []).append((stamp, images, texts))

    requests = []
    for channel in sorted((slot / "service_wire").iterdir()):
        if not (channel / "IN.jsonl").exists():
            continue
        with (channel / "OUT.jsonl").open("rb") as received:
            responses = {r.get("id"): r for r in map(json.loads, received)}
        with (channel / "IN.jsonl").open("rb") as sent:
            for req in map(json.loads, sent):
                if req.get("method") != "tools/call":
                    continue
                params = req["params"]
                meta = params["_meta"]
                parent = meta["itemId"]
                execution = meta["callId"]
                items = responses.get(req["id"], {}).get("result", {}).get("content", [])
                hashes = [png(part) for part in items if part["type"] == "image"]
                payload = next((part["text"] for part in items if part["type"] == "text"), "")
                try:
                    body = json.loads(payload)
                except ValueError:
                    body = {}
                roles = [pic.get("role") for pic in body.get("images", [])]
                if len(roles) != len(hashes):
                    roles = [None]*len(hashes)
                requests.append((parent, execution, req["id"], params, payload, hashes, roles, body))

    multiplicity = Counter((item[0], digest) for item in requests for digest in item[5])
    rows = []
    for parent, execution, rpc, params, payload, hashes, roles, body in requests:
        row = {"rpc": rpc, "op": params["arguments"].get("op"), "status": body.get("status"),
               "subcall": execution, "parent_id": parent, "app_event_offset": arrives.get(execution),
               "wire_image_sha256": hashes, "wire_image_roles": roles, "original_characters": len(payload),
               "linked_frames": []}
        rows.append(row)
        if parent not in calls:
            continue
        edge, call_id, initial = calls[parent]
        details = params["_meta"]["x-codex-turn-metadata"]
        assert edge == (details["thread_id"], details["turn_id"])
        row.update(call_id=call_id, parent_offset=initial, model=details["model"], effort=details["reasoning_effort"])
        for stamp, images, texts in outputs.get((edge, call_id), []):
            assert stamp["offset"] > initial
            frame = {"offset": stamp["offset"], "seconds_from_prompt": (stamp["at_ns"]-start)/1e9,
                     "raw_model_png_sha256": images, "characters": list(map(len, texts)),
                     "complete_original_text": bool(payload and any(payload in text for text in texts)),
                     "exact_fields_in_raw_text": fields(texts, body), "association": []}
            for pos, digest in enumerate(hashes):
                duplicates = multiplicity[(parent, digest)]
                hits = [i for i, value in enumerate(images) if digest == value]
                state = "absent" if not hits else "unique" if duplicates == len(hits) == 1 else "ambiguous"
                frame["association"].append({"wire_index": pos, "role": roles[pos],
                                             "state": state, "raw_png_indices": hits})
            row["linked_frames"].append(frame)
    return {"inputs": [pin(archive), pin(slot / "COSTS.json")], "business_attempts": cost["business_attempts"],
            "basis": "same App thread, turn, itemId, call_id and raw model output with exact decoded PNG digest",
            "rows": sorted(rows, key=lambda r: r.get("parent_offset", 10**14))}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("slot", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    base = args.slot.resolve(strict=True)
    assert base.is_relative_to(ROOT / "consumer") or base.is_relative_to(OLD / "consumer")
    report = frame_join(base)
    if args.write:
        assert base.is_relative_to(ROOT / "consumer")
        with (base / "MATCHED_MODEL_FRAMES.json").open("x") as stream:
            json.dump(report, stream, indent=2)
    for row in report["rows"]:
        print(row["rpc"], row["op"], row["status"], len(row["wire_image_sha256"]),
              [(f["complete_original_text"], [a["state"] for a in f["association"]]) for f in row["linked_frames"]])
