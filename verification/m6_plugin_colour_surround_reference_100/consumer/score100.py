"""Audit what the two 100 sessions actually received, decided and linked."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from unittest.mock import patch

from app100 import CONSUMER, ROOT, ROLES, VERIFY, audit, checked, need, pin, put, read

sys.path.insert(0, str(VERIFY / "m6_plugin_selected_colour_footprint_099/consumer"))
from score099 import contains


def reported_originals(body):
    diagram = body.get("surround_reference") or {}
    return [*body.get("originals_delivery", {}).get("files", []),
            *diagram.get("originals_delivery", {}).get("files", [])]


def picture_blocks(request, body, raw, assets):
    enriched = {**body, "originals_delivery": {"files": reported_originals(body)}}
    return audit.picture_blocks(request, enriched, raw, assets)


def actual_images(call, events):
    result = []
    for image in call["images"]:
        selected = [frame for frame in events["model_images"] if frame["sha256"] == image["sha256"]
                    and any(match["execution_id"] == call["execution_id"] and
                            match["content_index"] == image["content_index"] for match in frame["match"])]
        when = min(selected, key=lambda row: row["at_ns"]) if selected else None
        result.append({"roles": image.get("roles", []), "sha256": image["sha256"], "bytes": image["bytes"],
                       "same_actual_tool_reply_reached_model": bool(when), "rx_offset": when["rx_offset"] if when else None,
                       "reached_ns": when["at_ns"] if when else None, "file": image.get("file")})
    return result


def formal(leaf):
    from natural090 import transport, wire

    result = read(leaf / "RESULT.json")
    usage = read(leaf / "COSTS.json")
    budget, = usage["turns"]
    posted = budget["posted_ns"]
    lane = read(leaf / "OWNED_INPUT.json")["cases"]["holdout"]
    raw_user = read(checked(result["actual_model_user_front"])) if result.get("actual_model_user_front") else {}
    source = {item["sha256"]: item for item in (*lane["photos"].values(), *raw_user.get("attachments", []))}
    with (patch.object(transport, "ROOT", ROOT), patch.object(wire, "ROOT", ROOT),
          patch.object(wire, "pictures", picture_blocks)):
        tools, imgs, _ = transport.combined_service(leaf, source)
    timeline = transport.app_basis.client_trace(leaf, tools, imgs, transport.app_basis.legacy.turns(leaf))
    calls, links = [], {}
    for tool in tools:
        body = tool["body"]
        for image in reported_originals(body):
            path = Path(image["path"])
            if not path.is_file():
                continue
            current = pin(path)
            need(path.resolve().is_relative_to(leaf) and current["sha256"] == image["sha256"],
                 "Actual tool link points outside its real App artifact or changed")
            links[current["path"]] = current
        evidence = {key: body[key] for key in ("status", "reason", "classification", "layers", "rendered_fit",
                                              "strict_photo_constraint", "strict_binding", "next_requests") if key in body}
        compare = body.get("surround_reference") or {}
        measure = {role: view["regions"] for role, view in compare.get("views", {}).items() if "regions" in view}
        evidence_in_model = []
        for event in timeline["model_text"]:
            if event["execution_id"] != tool["execution_id"]:
                continue
            received = [key for key, item in evidence.items() if contains(event["text"], key, item)]
            matching = [role for role, view in measure.items() if contains(event["text"], "regions", view)]
            surround = bool(compare and contains(event["text"], "surround_reference", compare))
            if received or matching or surround:
                evidence_in_model.append({"offset": event["rx_offset"], "since_prompt_ns": event["at_ns"],
                                          "matched_public_fields": received, "matched_optical_view_regions": matching,
                                          "matched_complete_comparison": surround})
        calls.append({"op": tool["operation"], "actual_arguments": tool["arguments"],
                      "wire_send_ns_from_prompt": tool["wire_sent_ns"] - posted if tool["wire_sent_ns"] is not None else None,
                      "wire_receive_ns_from_prompt": tool["wire_returned_ns"] - posted if tool["wire_returned_ns"] is not None else None,
                      "status": tool["status"], "error": tool["is_error"], "evidence": evidence,
                      "reported_optical_regions": measure, "actual_model_text_evidence": evidence_in_model,
                      "picture_blocks": actual_images(tool, timeline)})
    saved = [pin(item) for item in sorted((leaf / "delivery").glob("*.blend"))]
    final = leaf / "turn_1/FINAL.txt"
    exact_literal_links = audit.open_final(final, [*links.values(), *source.values(), *saved])
    return {"actual_app": pin(leaf / "RESULT.json"), "wall_ns": result["wall_ns"],
            "exact_actual_initial_model_photos": raw_user, "actual_posted_questions": result["count_actual_turns"],
            "associated_scoped_scene_business": budget["business_attempts"], "native_proofs_at_exit": {
                "geometry_and_normals_same": result.get("native_before") == result.get("native_after"),
                "texture_intact": result.get("texture_before") == result.get("texture_after"),
                "closed_under_real_ownership": audit.legacy.actual_liveness(leaf, result)},
            "calls": calls, "strict_user_case": lane["strict"], "draft_review_picture_roles": sorted(ROLES),
            "actual_editable_files": saved, "exact_user_links": exact_literal_links,
            "final_reply": pin(final) if final.is_file() else None,
            "first_final_since_prompt_ns": budget["final_ns"] - posted if budget["final_ns"] else None,
            "turn_end_since_prompt_ns": budget["terminal_ns"] - posted if budget["terminal_ns"] else None,
            "account_usage": budget["account_usage_delta"], "actual_costs": pin(leaf / "COSTS.json")}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("leaf", type=Path)
    args = cli.parse_args()
    need(args.leaf.resolve().is_relative_to(CONSUMER), "Actual model audit escapes 100 scope")
    print(put(args.leaf / "NATURAL_100_SCORE.json", formal(args.leaf)))
