"""Bind both actual model views, the algorithm and current state to one trial."""
from __future__ import annotations

import argparse
from pathlib import Path

import run032 as run

read,put,pin,need,checked=run.read,run.put,run.pin,run.need,run.checked
ROOT=run.ROOT


def details(audit):
    task=read(audit)
    receipt=checked(task["slot"])
    evidence=read(receipt)
    leaf=receipt.parent
    if task["status"]!="pass":
        return None,leaf,evidence
    return task["details"],leaf,evidence


def visual_media(detail, ref):
    rows=[item for item in detail["actual_calls"] if item.get("view_set")=="complete"
          and item.get("model_evidence_ms") is not None and item["arguments"]["preview_ref"]==ref]
    if not rows:
        return None
    first=min(rows,key=lambda r:r["model_evidence_ms"])
    return {"ms":first["model_evidence_ms"],"item":first["item"],
            "pictures":{role:pin(checked(image["file"])) for role,image in first["pictures"].items()}}


def timings(detail, leaf, evidence):
    return {"observed_turn_submissions":evidence["observed_turn_submissions"],
            "final_ms":detail["final_ms"],"business_calls":len(detail["calls"]),
            "argument_errors":[call for call in detail["calls"] if call["error"]],
            "cost":detail["cost"],"usage":detail["settled_usage"],
            "actual_reclaimed_host":evidence["gui_close"],
            "final_text":pin(leaf/"turn_1/FINAL.txt") if (leaf/"turn_1/FINAL.txt").is_file() else None}


def editor_event(audit):
    data,leaf,capture=details(audit)
    if data is None:
        return {"status":"no_audited_turn","record":pin(audit),
                "observed_turn_submissions":capture["observed_turn_submissions"]}
    trial=data.get("actual_trial")
    state=read(leaf/"NATIVE_STATE_PROOF.json")
    delivery=read(leaf/"ACTUAL_DELIVERY.json")
    if not trial:
        return {**timings(data,leaf,capture),"status":"no_trial","current_native_state":pin(leaf/"NATIVE_STATE_PROOF.json")}
    original=read(leaf/"REGISTERED_SELECTED.json")["selected"]["preview"]
    native=trial["transition_detection"]
    given=next(item for item in data["actual_calls"] if item["arguments"].get("op")=="preview_transition"
               and item["arguments"]["preview_ref"]==original["preview_ref"])
    need(given["server_exact"] and native["binding"]["evaluated_geometry_sha256"]==trial["evaluated_geometry_sha256"]
         and native["binding"]["selected_geometry_sha256"]==original["evaluated_geometry_sha256"]
         and native["image_evidence_status"]=="draft_images_not_yet_captured" and native["writes"]==0,
         "First editor tool did not receive the independently derived actual trial result")
    photo=visual_media(data,trial["preview_ref"])
    actions=[item for item in data["calls"] if item["args"].get("preview_ref")==trial["preview_ref"] and
             (item["op"],item["status"]) in {("revert","reverted"),("commit","saved")}]
    selected=actions[0] if actions else None
    view_ready=bool(photo and selected and photo["ms"]<selected["send_ms"])
    restored=None
    if selected and selected["op"]=="revert":
        restored=(selected["body"]["restored_selected_preview_ref"]==original["preview_ref"] and
                  selected["body"]["shape_key_coordinate_sha256"]==original["shape_key_coordinate_sha256"] and
                  selected["body"]["evaluated_geometry_sha256"]==original["evaluated_geometry_sha256"] and
                  state["unchanged"] and not state["deliveries"] and delivery["status"]=="no_saved_draft")
    return {**timings(data,leaf,capture),"status":"trial_read","record":pin(audit),
            "algorithm_disclosed_to_app_ms":given["received_ms"],"algorithm":native,
            "same_trial_media":photo,"actual_choice":selected,"all_required_views_before_choice":view_ready,
            "exact_previous_medium_restoration":restored,"delivery_status":delivery["status"],
            "delivery":delivery.get("file"),"current_native_state":pin(leaf/"NATIVE_STATE_PROOF.json")}


def review_event(audit, editor):
    data,leaf,capture=details(audit)
    if data is None:
        return {"status":"no_audited_turn","record":pin(audit),
                "observed_turn_submissions":capture["observed_turn_submissions"]}
    context=read(leaf/"REGISTERED_SELECTED.json")
    comparison=[item for item in data["calls"] if item["op"]=="review" and
                item["body"].get("transition_detection") is not None]
    photos=visual_media(data,"current")
    detection=comparison[0]["body"]["transition_detection"] if comparison else None
    expected=editor["algorithm"]
    native=read(leaf/"NATIVE_STATE_PROOF.json")
    same=bool(detection and photos and editor["same_trial_media"] and native["unchanged"] and not native["deliveries"] and
              detection["binding"]["historical_trial"]=={**context["selected"]["history"],"is_current_live_draft":False}
              and detection["binding"]["evaluated_geometry_sha256"]==expected["binding"]["evaluated_geometry_sha256"]
              and detection["binding"]["selected_geometry_sha256"]==expected["binding"]["selected_geometry_sha256"]
              and detection["source"]==expected["source"] and detection["reference"]==expected["reference"]
              and detection["center"]==expected["center"] and detection["writes"]==0 and
              {role:item["sha256"] for role,item in photos["pictures"].items()}==
              {role:item["sha256"] for role,item in editor["same_trial_media"]["pictures"].items()})
    return {**timings(data,leaf,capture),"status":"same_trial_read" if same else "incomplete_same_trial_read",
            "record":pin(audit),"same_trial_media":photos,"detection":detection,
            "algorithm_back_ms":comparison[0]["back_ms"] if comparison else None,
            "read_only_zero_writes":(native["unchanged"] and not native["deliveries"]),
            "current_native_state":pin(leaf/"NATIVE_STATE_PROOF.json")}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("editor",type=Path)
    cli.add_argument("--reviewer",type=Path)
    args=cli.parse_args()
    editor=editor_event(args.editor)
    reviewer=review_event(args.reviewer,editor) if args.reviewer else {"status":"unrun","observed_turn_submissions":0}
    put(ROOT/"MODEL_RESULT.json",{"editor":editor,"reviewer":reviewer,
        "actual_model_sessions":sum(entry["observed_turn_submissions"]==1 for entry in (editor,reviewer)),
        "same_trial_two_model_opinions_proven":reviewer["status"]=="same_trial_read",
        "no_added_metered_api":True})
