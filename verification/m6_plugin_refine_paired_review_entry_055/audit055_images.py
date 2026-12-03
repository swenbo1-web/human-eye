"""Separate native PNG receipt, model intake and user-visible image delivery."""
from __future__ import annotations

import base64
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

from freeze055 import ROOT, pin, read, write
from audit054_blind import frames, require
from audit054_wire import stable_native
import audit_app054 as direct


DIAGNOSTIC = ROOT.with_name("M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054-R1")


def png(data):
    image = Image.open(BytesIO(data))
    require(image.format == "PNG", "provider media is not a PNG")
    image.load()
    return {"sha256": sha256(data).hexdigest(), "bytes": len(data), "size": list(image.size),
            "decoded_rgb_sha256": sha256(image.convert("RGB").tobytes()).hexdigest()}


def embedded(reply):
    content = reply.get("content", [])
    if len(content) == 1 and content[0].get("type") == "text":
        try:
            reduced = json.loads(content[0]["text"])
        except (ValueError, KeyError):
            return []
        if isinstance(reduced, dict) and isinstance(reduced.get("content"), list):
            return reduced["content"]
    return content


def native_manifest(packet, files):
    parts = packet["content"]
    body = json.loads(parts[0]["text"])
    if body.get("saved_state") is None:
        return []
    indexed = []
    for item in body.get("images", []):
        row = parts[item["content_index"]]
        if row.get("type") != "image" or row.get("mimeType") != "image/png":
            raise ValueError("native image role is not bound to the actual MCP image block")
        data = base64.b64decode(row["data"], validate=True)
        proof = png(data)
        require(proof["sha256"] == item["sha256"] and proof["bytes"] == item["bytes"]
                and proof["size"] == [item["width"], item["height"]], "role metadata differs from actual bytes")
        native = item["native_full_render"]
        asset = files[native["sha256"]]
        native_path = Path(asset["path"])
        require(pin(native_path) == asset, "native render pin changed")
        native_image = Image.open(native_path).convert("RGB")
        crop = item["camera"]["crop"]
        expected_size = [native["width"], native["height"]]
        require(list(native_image.size) == expected_size, "big render dimensions changed")
        expected = native_image if crop is None else native_image.crop(crop)
        require(list(expected.size) == proof["size"] and sha256(expected.tobytes()).hexdigest() == proof["decoded_rgb_sha256"],
                "transport PNG resized or altered original RGB")
        indexed.append({"role": item["role"], "state": item["state"], "native": asset, "pixels": proof, "allowed_crop": crop,
                        "evaluated_geom_sha256": item.get("evaluated_geometry_sha256"), "view_set": body["view_set"],
                        "saved_state": body["saved_state"], "product_exposes_path": "path" in item})
    return indexed


def audit_app_media(leaf):
    actual = read(leaf / "RESULT.json")
    artifacts = {value["sha256"]: value for value in actual["private_render_artifacts"]}
    match = {}
    for file in (leaf / "service_wire").glob("*/IN.jsonl"):
        responses = {row["id"]: row for line in file.with_name("OUT.jsonl").read_bytes().splitlines()
                     if "id" in (row := json.loads(line))}
        for line in file.read_bytes().splitlines():
            row = json.loads(line)
            if row.get("method") != "tools/call" or row["params"].get("arguments", {}).get("op") != "view_preview":
                continue
            execution = row["params"]["_meta"]["callId"]
            result = responses.get(row["id"], {}).get("result")
            if result:
                reply = json.loads(result["content"][0]["text"])
                match[execution] = {"returned_roles": native_manifest(result, artifacts),
                                    "provider_trace": pin(file.with_name("OUT.jsonl")), "render_work": reply.get("work"),
                                    "service_error": reply.get("error")}
    visible_image_metadata = []
    typed_model = Counter()
    deliveries = Counter()
    public = []
    tape = leaf / "app_protocol"
    for stamp, row in frames(tape):
        params = row.get("params") or {}
        item = params.get("item") or {}
        if row.get("method") == "item/completed" and item.get("id") in match:
            call = match[item["id"]]
            outer = item["result"].get("content", [])
            inner = embedded(item["result"])
            typed = [value for x in outer if (value := x.get("type")) in {"image", "resource", "resource_link"}]
            deliveries.update(typed)
            visible_image_metadata.append({"clock": stamp, "execution": item["id"],
                                           "outer_content_types": [x["type"] for x in outer],
                                           "types_inside_json_text": [x["type"] for x in inner] if inner is not outer else [],
                                           "app_context": item["appContext"], **call})
        elif row.get("method") == "rawResponseItem/completed" and item.get("type") in {"custom_tool_call_output", "function_call_output"}:
            output = item.get("output")
            if isinstance(output, list):
                for x in output:
                    url = x.get("image_url", "")
                    if x.get("type") == "input_image" and isinstance(url, str) and url.startswith("data:image/png;base64,"):
                        typed_model[sha256(base64.b64decode(url.split(",", 1)[1], validate=True)).hexdigest()] += 1
        elif row.get("method") == "item/completed" and item.get("type") == "agentMessage":
            public.append({"clock": stamp, "phase": item.get("phase"), "text": item.get("text")})
    return {"app_raw": pin(tape / "RX.jsonl"), "app_mcp_completions": visible_image_metadata,
            "top_level_typed_mcp_media": dict(deliveries), "model_typed_input_pngs": dict(typed_model),
            "public_message_blocks": public,
            "user_open_proof": "requires separate normal user-facing open or attachment receipt"}


def verify_direct_pair(root):
    product = []
    for arm in ("A", "B"):
        leaf = root / arm / "photos"
        actual = read(leaf / "RESULT.json")
        binding = read(leaf / "LAUNCH_BINDING.json")
        budget = read(leaf / "BUDGET.json")
        relevant = read(leaf / "RUNTIME_IMAGE_EVIDENCE.json")
        require(actual["status"] == "preflight_transport_read" and actual["models_allowed"] == 0
                and actual["observed_turn_submissions"] == 0, "real App photo preflight missing or inferred")
        tx, _, answers = direct.pairs(leaf / "app_protocol")
        times = {clock["offset"]: clock for clock, _ in frames(leaf / "app_protocol")}
        require(budget["admitted"] == budget["forwarded"] == budget["returned"] == len(actual["calls"]) == 1
                and not any(row.get("method") in {"turn/start", "turn/steer"} for _, row in tx), "preflight did not stay at zero models and one read")
        sources = [direct.audited_source(path.parent, binding["ordinary"]["identity"]["source_sha256"])
                   for path in (leaf / "service_wire").glob("*/IN.jsonl")]
        saved = read(direct.verified(actual["calls"][0]))
        exact = direct.prove_call(saved, tx, answers, times, sources, actual["opened"]["thread_id"], budget)
        files = {row["sha256"]: row for row in actual["private_render_artifacts"]}
        manifest = native_manifest(saved["reply"], files)
        current = [row for row in manifest if row["role"] in ("target_angle_preview", "portrait_preview")]
        require(len(manifest) == 6 and len(current) == 2 and current[0]["pixels"]["size"] == [896, 784]
                and current[1]["pixels"]["size"] == [1440, 1440]
                and current[0]["allowed_crop"] and current[1]["allowed_crop"] is None, "fresh current original pixels did not arrive")
        require(all(row["saved_state"]["preview_sha256"] == "4ff33d440fd49d3987bb9a38663b7a8a1d814d35c31b6c6cf5b327091a53266c"
                    and row["saved_state"]["before_sha256"] == "0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"
                    for row in manifest), "fresh actual images do not use base→balanced")
        product.append({"arm": arm, "custody": stable_native(leaf, actual), "exact_app_receipt": exact,
                        "native_source": pin(leaf / "RESULT.json"), "images": manifest,
                        "native_renders": relevant["work"]["baseline_renders_this_request"] + relevant["work"]["preview_renders_this_request"],
                        "explicit_resource_link_types": [row["type"] for row in saved["reply"]["content"]
                                                         if row["type"] in {"resource", "resource_link", "resourceLink"}],
                        "normal_direct_app_reply_content_types": [row["type"] for row in saved["reply"]["content"]]})
    require([r["pixels"] for r in product[0]["images"]] == [r["pixels"] for r in product[1]["images"]], "A/B actual original image pixels differ")
    write(ROOT / "audit" / "APP_MEDIA_FRESH_PREFLIGHT_001.json", {"status": "pass_ordinary_original_pixels",
          "actual_zero_model_same_angle_A_B": product, "verified_user_end_reply_open": None})


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", type=Path)
    args = parser.parse_args()
    if args.fresh:
        verify_direct_pair(args.fresh)
    else:
        leaf = DIAGNOSTIC / "formal" / "formal_001" / "s02"
        observed = audit_app_media(leaf)
        require(len(observed["app_mcp_completions"]) == 3 and not observed["top_level_typed_mcp_media"]
                and sum(observed["model_typed_input_pngs"].values()) == 6,
                "historical diagnostic ordinary App media behavior differed")
        write(ROOT / "audit" / "APP_MEDIA_HISTORICAL_001.json", observed)
