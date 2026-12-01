"""Audit actual 025 receipt order, native binding and final raw token counters."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import traceback

import run025 as run
import audit024 as previous
from prior025 import last_turn_usage
from scoring023 import phrase_at


def slot(row, spec, destination):
    latest=previous.slot(row,spec,destination)
    leaf=run.checked(row["receipt"]).parent
    record=run.read(leaf/"RESULT.json")
    if not record["turns"]:
        return latest
    turn=run.read(run.checked(record["turns"][0]))
    usage=last_turn_usage(leaf,record,turn)
    latest["settled_usage"]=usage
    before=latest.get("images_first_received_ms",{})
    expanded=dict(before)
    for role,time in before.items():
        if role.endswith("_shared"):
            key=role.removesuffix("_shared")
            for source in ("before","preview"):
                expanded.setdefault(f"{key}_{source}",time)
    latest["shared_views_expanded_for_timing_only"]=expanded
    latest["known_host_metadata"]=run.pin(leaf/"turn_1/HOST_METADATA.json")
    return latest


def audit(rollout,plan,out):
    frozen={r["id"]:r for r in run.read(plan)["formal"]}
    report=run.read(rollout)
    out.mkdir(exist_ok=False)
    result=[]
    for row in report["slots"]:
        detail=None
        if row.get("receipt"):
            try:
                detail=slot(row,frozen[row["id"]],out)
            except (OSError,ValueError,RuntimeError,KeyError,AssertionError):
                detail={"status":"audit_failure","error":traceback.format_exc()}
        result.append({**row,"audit":detail})
    run.put(out/"AUDIT.json",{"schedule":run.pin(plan),"rollout":run.pin(rollout),"slots":result})


def score(current,ratings,output):
    graded={x["id"]:x for x in run.read(ratings)["slots"]}
    results=[]
    totals={"raw":Counter(),"scorer":Counter()}
    for slot in run.read(current)["slots"]:
        note=graded[slot["id"]]
        data=slot.get("audit") or {}
        grade={k:slot[k] for k in ("id","case","arm","status","observed_turn_submissions")}
        if "decision_stream" not in data:
            results.append({**grade,**note})
            continue
        t=phrase_at(data["decision_stream"],note.get("choice_phrase"))
        first=phrase_at(data["decision_stream"],note.get("location_phrase"))
        wrong=phrase_at(data["decision_stream"],note.get("wrong_first_phrase"))
        media=[call for call in data["actual_calls"] if call.get("model_content") is not None]
        view=data["shared_views_expanded_for_timing_only"]
        support={}
        for role in ("front_preview","target_angle_preview","portrait_preview","impact_preview"):
            support[role]=view.get(role)
        measurements=[r["provider_back_ms"] for r in data["product_calls"]
                      if r["op"]=="measure" and r["status"] in {"measured","target_depth_unknown"} and "provider_back_ms" in r]
        support["measurement"]=min(measurements,default=None)
        support["selected_file_picture"]=min((r[0] for r in data.get("actual_delivery",{}).get("matching_model_images",[])),default=None)
        expected=[support[k] for k in note.get("required",[])]
        informed=bool(t is not None and expected and all(x is not None and x<=t for x in expected))
        usage=data["settled_usage"]
        for key in totals:
            if token:=usage.get(key):
                totals[key].update(token["total"])
        results.append({**grade,**note,"choice_seen_ms":t,"first_locating_statement_ms":first,
            "first_grounded_choice_ms":max(t,first) if informed and first is not None else t if informed else None,
            "first_wrong_location_ms":wrong,"support_times_ms":support,
            "first_model_view":media[0]["view_set"] if media else None,
            "first_model_view_ms":media[0]["model_evidence_ms"] if media else None,
            "first_model_view_count":len(media[0]["pictures"]) if media else 0,
            "first_model_view_bytes":media[0]["image_bytes"] if media else 0,
            "all_model_images":sum(len(c["pictures"]) for c in media),"all_model_image_bytes":sum(c["image_bytes"] for c in media),
            "terminal_ms":data["turn_end_ms"],"final_ms":data["final_ms"],"full_window_ms":data["total_ms"],
            "product_calls":len(data["product_calls"]),
            "refused_calls":sum(x.get("error",False) for x in data["product_calls"]),
            "delivery_status":data.get("actual_delivery",{}).get("status"),"settled_usage":usage,
            "process_costs":data.get("process_costs")})
    run.put(output,{"audit":run.pin(current),"ratings":run.pin(ratings),"slots":results,
                    "usage_sums":{k:dict(v) for k,v in totals.items()},
                    "paid_api_calls":0,"cash_billing_observed":False})


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("audit","score"))
    p.add_argument("input",type=Path)
    p.add_argument("plan",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    run.select_tree(run.CANDIDATE_DIR)
    run.service.role_frames=run.publication
    if a.mode=="audit":
        audit(a.input,a.plan,a.out)
    else:
        score(a.input,a.plan,a.out)
