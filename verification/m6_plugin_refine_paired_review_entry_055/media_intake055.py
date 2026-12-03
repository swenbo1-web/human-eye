"""Locate actual per-image model intake, even after the scene's exec group."""
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from freeze055 import ROOT, ORDER, pin, read, write
from audit054_blind import frames, require
from formal055 import visible


ROLES = {"target_angle_preview", "portrait_preview"}


def scan(leaf):
    path = ROOT / "audit" / f"{leaf.name.upper()}_ASSOCIATED_001.json"
    scored = read(path)
    posted, _, _ = visible(leaf)
    media = scored["actual_media"]
    matched = defaultdict(list)
    call_ids = {row["exec"]: row["ledger"]["sequence"] for row in scored["actual_attempts"]["relay_frames"]}
    replied = {row["packet"]["sequence"]: row for row in scored["actual_calls"]}
    for call in media["app_mcp_completions"]:
        sequence = call_ids[call["execution"]]
        view = replied[sequence]
        for info in call["returned_roles"]:
            matched[info["pixels"]["sha256"]].append({"role": info["role"], "rendered_bytes": info["pixels"]["bytes"],
                                                          "scene_sequence": sequence, "scene_exec_id": call["execution"],
                                                          "view_issued_in_model_call_id": view["origin"]["model_call_id"],
                                                          "wire_returned_ns": view["packet"]["wire_returned_ns"],
                                                          "native_full_render": info["native"], "image_size": info["pixels"]["size"]})
    typed, public = [], []
    widths = {}
    for clock, event in frames(leaf / "app_protocol"):
        params = event.get("params") or {}
        item = params.get("item") or {}
        if event.get("method") == "item/completed" and item.get("type") == "agentMessage":
            public.append({"clock": clock, "phase": item.get("phase"), "contains_markdown_or_data_image": any(x in item.get("text", "")
                          for x in ("![", "data:image/", ".png)", "sandbox:/", "file://")),
                           "additional_fields": sorted(k for k in item if k not in {"id", "phase", "text", "type"})})
        output = item.get("output")
        if (event.get("method") != "rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output", "function_call_output"}
                or not isinstance(output, list)):
            continue
        for index, part in enumerate(output):
            link = part.get("image_url") or ""
            if part.get("type") != "input_image" or not isinstance(link, str) or not link.startswith("data:image/png;base64,"):
                continue
            data = b64decode(link.split(",", 1)[1], validate=True)
            key = sha256(data).hexdigest()
            choices = [match for match in matched[key] if match["wire_returned_ns"] <= clock["at_ns"]]
            direct = [match for match in choices if match["view_issued_in_model_call_id"] == item["call_id"]]
            accepted = direct or choices
            for role in {match["role"] for match in accepted} & ROLES:
                widths.setdefault(role, (clock["at_ns"] - posted)/1.e6)
            typed.append({"actual_model_intake_frame": clock, "model_input_content_ordinal": index, "model_input_call_id": item["call_id"],
                          "png_sha256": key, "bytes": len(data), "direct_view_exec_match": bool(direct), "matching_earlier_native_sources": accepted})
    require(len(typed) == sum(media["model_typed_input_pngs"].values()), "model image denominator changed between receipt audits")
    delivered = [] if not media["top_level_typed_mcp_media"] else media["top_level_typed_mcp_media"]
    return {"formal_score": pin(path), "actual_slots_app_raw": media["app_raw"], "typed_model_input_images": typed,
            "first_matching_current_photo_model_input_ms": widths,
            "complete_current_photo_model_input_ms": max(widths.values()) if set(widths) == ROLES else None,
            "top_level_mcp_user_typed_media": delivered, "actual_public_agent_message_evidence": public,
            "verified_original_user_delivery": bool(scored["sufficient_originals_opened"])}


if __name__ == "__main__":
    case = ROOT / "formal" / "formal_001"
    write(ROOT / "audit" / "MODEL_MEDIA_BY_REAL_FRAME_001.json", {name: scan(case / name) for name, _, _ in ORDER})
