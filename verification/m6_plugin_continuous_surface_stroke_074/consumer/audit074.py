"""Independently identify which live decision pictures reached the model."""
from argparse import ArgumentParser
from pathlib import Path
import re
from urllib.parse import unquote

from app074 import DECISION, TOOL, need, pin, previous, put, read


def final_links(reply):
    pattern = r"\[[^\]\n]+\]\(<?([^)>\r\n]+)>?\)"
    return {unquote(path.strip()).replace("\\","/").casefold() for path in re.findall(pattern,reply)}


def score(leaf):
    result = read(leaf/"RESULT.json")
    timing = read(leaf/"turn_1/TURN.json")
    final = leaf/"turn_1/FINAL.txt"
    ledger = read(leaf/"PHASE_AND_BUDGET.json")
    operator_ids = {row["sequence"] for row in ledger["operator"]}
    formal_wire = [row for row in ledger["all"] if row["sequence"] not in operator_ids]
    custody = read(leaf/"OWNER_EXIT.json")
    observations = previous.model_receipts(leaf)
    candidate = []
    requests = []
    starts = observations["model_tool_starts"]
    start = timing["posted_ns"]
    for query, receipt, _ in previous.exchanges(leaf):
        if query["name"] == TOOL and isinstance(receipt,dict):
            op=query["arguments"]["op"]
            requests.append({"op":op,"status":receipt.get("status"),"preview_ref":receipt.get("preview_ref"),
                             "decision":receipt.get("decision_evidence"),"render":receipt.get("render_process")})
            if receipt.get("status") == "previewed":
                candidate.append(receipt)
    need(len(candidate)<=1 and result["count_actual_turns"]==1, "Additional model slot or native trial")
    ref = candidate[0]["preview_ref"] if candidate else None
    earliest_image = {}
    for row in observations["model_origins"]:
        for proven in row["matching_native"]:
            if ref and proven["preview_ref"]==ref and proven["role"] in DECISION:
                earliest_image.setdefault(proven["role"], {"at_ns":row["at_ns"],"sha256":row["sha256"],
                                                           "size":list(row["size"]),"path":proven["path"]})
    earliest = {role:row["at_ns"]-start for role,row in earliest_image.items()}
    required = ("closeup_before","closeup_preview","portrait_preview")
    verified = result.get("model_selection_reopen",{})
    model_link = verified.get("saved_file")
    saved_path = verified.get("save_receipt",{}).get("path")
    can_read_final = final.is_file()
    final_urls = final_links(final.read_text(encoding="utf8")) if can_read_final else set()
    reply_file_url = Path(saved_path).resolve().as_posix().casefold() if saved_path else None
    restorable = verified.get("verified") is True
    hosted_file = bool(restorable and model_link and reply_file_url in final_urls
                       and pin(Path(saved_path))["sha256"]==model_link["sha256"])
    final_current = [entry for entry in observations["final_originals_reopened"]
                     if entry["preview_ref"]==ref and entry["role"].endswith("_preview")]
    measured = observations["model_full_matching_text"]
    verified_seen = next((row["at_ns"]-start for row in measured
                          if row["op"]=="verify_delivery" and row["status"]=="verified"),None)
    return {"raw_result":pin(leaf/"RESULT.json"),"natural_turn":pin(leaf/"turn_1/TURN.json"),
            "final":pin(final) if can_read_final else None,
            "actual_service_requests":requests,"model_visible_image_blocks":observations["model_origins"],
            "actual_review_preview":ref,"actual_native_preview":candidate[0] if candidate else None,
            "same_preview_actual_model_png":earliest_image,"first_model_png_by_role_ns":earliest,
            "all_required_vision_at_ns":max(earliest[role] for role in required) if all(role in earliest for role in required) else None,
            "first_model_service_call_at_ns":min(row["at_ns"] for row in starts)-start if starts else None,
            "verified_model_choice":restorable,"model_issued_native_revert":result.get("model_explicit_revert"),
            "model_received_verification_at_ns":verified_seen,
            "operator_retired_unselected_trial":result.get("unselected_model_trial_withdrawn_by_operator",False),
            "verified_file_link_in_model_reply":hosted_file,"current_original_links_from_model_reply":final_current,
            "purpose_and_protection_textually_judged_separately":True,
            "total_wall_ns":result["wall_ns"],"model_final_wall_ns":timing["final_ns"]-start if timing.get("final_ns") else None,
            "successful_real_service_over_wire":sum(row["wire_returned_ns"] is not None for row in formal_wire),
            "transport_stage_sum_ns":sum(row["wire_returned_ns"]-row["wire_sent_ns"] for row in formal_wire
                                         if row["wire_returned_ns"] is not None),
            "denials":[row["reason"] for row in formal_wire if not row["admitted"]],
            "token_usage":observations["usage"],"blender_exit":{key:custody[key] for key in
                ("exit_code","process_reaped","released_port","source_unchanged","owned_copy_unchanged")}}


def geometry_parity(leaf, preflight):
    frozen = read(preflight)["preflight"]["verification"]
    observed = read(leaf/"RESULT.json")["model_selection_reopen"]
    require_match = ("evaluated_geometry_sha256","shape_key_coordinate_sha256","evaluated_positions_sha256",
                     "base_geometry_sha256_from_zero_weight","restored_geometry_sha256")
    prior, actual = (row["verification"]["readback"] for row in (frozen,observed))
    need(frozen["verified"] and observed["verified"] and all(prior[key]==actual[key] for key in require_match),
         "Reopened natural model geometry differs from the engineering-selected original")
    return {"preflight":pin(preflight),"model":pin(leaf/"RESULT.json"),
            "exact_geometry_sha":{key:actual[key] for key in require_match},
            "model_file":pin(observed["save_receipt"]["path"])}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("slot",type=Path)
    cli.add_argument("--geometry-parity",type=Path)
    args=cli.parse_args()
    if args.geometry_parity:
        print(put(args.slot/"ENGINEERING_PARITY.json",geometry_parity(args.slot,args.geometry_parity)))
    else:
        print(put(args.slot/"INDEPENDENT_VISION_AND_DELIVERY.json",score(args.slot)))
