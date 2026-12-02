"""Summarize the actual model choices and the evidence visible before each."""
from run030 import CASES, ROOT, checked, need, pin, put, read

BATCH = ROOT/"runtime/formal_001/RESULT.json"
AUDIT = ROOT/"runtime/formal_audit_001/AUDIT.json"
NATIVE = ROOT/"scoring/model_selected_001/READBACK.json"
ENGINEERING = ROOT/"ENGINEERING_RESULT_002.json"


def summary(name, slot, native, engineering):
    detail = slot["detail"]
    draft, = detail["focus"]["examined_drafts"]
    choice = draft["first_explicit_decision"]
    confirm = [a for a in detail["calls"] if a["op"]=="verify_delivery" and a["status"]=="verified"]
    need(choice["op"]=="commit" and len(confirm)==1 and
         native["status"]=="same_scored_geometry" and detail["settled_usage"]["matches"],
         "Model choice, accounted usage or source identity could not be verified")
    actual={}
    for view in detail["actual_calls"]:
        if view.get("model_evidence_ms") is None:
            continue
        for role, image in view["pictures"].items():
            if image["preview_ref"] != draft["preview_ref"]:
                continue
            expected = engineering["views"][view["view_set"]][role]
            got = pin(checked(image["file"]))
            need(got["sha256"]==expected["sha256"], "The model received different candidate pixels")
            actual[role]={"file":got,"model_received_ms":view["model_evidence_ms"]}
    good = [a for a in detail["calls"] if a["op"]=="measure_periphery" and a["status"]=="measured"]
    source = checked(slot["receipt"]).parent
    return {"final":pin(source/"turn_1/FINAL.txt"),"first_successful_measure_ms":good[0]["back_ms"],
            "final_ms":detail["final_ms"],"turn_end_ms":detail["turn_end_ms"],
            "model_selected_at_ms":choice["send_ms"],"model_verified_at_ms":confirm[0]["back_ms"],
            "model_received_preview":actual,"complete_required_media_before_choice":draft["saw_required_views_before_decision"],
            "required_media_ms":draft["complete_model_media_ms"],
            "independent_artifact":native["delivery"],"cold_geometry_status":native["status"],
            "business_calls":len(detail["calls"]),
            "argument_errors_before_first_measure":[a for a in detail["calls"] if a["error"]
                                                     and a["send_ms"]<good[0]["send_ms"]],
            "cost":detail["cost"],"settled_usage":detail["settled_usage"]["raw"],
            "visual_and_wording_review":{
                "face":{"source_localization":"Reports a small same-angle peripheral change, admits low contrast.",
                        "center":"Reported 1.761 mm.",
                        "errors":["Conflicting wording about changes outside the old brush footprint.",
                                  "Zeroing the saved key restores the unedited input. The accepted medium is a separate file."]},
                "richie":{"source_localization":"Reports a slight outer under-eye/cheek transition change. "
                                             "Ordinary oblique showed 1.86 px; model did not request optical closeup.",
                          "center":"Says it remains locked, but does not report the 0.576 mm center residual.",
                          "errors":["Reported unaided judgment at a sampling-limited location with no optical near view."]}
            }[name]}


if __name__=="__main__":
    batch, audit, native, first = (read(path) for path in (BATCH,AUDIT,NATIVE,ENGINEERING))
    need(batch["model_sessions"]==len(CASES) and batch["unknown_submissions"]==0 and not batch["custody_unknown"],
         "Formal denominator or custody was unresolved")
    outcomes={row["case"]:summary(row["case"],row,native["per_case"][row["case"]],first["cases"][row["case"]])
              for row in audit["slots"]}
    put(ROOT/"MODEL_RESULT.json",{"batch":pin(BATCH),"audit":pin(AUDIT),"native":pin(NATIVE),
        "per_case":outcomes,"sessions":batch["model_sessions"],"whole_batch_wall_ns":batch["wall_ns"],
        "independently_reopened_model_deliveries":sum(r["cold_geometry_status"]=="same_scored_geometry"
                                                     for r in outcomes.values()),
        "complete_media_before_selection":sum(r["complete_required_media_before_choice"] for r in outcomes.values()),
        "paid_api_calls":batch["paid_api_calls"]})
