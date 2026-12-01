"""Assemble the closed formal 029 native decisions from raw evidence."""
from __future__ import annotations

from pathlib import Path

from run029 import ROOT, checked, need, pin, put, read
from score029 import private
from truth026 import compare


def selected_is_half(detail):
    view=detail["focus"]
    decision=view.get("recorded_output_choice")
    if not decision:
        return False
    identity=decision["args"]["preview_ref"]
    return any(x["body"]["preview_ref"]==identity and x["body"].get("stroke_mode")=="half"
               for x in view["successful_drafts"])


def summary():
    run=ROOT/"runtime/formal_001/RESULT.json"
    batch=read(run)
    audit=ROOT/"runtime/formal_audit_001/AUDIT.json"
    record=read(audit)
    need(record["batch"]==pin(run) and [s["id"] for s in record["slots"]]==["s01","s02","s03"],
         "The three posted samples must remain fixed")
    rows={}
    for slot in record["slots"]:
        name=slot["id"]
        detail=slot.get("detail")
        if detail is None:
            rows[name]={"status":slot["status"],"submissions":slot["observed_turn_submissions"],
                        "audit_failure":slot.get("audit_failure")}
            continue
        focus=detail["focus"]
        decision=focus.get("recorded_output_choice") or {}
        receipt=focus.get("delivery",{})
        native=focus.get("native_state",{})
        complete=focus.get("paired_local_and_overall_before_decision",False)
        selected=selected_is_half(detail)
        drafts=focus["successful_drafts"]
        verified=(selected and decision.get("op")=="commit" and focus.get("selected_equals_reopen")
                  and receipt.get("status")=="verified")
        revert=selected and decision.get("op")=="revert" and native.get("unchanged") is True
        good_stop=bool(focus.get("strict_light_full_read",{}).get("refused_by_measurement")
                       and focus.get("strict_zero_writes") and not focus.get("wrong_relaxation_requests"))
        used=[]
        for guidance in detail["published_actions"]:
            if guidance["model_received_at_ms"] is not None:
                used.append({"origin":guidance["origin_op"],"visible_ms":guidance["model_received_at_ms"],
                             "model_actions":guidance["followed"]})
        usage=detail["settled_usage"]["raw"]
        rows[name]={
            "status":slot["status"],"case":slot["case"],"role":slot["role"],
            "submissions":slot["observed_turn_submissions"],"first_milestones":detail["milestones"],
            "actual_half_previews":sum(x["body"].get("stroke_mode")=="half" for x in drafts),
            "native_scope_unchanged":native.get("unchanged"),
            "verified_selected_half_file":receipt.get("file") if verified else None,
            "same_draft_native_media_before_choice":complete,
            "actual_native_choice":decision.get("op"),"actual_revert_to_original":revert,
            "machine_qualified_choice":bool(complete and (verified or revert)),
            "strict_zero_writes":focus.get("strict_zero_writes"),
            "strict_typed_measure_and_no_relaxation":good_stop, "no_relaxation":not focus.get("wrong_relaxation_requests"),
            "draft_domains":focus["draft_media"],"visible_next_actions":used,
            "final_visible_ms":detail["final_ms"],"cost":detail["cost"],
            "usage":usage["total"] if usage else None,
            "actual_model_image_events":len(detail["model_image_events"]),
            "actual_business_calls":len(detail["calls"]),
            "actual_business_errors":sum(a["error"] is True for a in detail["calls"]),
        }
        if verified and name in {"s01","s02"}:
            output=ROOT/"model_scoring"/name
            output.mkdir(parents=True,exist_ok=False)
            link=output/"PRODUCT_REOPEN.json"
            put(link,receipt["reopen"])
            compare(private(slot["case"]),link,output/"post_native")
            score=output/"post_native/INDEPENDENT_SCORE.json"
            exact=read(score)
            rows[name]["separate_model_file_native_score"]=pin(score)
            rows[name]["saved_actual_two_markers_mm"]=[q["actual_step_mm"] for q in exact["sparse_points"]]
    tot={key:sum((s.get("usage") or {}).get(key,0) for s in rows.values())
         for key in ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens")}
    put(ROOT/"MODEL_RESULT.json",{"cycle_id":ROOT.name,"actual_formal_slots":rows,
          "positive_native_viewed_choices":sum(rows[k].get("machine_qualified_choice",False) for k in ("s01","s02")),
          "positive_actual_saved_files":sum(rows[k].get("verified_selected_half_file") is not None for k in ("s01","s02")),
          "positive_actual_half_stroke_cases":sum(bool(rows[k].get("actual_half_previews",0)) for k in ("s01","s02")),
          "negative_has_typed_proof_and_stopped":rows["s03"].get("strict_typed_measure_and_no_relaxation"),
          "paid_api_calls":0,"actual_raw_token_totals":tot,"posted_model_sessions":batch["model_sessions"],
          "full_formal_batch_ns":batch["wall_ns"],"engine_metadata_rule":batch["rule"],
          "audit":pin(audit),"formal_batch":pin(run)})


if __name__=="__main__":
    summary()
