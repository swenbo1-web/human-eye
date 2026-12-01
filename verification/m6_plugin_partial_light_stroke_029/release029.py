"""Gate the exact 029 candidate on actual native states, images and refunds."""
from __future__ import annotations

from run029 import ROOT, checked, need, pin, put, read


def lane(folder,status):
    f=folder/"RESULT.json"
    info=read(f)
    need(info["status"]==status and info["gui_close"]["status"]=="pass",f"Native gate failed: {folder.name}")
    clocks=[read(p) for p in sorted(folder.glob("ordinary*/*_CLOCK.json"))]
    measured=sum(c["received_ns"]-c["start_ns"] for c in clocks)
    e={"receipt":pin(f),"status":status,"wall_ns":info["wall_ns"],"rpc_union_ns":measured,
       "outside_rpc_ns":info["wall_ns"]-measured,"client_requests":len(clocks),
       "wire_tx_bytes":sum(c["tx_bytes"] for c in clocks),"wire_rx_bytes":sum(c["rx_bytes"] for c in clocks),
       "native_close":info["gui_close"],"stage":info["stage"]}
    return e


def release():
    p=ROOT/"intake/MODEL_PLAN.json"
    plan=read(p)
    e=ROOT/"engineering"
    rows={}
    for label,generation,name,status in (
            ("A_yunhex","baseline_001","holdout","original_full_refused"),
            ("A_face","baseline_001","new_config","original_full_refused"),
            ("B_yunhex","live_002","holdout","saved_verified"),
            ("B_face","live_001","new_config","saved_verified"),
            ("strict","live_002","strict","strict_refused"),
            ("no_target","live_001","no_target","unchanged"),
            ("conflict","live_001","conflict","unchanged"),
            ("normal","live_001","normal","unchanged"),
            ("external","live_001","external_edit","superseded_preserved"),
            ("penetration","physical_001","penetration","physical_fail"),
            ("unknown_contact","physical_001","unknown_contact","physical_unknown")):
        rows[label]=lane(e/generation/name,status)
    grades={name:pin(ROOT/"scoring"/name/"QUALITY.json") for name in ("holdout","new_config")}
    need(all(read(checked(col))["status"]=="pass" for col in grades.values()),"Independent 029 endpoints failed")
    selected=read(checked(rows["B_yunhex"]["stage"]))
    close=selected["closeup"]
    motion=next(m for m in close["body"]["closeup_sampling"]["marks"] if
                m["triangle"]==close["body"]["closeup_sampling"]["center_triangle"])
    need(max(abs(v) for v in motion["motion_px"])>=2.
         and motion["before"]["native_source_ray"]==motion["preview"]["native_source_ray"]=="same_open_triangle"
         and set(close["images"])=={"closeup_before","closeup_preview"},
         "Exact same-source close view was not established")
    m=ROOT/"runtime/metadata_001/RESULT.json"
    q=ROOT/"runtime/app_qualification_001/RESULT.json"
    app=read(q)
    need(app["status"]=="pass" and app["plan"]==pin(p) and app["product"]==plan["products"]["B"]
         and all(i["status"]=="pass" for i in app["slots"]),"Exact 029 real App failed")
    output=ROOT/"ENGINEERING_RESULT.json"
    put(output,{"cycle_id":ROOT.name,"plan":pin(p),"product":plan["products"],"cases":rows,"independent":grades,
          "protection_fixture":pin(ROOT/"physical_controls_001/FROZEN.json"),
          "initial_driver_failures":pin(e/"live_001/RESULT.json"),"metadata":pin(m),"app_probe":pin(q),
          "close_sample":motion,"raw_numerical_test":pin(ROOT/"numeric_half_001/RESULT.json"),
          "scope":"Full lane contains GUI startup, recorded MCP waits, rendering, review, independent file readback and exit. "
                  "Solver/render numbers are nested and separate from controller overhead."})
    put(ROOT/"intake/FORMAL_RELEASE.json",{"status":"pass","plan":pin(p),"products":plan["products"],
            "qualification":pin(q),"metadata":pin(m),"admitted":[s["id"] for s in plan["formal"]],
            "engineering":pin(output)})


if __name__=="__main__":
    release()
