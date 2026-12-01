"""Cross-check formal paired outcomes from the posted prompts and exact native wire."""
from __future__ import annotations

from run028 import ROOT, checked, need, pin, put, read


def summarize():
    root=ROOT/"runtime/formal_001"
    audit=ROOT/"runtime/formal_audit_001/AUDIT.json"
    result=read(root/"RESULT.json")
    evidence=read(audit)
    need(evidence["batch"]==pin(root/"RESULT.json"),"Audit vs batch changed")
    cases={}
    prompts={}
    for slot in evidence["slots"]:
        key=slot["id"]
        if "detail" not in slot:
            cases[key]={"status":slot["status"],"why":slot.get("audit_failure"),"used":slot["observed_turn_submissions"]}
            continue
        leaf=checked(slot["receipt"]).parent
        prompt=read(leaf/"turn_1/PROMPT.json")
        prompts[key]={k:prompt[k] for k in ("input","model","effort")}
        detail=slot["detail"]
        action=detail["focus"]
        calls=detail["calls"]
        options=[c for c in calls if c["body"].get("strength_feasibility")]
        complete=action.get("paired_local_and_overall_before_decision",False)
        delivery=action.get("delivery",{})
        verified=bool(action.get("selected_equals_reopen")) and delivery.get("status")=="verified"
        selected=action.get("recorded_output_choice") or {}
        before=action["native_state"]
        affirmative=complete and (verified or (selected.get("op")=="revert" and before["unchanged"]))
        required_stop=(slot["role"]=="stop" and action.get("preservation_witnessed") is True)
        summaries=[]
        for entry in options:
            native=entry["body"]["strength_feasibility"]
            summaries.append({"at_ms":entry["back_ms"],"authorized":native["authorized_strengths"],
                              "requested":native["requested_strengths"],"considered":native["considered_strengths"],
                              "options":native["options"],"solver_calls":native["solver_calls"],
                              "wall_ns":native["wall_ns"],"body_bytes":native["response_bytes"]})
        hints=[x for x in detail["published_actions"] if x["model_received_at_ms"] is not None]
        actions=[{"origin":h["origin_op"],"model_received_at_ms":h["model_received_at_ms"],
                  "actions":list(h["actions"]),"followed":h["followed"]} for h in hints]
        last_usage=detail["settled_usage"]["raw"]
        cases[key]={"status":slot["status"],"arm":slot["arm"],"case":slot["case"],"role":slot["role"],
                    "used":slot["observed_turn_submissions"],"first_milestones":detail["milestones"],
                    "actual_business_calls":len(calls),"tool_errors":sum(c["error"] is True for c in calls),
                    "verified_saved":verified,"verified_delivery":delivery.get("file") if verified else None,
                    "selected_viewed_draft":affirmative,"native_unchanged":before["unchanged"],
                    "real_missing_target_and_stop":required_stop,"actual_strengths":summaries,
                    "action_adoption":actions,"model_images":len(detail["model_image_events"]),
                    "paired_same_draft":complete,"terminal_final_ms":detail["final_ms"],"cost":detail["cost"],
                    "final_answer":pin(leaf/"turn_1/FINAL.txt") if (leaf/"turn_1/FINAL.txt").is_file() else None,
                    "actual_last_usage":last_usage["total"] if last_usage else None}
    matches={f"{a}:{b}":prompts.get(a)==prompts.get(b) and a in prompts and b in prompts
             for a,b in (("s01","s02"),("s03","s04"))}
    if set(prompts)=={"s01","s02","s03","s04","s05"}:
        need(all(matches.values()),"Both actual A/B question templates differ")
    pos=[cases[k] for k in ("s02","s03")]
    counts={"b_positive_viewed_choice":sum(case.get("selected_viewed_draft",False) for case in pos),
            "b_positive_verified_saved":sum(case.get("verified_saved",False) for case in pos),
            "b_missing_target_probe_and_stop":cases["s05"].get("real_missing_target_and_stop",False)}
    totals={k:sum((slot.get("actual_last_usage") or {}).get(k,0) for slot in cases.values()) for k in
            ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens")}
    put(ROOT/"MODEL_RESULT.json",{"cycle_id":ROOT.name,"formal_result":pin(root/"RESULT.json"),"audit":pin(audit),
         "actual_same_question_pairs":matches,"slots":cases,"metrics":counts,
         "actual_last_usage_total":totals,"whole_batch_ns":result["wall_ns"],
         "formal_submitted":result["model_sessions"],"paid_api_calls":0,"cash_billing_observed":False})


if __name__=="__main__":
    summarize()
