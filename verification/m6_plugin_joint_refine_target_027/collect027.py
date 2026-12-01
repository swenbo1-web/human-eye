"""Assemble the disjoint actual request windows and final engineering evidence."""
from __future__ import annotations

import argparse
from pathlib import Path

from run027 import ROOT, PRIOR, checked, need, pin, put, read

ROWS=("face","holdout","normal","conflict","no_target","shared_infeasible","external_edit","new_config")


def collect_lane(leaf):
    case=read(leaf/"RESULT.json")
    clocks=[read(p) for p in sorted(leaf.glob("ordinary*/*_CLOCK.json"))]
    wire_wait=sum(x["received_ns"]-x["start_ns"] for x in clocks)
    trace={"record":pin(leaf/"RESULT.json"),"status":case["status"],"wall_ns":case["wall_ns"],
            "ordinary_client_rpc_ns":wire_wait,"outside_rpc_ns":case["wall_ns"]-wire_wait,
            "ordinary_requests":len(clocks),"wire_tx_bytes":sum(x["tx_bytes"] for x in clocks),
            "wire_rx_bytes":sum(x["rx_bytes"] for x in clocks),"gui_close":case.get("gui_close")}
    if case["status"]=="saved_verified":
        value=read(checked(case["stage"]))
        product=read(checked(case["reopen"]))
        p=value["preview"]
        estimate=p["surface_estimate"]
        trace.update(delivery=case["delivery"],product_reopen=case["reopen"],
                     first_projection_ns=value["before"]["target_evidence"]["projection_wall_ns"],
                     proposal_projection_ns=estimate["evidence"]["projection_wall_ns"],
                     solve_ns=estimate["solve_wall_ns"],
                     baseline_render_ns=p["visual_before"]["wall_ns"],
                     current_view_ns=value["views"]["body"]["work"]["wall_ns"],
                     complete_view_ns=value["full_views"]["body"]["work"]["wall_ns"],
                     complete_view_new_renders=value["full_views"]["body"]["work"]["preview_renders_this_request"],
                     image_bytes={part:value[part]["payload_bytes"] for part in ("views","full_views")},
                     contact_ns=value["review"]["checks"]["contact_and_face_orientation"]["wall_ns"],
                     product_independent_reopen_ns=product["elapsed_ns"],
                     frames={key:row["file"] for key,row in value["full_views"]["images"].items()})
        if "joint" in estimate:
            trace["joint_solver"]=estimate["joint"]
    return trace


def engineering(output):
    r=ROOT/"engineering"
    frozen=read(ROOT/"intake/FROZEN.json")
    final={name:collect_lane(r/"live_002"/name) for name in ROWS}
    initial={x["lane"]:{"status":x["status"],"wall_ns":x["wall_ns"]}
             for x in read(r/"live_001/RESULT.json")["lanes"]}
    exact_final={name:pin(ROOT/"scoring"/name/"QUALITY.json") for name in ("face","holdout","new_config")}
    need(all(read(checked(pin_))["status"]=="pass" for pin_ in exact_final.values()),"Engine endpoint grade is incomplete")
    env={"cycle_id":ROOT.name,"source_plan":pin(ROOT/"intake/FROZEN.json"),
         "first_product":frozen["candidate"],"recovery":pin(ROOT/"intake/RECOVERY.json"),
         "previews_and_controls":final,"first_product_lanes":initial,"endpoint_grades":exact_final,
         "new_config_026_actual":collect_lane(r/"original_001/new_config"),
         "previous_026_actual":{name:collect_lane(PRIOR/"engineering/live_002"/(name+"_sparse"))
                                for name in ("face","holdout")},
         "whole_patch_qualification":pin(ROOT/"patch_qualification_001/PATCH_QUALIFICATION.json"),
         "client_qualification":pin(ROOT/"runtime/app_qualification_001/RESULT.json"),
         "summed_final_owned_lane_ns":sum(t["wall_ns"] for t in final.values()),
         "summed_first_product_owned_lane_ns":sum(t["wall_ns"] for t in initial.values()),
         "cost_boundaries":"Each engineering lane starts before the owned GUI and ends after cleanup and any product "
                           "reopen. RPC windows are disjoint within each lane. Render, proposal and physical check "
                           "durations are nested. Export, fixture preparation and separate scoring are additional."}
    put(output,env)


if __name__=="__main__":
    p=argparse.ArgumentParser(__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    engineering(a.out)
