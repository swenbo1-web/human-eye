"""Reuse the streaming clock and blind export, with this batch's six-case denominator."""
from __future__ import annotations

import argparse
from statistics import median
from time import sleep

from run019 import RUNTIME,check,need,pin,read,save
import blind018 as blind
import score018 as scoring
import trace018 as trace

FORMAL=RUNTIME/"formal_001"
BLIND=RUNTIME/"blind_review"
KEYS=RUNTIME/"blind_mapping"
READERS=RUNTIME/"blind_review_marks"

blind.FORMAL,blind.PUBLIC,blind.PRIVATE=FORMAL,BLIND,KEYS
scoring.FORMAL,scoring.BLIND,scoring.KEYS,scoring.READERS=FORMAL,BLIND,KEYS,READERS


def collect(formal):
    plan=read(check(formal["plan"]))
    audit_path=FORMAL/"INDEPENDENT_WIRE_019.json"
    wire=read(audit_path)
    need(wire["status"]=="pass","Independent App wire account is required")
    verified={row["id"]:row for row in wire["slots"]}
    slots={row["id"]:row for row in plan["slots"]}
    rows=[]
    for actual in formal["slots"]:
        source=slots[actual["id"]]
        condition=plan["condition_by_case_private"][actual["case"]]
        row={**actual,"family":source["family"],"condition":condition,"initial_question":source["goal"],
             "followup_question":("skin_surface" if source["goal"]=="final_appearance" else "final_appearance")
             if source.get("followup") else None}
        if actual.get("receipt"):
            path=check(actual["receipt"])
            receipt=read(path)
            turns=[read(check(p)) for p in receipt["turns"]]
            measurements=trace.measurements(turns,condition,receipt["ended_ns"])
            evidence,=[item for item in verified[actual["id"]]["attempts"] if item["receipt"]==actual["receipt"]]
            for row_trace,raw_turn in zip(measurements,evidence["turns"],strict=True):
                start=row_trace["posted_ns"]
                need(start==raw_turn["post_ns"],"Actual App turn clock mismatch")
                usage=raw_turn["usage"]
                row_trace.update(usage=usage["scoped_delta"],cumulative_usage=usage["cumulative_visible"],
                                 raw_app_terminal=raw_turn["raw_terminal"],raw_app_usage_notifications=raw_turn["raw_usage_notifications"])
                if terminal:=raw_turn["terminal_ns"]:
                    row_trace["terminal_s"]=(terminal-start)/1e9
            app=path.with_name("APP_CPU.json")
            gui=path.parent/"native/GUI_CPU.json"
            row.update(wall_s=(receipt["ended_ns"]-receipt["began_ns"])/1e9,
                       turns=measurements,
                       actual_session_budget=receipt.get("budget"),
                       teardown={"app":receipt.get("app_close"),"gui":receipt.get("gui_close")},
                       app_cpu=pin(app) if app.is_file() else None,gui_cpu=pin(gui) if gui.is_file() else None)
        rows.append(row)
    save(FORMAL/"TRACE.json",{"slots":rows,"independent_app_wire":pin(audit_path),"session_count":formal["first_sessions"],
         "purpose_switch_count":formal["followup_turns"],"batch_wall_s":formal["wall_ns"]/1e9,
         "payload_scope":"original App MCP text bytes and decoded PNG bytes; image tokens not separately available"})


def aggregate(rows,pairs):
    report={}
    for family in ("richie","yunhex"):
        view=[p["difference_B_minus_A"] for p in pairs
              if p["family"]==family and p["turn"]==1 and p["equally_complete"]]
        deltas=[row["first_complete_grounded_s"] for row in view]
        readout={"equally_complete_pairs":len(view),"earlier_B":sum(d<0 for d in deltas),
                 "median_B_minus_A_complete_s":median(deltas) if deltas else None}
        for arm in "AB":
            own=[r for r in rows if r["family"]==family and r["arm"]==arm and r["turn"]==1]
            follow=[r for r in rows if r["family"]==family and r["arm"]==arm and r["turn"]==2]
            readout[arm]={"intended_first_questions":6,"scored":len(own),
                          "first_grounded_action":sum(r["first_grounded_correct"] for r in own),
                          "first_grounded_full_layers":sum(r["first_grounded_correct"] and r["first_layer_complete"] for r in own),
                          "grounded_final":sum(r["final_grounded_correct"] for r in own),
                          "mixed_first_omission":sum(r.get("mixed_miss_first",False) for r in own),
                          "single_factor_overclaim":sum(r.get("single_factor_overclaim",False) for r in own),
                          "normal_false_adjust":sum(r.get("normal_false_adjust",False) for r in own),
                          "occlusion_false_certainty":sum(r.get("hidden_false_certainty",False) for r in own),
                          "followup_grounded_detail":sum(r.get("followup_grounded_photo_detail",False) for r in follow),
                          "scored_followups":len(follow)}
        report[family]=readout
    return report


scoring.by_family=aggregate

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("watch","trace","score"))
    args=p.parse_args()
    if args.stage=="watch":
        while not (FORMAL/"RESULT.json").exists():
            blind.export()
            sleep(10)
        blind.export()
    if args.stage=="trace":
        collect(read(FORMAL/"RESULT.json"))
    if args.stage=="score":
        scoring.score(FORMAL/"TRACE.json",FORMAL/"ADJUDICATION.json",FORMAL/"SCORED.json",FORMAL/"PAIR_TIMELINE.csv")
