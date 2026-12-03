"""Recompute first/follow-up location and media from actual wire alongside frozen truth."""

import argparse
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from math import ceil, floor
from pathlib import Path
import re

import numpy as np
from PIL import Image

from run_vision066 import FOLLOW, PROMPT, ROOT, checked, need, pin, put, read


BOXES = re.compile(r"\[\s*(0(?:\.\d+)?|1(?:\.0+)?)\s*[,，]\s*(0(?:\.\d+)?|1(?:\.0+)?)"
                   r"\s*[,，]\s*(0(?:\.\d+)?|1(?:\.0+)?)\s*[,，]\s*(0(?:\.\d+)?|1(?:\.0+)?)\s*\]")


def stream(path):
    length = 0
    for data in path.read_bytes().splitlines(keepends=True):
        yield length, json.loads(data)
        length += len(data)


def media_parts(content):
    for item in content:
        kind = item.get("type")
        if kind == "image" and item.get("mimeType", "").startswith("image/"):
            value = item["data"]
        elif kind == "input_image" and str(item.get("image_url")).startswith("data:image/"):
            value = item["image_url"].split(",", 1)[1]
        else:
            if type(item.get("output")) is list:
                yield from media_parts(item["output"])
            continue
        raw = b64decode(value, validate=True)
        with Image.open(BytesIO(raw)) as img:
            size, format_ = img.size, img.format
            decoded = sha256(img.convert("RGB").tobytes()).hexdigest()
        yield {"sha256": sha256(raw).hexdigest(), "bytes": len(raw), "size": size, "format": format_,
               "rgb_pixels_sha256": decoded}


def target_metrics(answer, score, slot):
    label = np.asarray(Image.open(checked(score["masks"][slot]["path"]))) > 0
    skin = np.load(checked(score["masks"][slot]["first_hit_skin_mask"]), allow_pickle=False)
    active_target = label & skin
    height, width = label.shape
    outputs = []
    for found in BOXES.finditer(answer):
        a,b,c,d = map(float, found.groups())
        if not (0 <= a < c <= 1 and 0 <= b < d <= 1):
            continue
        x0, y0, x1, y1 = floor(a*width), floor(b*height), ceil(c*width), ceil(d*height)
        geom = skin[y0:y1, x0:x1]
        hit = int(active_target[y0:y1, x0:x1].sum())
        area = (x1 - x0) * (y1 - y0)
        truth_fraction = hit / int(active_target.sum()) if active_target.any() else None
        precision = hit / area
        outputs.append({"normalized": [a, b, c, d], "px": [x0, y0, x1, y1], "box_pixels": area,
                        "part_of_image": area / (height * width), "target_side": (
                            "left" if c < .5 else ("right" if a >= .5 else "straddles_screen_midline")),
                        "first_hit_skin_in_box": int(geom.sum()), "visible_target_total": int(active_target.sum()),
                        "visible_target_in_box": hit, "target_recall": truth_fraction,
                        "target_precision_among_box": precision,
                        "healthy_or_unlabelled_first_hit_in_box": int(geom.sum()) - hit,
                        "visible_target_passes_numeric_box_gate": bool(truth_fraction is not None
                            and truth_fraction >= .25 and precision >= .10 and area / (width*height) <= .15),
                        "overbroad_by_area": area / (width*height) > .15})
    return outputs


def inspect_slot(leaf, score, slot, fixture):
    result = read(leaf / "RESULT.json")
    app = leaf / "app_protocol"
    send = list(stream(app / "TX.jsonl"))
    recv = list(stream(app / "RX.jsonl"))
    clock = list(stream(app / "RX_TIMES.jsonl"))
    receipts = {row["offset"]: row["at_ns"] for _, row in clock}
    seen_tools = []
    for original in sorted((leaf / "service_wire").glob("*/IN.jsonl")):
        out = {row["id"]: row for _, row in stream(original.with_name("OUT.jsonl")) if "id" in row and "method" not in row}
        for _, frame in stream(original):
            if frame.get("method") != "tools/call":
                continue
            response = out.get(frame["id"])
            if response is None:
                continue
            content = response.get("result", {}).get("content") or []
            body = None
            if content and content[0].get("type") == "text":
                try:
                    body = json.loads(content[0]["text"])
                except json.JSONDecodeError:
                    body = content[0]["text"]
            seen_tools.append({"arguments": frame["params"], "business_result": body, "source_wire": pin(original),
                               "reply": pin(original.with_name("OUT.jsonl")), "media": list(media_parts(content))})
    wanted = read(checked(fixture["render"]))["images"]
    image_keys = {row["sha256"]: key for key, row in wanted.items()}
    raw_imgs = []
    raw_text_tools = []
    billed = []
    for offset, response in recv:
        params = response.get("params") or {}
        item = params.get("item") or {}
        if response.get("method") == "thread/tokenUsage/updated":
            billed.append({"at_ns": receipts[offset], "turn": params.get("turnId"), "usage": params.get("tokenUsage")})
        if (response.get("method") != "rawResponseItem/completed"
                or item.get("role") not in {"user", None}
                or item.get("type") not in {"message", "custom_tool_call_output", "function_call_output"}):
            continue
        content = item.get("content") or item.get("output") or []
        if not isinstance(content, list):
            continue
        text = [part.get("text", "") for part in content if type(part) is dict and part.get("text")]
        for picture in media_parts(content):
            raw_imgs.append({"at_ns": receipts[offset], "turn": params.get("turnId"),
                             "kind": item.get("type"), "role": item.get("role"),
                             "call_id": item.get("call_id"), "sha_matches_original": image_keys.get(picture["sha256"]), **picture})
        if item.get("type") != "message":
            for request in seen_tools:
                provider = request.get("business_result")
                if not isinstance(provider, dict):
                    continue
                binding = provider.get("native_binding") or {}
                unique = binding.get("evaluated_geometry_sha256")
                if unique and any(unique in part for part in text) and provider.get("point_checks"):
                    raw_text_tools.append({"at_ns": receipts[offset], "turn": params.get("turnId"),
                        "call_id": item.get("call_id"), "geometry_sha256": unique, "native_points": provider["point_checks"]})
    turns = {}
    for i, prompt in ((1, PROMPT), (2, FOLLOW)):
        here = leaf / f"turn_{i}"
        if not (here / "TURN.json").exists():
            continue
        receipt = read(here / "TURN.json")
        turn_id = receipt["turn_id"]
        final = (here / "FINAL.txt").read_text(encoding="utf8") if (here / "FINAL.txt").exists() else ""
        stream_parts = [row for row in read(here / "VISIBLE.json") if row.get("text")]
        first_nonempty = min((row["at_ns"] for row in stream_parts), default=None)
        turns[i] = {"id": turn_id, "posted_ns": receipt["posted_ns"], "actual_model_echo_images": [
                        row for row in raw_imgs if row["turn"] == turn_id],
                    "matched_native_text": [row for row in raw_text_tools if row["turn"] == turn_id],
                    "final": final, "boxes": target_metrics(final, score, slot),
                    "first_visible_text_ns": first_nonempty, "final_ns": receipt["final_ns"],
                    "completed_ns": receipt["turn_terminal_ns"], "model_status": receipt["status"],
                    "actual_dispatched_business_calls": receipt["tools"], "final_file": receipt["final"],
                    "usage_updates": [row for row in billed if row["turn"] == turn_id]}
    return {"slot": slot, "status": result["status"], "owned_closed": result.get("owner_exit"),
            "result": pin(leaf / "RESULT.json"), "wall_ns": result["wall_ns"], "app_rx": pin(app / "RX.jsonl"),
            "turns": turns, "actual_declared_turns": sum(row.get("method") == "turn/start" for _, row in send),
            "native_wire_tools": seen_tools, "model_attempt_receipt": result.get("combined_budget")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("formal", type=Path)
    parser.add_argument("gate", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    selected = read(args.gate)
    score = read(checked(selected["scoring"]))
    fixtures = read(checked(selected["images"]))["cases"]
    finished = read(args.formal / "SUMMARY.json")["slots"]
    cases = {slot: inspect_slot(args.formal / slot, score, slot, fixtures[slot]) for slot in finished}
    put(args.output, {"score_freeze": selected["scoring"], "source": selected["vision_source"], "formal": cases})
