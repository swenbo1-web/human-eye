"""Audit actual selected boxes, model-visible optical refusals, originals and end state."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
from unittest.mock import patch

from app099 import ROOT, CONSUMER, audit, checked, need, pin, put, read


def contains(text, key, expected):
    decoder = json.JSONDecoder()
    for start in re.finditer(r'"' + re.escape(key) + r'"\s*:\s*', text):
        try:
            got, _ = decoder.raw_decode(text, start.end())
        except ValueError:
            continue
        if got == expected:
            return True
    return False


def formal(leaf):
    from natural090 import transport, wire

    app = read(leaf / "RESULT.json")
    merged = read(leaf / "FORMAL_EVIDENCE.json")
    costs = read(leaf / "COSTS.json")
    lane = read(leaf / "OWNED_INPUT.json")["cases"]["holdout"]
    user = read(checked(app["actual_model_user_front"])) if app.get("actual_model_user_front") else {}
    assets = {p["sha256"]: p for p in (*lane["photos"].values(), *user.get("attachments", []))}
    with (patch.object(transport, "ROOT", ROOT), patch.object(wire, "ROOT", ROOT),
          patch.object(wire, "pictures", audit.picture_blocks)):
        calls, images, _ = transport.combined_service(leaf, assets)
    turns = transport.app_basis.legacy.turns(leaf)
    events = transport.app_basis.client_trace(leaf, calls, images, turns)
    cost, = costs["turns"]
    started = cost["posted_ns"]
    actual = []
    for item in calls:
        body, arguments = item["body"], item["arguments"]
        if item["operation"] == "assess_skin_appearance" and "box" in arguments:
            evidence = {key: body[key] for key in ("classification", "reason", "layers") if key in body}
        elif item["operation"] == "preview_skin_colour":
            evidence = {key: body[key] for key in ("status", "reason", "trial_texels",
                        "rendered_fit", "temporary_colour_layer_restored_exactly", "persistent_scene_writes")
                        if key in body}
        else:
            continue
        received = []
        for event in events["model_text"]:
            if event["execution_id"] != item["execution_id"]:
                continue
            equal = [key for key, value in evidence.items() if contains(event["text"], key, value)]
            if equal:
                received.append({"offset": event["rx_offset"], "since_question_ns": event["at_ns"], "fields": equal})
        actual.append({"execution_id": item["execution_id"], "request": arguments,
                       "wire_sent_since_question_ns": (item["wire_sent_ns"] - started
                                                        if item["wire_sent_ns"] is not None else None),
                       "wire_returned_since_question_ns": (item["wire_returned_ns"] - started
                                                            if item["wire_returned_ns"] is not None else None),
                       "evidence": evidence, "actual_model_matching_text": received})
    final = leaf / "turn_1/FINAL.txt"
    need(merged["submitted_prompts"] == 1 and not app.get("submission_audit_failed"), "Actual natural turn count diverged")
    links = merged["openable_links_verified"]
    opened = [row for row in links if row["actual_disclosed_file"] is not None]
    for row in opened:
        checked(row["actual_disclosed_file"])
    return {"native_and_closure": pin(leaf / "RESULT.json"), "model_preserves_whole_native_state":
            merged["native_scene_scope"], "actual_initial_attachments_in_model": user,
            "selections_optics_and_actual_model_text": actual, "true_same_draft_photographs":
            merged["proof_of_received_same_draft_originals"], "opened_user_links": opened,
            "user_link_targets": links, "user_links_correct": len(opened), "user_links_total": len(links),
            "actually_saved_files": merged["actual_saved_files"], "actual_scene_business_count": cost["business_attempts"],
            "visible_final_since_question_ns": cost["final_ns"] - started if cost["final_ns"] else None,
            "end_since_question_ns": cost["terminal_ns"] - started if cost["terminal_ns"] else None,
            "total_private_window_ns": app["wall_ns"], "actual_usage": cost["account_usage_delta"],
            "terminal_text": pin(final) if final.is_file() else None, "was_strict_user_case": lane["strict"],
            "actual_costs_and_closures": pin(leaf / "COSTS.json")}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("leaf", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    need(args.leaf.resolve().is_relative_to(CONSUMER), "Formal evidence escapes run scope")
    target = args.out or args.leaf / "NATURAL_099_SCORE.json"
    need(target.resolve().parent == args.leaf.resolve(), "Rescore must stay with its formal artifacts")
    print(put(target, formal(args.leaf)))
