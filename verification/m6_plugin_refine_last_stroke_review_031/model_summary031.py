"""Summarize first sufficient model media, selection, and verified delivery."""
from __future__ import annotations

import argparse
from pathlib import Path

import run031 as run

ROOT=run.ROOT
need, pin, put, read, checked=run.need, run.pin, run.put, run.read, run.checked


def summarize(slot, visual_summary):
    name=slot["case"]
    replay={"case":name,"status":slot["status"],"observed_turns":slot["observed_turn_submissions"]}
    if "detail" not in slot:
        return {**replay,"audit_failure":slot.get("audit_failure"),"receipt":slot.get("receipt")}
    detail=slot["detail"]
    leaf=checked(slot["receipt"]).parent
    calls=detail["calls"]
    first=[c for c in calls if c["op"]=="measure_periphery" and not c["error"] and c["status"]=="measured"]
    verify=[c for c in calls if c["op"]=="verify_delivery" and not c["error"] and c["status"]=="verified"]
    holds=[c for c in calls if c["op"]=="commit" and c["status"]=="awaiting_visual_review"]
    now=detail["focus"]["examined_drafts"]
    saved=[x for x in now if (x.get("first_explicit_decision") or {}).get("op")=="commit"]
    chosen=[x for x in now if x.get("first_explicit_decision")]
    actual=read(checked(slot["delivery"])) if slot.get("delivery") else {}
    state=actual.get("reopen",{}).get("verification",{}).get("readback",{}).get("last_stroke")
    grade=read(ROOT/"scoring"/name/"GRADE.json")
    cold=visual_summary.get(name)
    verified_saved=bool(state and actual["status"]=="verified" and
                        state["geometry_by_weight"]==grade["geometry_by_weight"])
    full_media=bool(chosen and all(x["saw_required_views_before_decision"] for x in chosen))
    reverted=any(x["first_explicit_decision"]["op"]=="revert" and
                 x["first_explicit_decision"]["body"].get("selected_draft_restored_exactly") is True
                 for x in chosen)
    return {**replay,"delivery":actual.get("file"),"verified_three_states":verified_saved,
            "saved_exactly_after_sufficient_model_media":bool(saved and full_media and verified_saved),
            "explicit_choice_after_required_media":full_media,
            "reverted_to_confirmed_medium":reverted,
            "independent_selected_artifact_visual":cold,
            "missing_image_save_holds":holds,"trial_evidence":now,
            "first_successful_regional_measure_ms":first[0]["back_ms"] if first else None,
            "first_successful_verify_ms":verify[0]["back_ms"] if verify else None,
            "final_ms":detail["final_ms"],"turn_end_ms":detail["turn_end_ms"],"business_calls":len(calls),
            "call_errors":[row for row in calls if row["error"]],"cost":detail["cost"],
            "settled_usage":detail["settled_usage"],"receipt":slot["receipt"],
            "final_text":pin(leaf/"turn_1/FINAL.txt") if (leaf/"turn_1/FINAL.txt").is_file() else None}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("audit",type=Path)
    parser.add_argument("--saved-view",metavar="CASE=RESULT.json",action="append",default=[])
    args=parser.parse_args()
    visuals={}
    for option in args.saved_view:
        name,split,path=option.partition("=")
        need(split and name not in visuals and name in run.CASES and path,"Invalid native picture result")
        visuals[name]=pin(Path(path))
    batch,audit=read(args.batch),read(args.audit)
    need(audit["batch"]==pin(args.batch),"Chosen draft audit is from another formal run")
    rows={slot["case"]:summarize(slot,visuals) for slot in audit["slots"]}
    put(ROOT/"MODEL_RESULT.json",{"batch":pin(args.batch),"audit":pin(args.audit),"slots":rows,
        "model_sessions":batch["model_sessions"],"unknown_submissions":batch["unknown_submissions"],
        "custody_unknown":batch["custody_unknown"],"wall_ns":batch["wall_ns"],
        "paid_api_calls":batch["paid_api_calls"],
        "verified_saved_three_states":sum(r.get("verified_three_states",False) for r in rows.values()),
        "choices_after_required_model_media":sum(r.get("explicit_choice_after_required_media",False)
                                                  for r in rows.values()),
        "reverted_to_confirmed_medium":sum(r.get("reverted_to_confirmed_medium",False) for r in rows.values()),
        "saved_after_required_model_media":sum(r.get("saved_exactly_after_sufficient_model_media",False)
                                               for r in rows.values())})
