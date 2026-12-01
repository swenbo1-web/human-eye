"""Bind the real Blender and App phase gates to the exact frozen products."""
from __future__ import annotations

from run028 import ROOT, checked, need, pin, put, read


def records(leaf):
    rows=[read(p) for p in sorted(leaf.glob("ordinary*/*_CLOCK.json"))]
    wait=sum(r["received_ns"]-r["start_ns"] for r in rows)
    recovered=leaf/"RECOVERED_RESULT.json"
    receipt=recovered if recovered.is_file() else leaf/"RESULT.json"
    result=read(receipt)
    x={"result":pin(receipt),"status":result["status"],"wall_ns":result["wall_ns"],
       "tool_rpc_ns":wait,"outside_rpc_ns":result["wall_ns"]-wait,"requests":len(rows),
       "rx_bytes":sum(r["rx_bytes"] for r in rows),"tx_bytes":sum(r["tx_bytes"] for r in rows),
       "close":result.get("gui_close")}
    if "stage" in result:
        stage=read(checked(result["stage"]))
        if "strength_feasibility" in stage.get("initial",{}):
            x["first_read_feasibility"]=stage["initial"]["strength_feasibility"]
    if result["status"]=="saved_verified":
        x.update(delivery=result["delivery"],reopen=result["reopen"],preview=stage["preview"],
                 first_measure_clock=read(leaf/"MEASURE_1.json")["clock"],
                 visual=stage["view"]["body"]["work"],images=stage["view"]["images"],
                 physical=stage["review"]["checks"]["contact_and_face_orientation"])
        repeat=leaf/"MEASURE_REPEAT.json"
        if repeat.is_file():
            x["repeat_measure_clock"]=read(repeat)["clock"]
    return x, result


def release():
    p=ROOT/"intake/MODEL_PLAN.json"
    plan=read(p)
    root=ROOT/"engineering"
    replay=[]
    records_per_arm={"A":{},"B":{}}
    stage_locations=[
        ("A","original_a_001","holdout","saved_verified"),
        ("A","original_a_001","new_config","saved_verified"),
        ("B","guided_b_002","holdout","saved_verified"),
        ("B","guided_b_002","new_config","saved_verified"),
        ("B","guided_b_001","no_target","original_preserved"),
        ("B","guided_b_001","conflict","original_preserved"),
        ("B","guided_b_001","light_only","narrowed_preserved"),
        ("B","guided_b_002","external_edit","superseded_preserved"),
    ]
    for side,generation,case,status in stage_locations:
        leaf=root/generation/case
        x,item=records(leaf)
        need(item["status"]==status and item["gui_close"]["status"]=="pass",
             f"Real owned {side} {case} failed engineering")
        if (f:=leaf/"ARCHIVED_BIND_REPLAY.json").is_file() and side=="B":
            replay.extend(read(f)["results"])
        records_per_arm[side][case]=x
    need(len(replay)==18,"Actual historical bind denominator incomplete")
    for key in ("holdout","new_config"):
        a,b=(records_per_arm[side][key] for side in ("A","B"))
        shape=("shape_key_coordinate_sha256","base_geometry_sha256","evaluated_geometry_sha256")
        need(all(a["preview"][g]==b["preview"][g] for g in shape),"Geometry changed between arms")
        na,nb=(read(checked(i["reopen"]))["verification"]["readback"] for i in (a,b))
        need(all(na[g]==nb[g] for g in ("evaluated_geometry_sha256","shape_key_coordinate_sha256",
                                      "base_geometry_sha256_from_zero_weight")),"Independent products disagree")
    met=ROOT/"runtime/metadata_001/RESULT.json"
    qua=ROOT/"runtime/app_qualification_001/RESULT.json"
    app=read(qua)
    need(app["status"]=="pass" and app["plan"]==pin(p) and app["products"]==plan["products"],
         "Real standard App qualification did not pass")
    output=ROOT/"ENGINEERING_RESULT.json"
    put(output,{"cycle_id":ROOT.name,"plan":pin(p),"products":plan["products"],
                "live":records_per_arm,"actual_b_replay":18,"metadata":pin(met),"qualification":pin(qua),
                "initial_driver_attempt":pin(root/"guided_b_001/RESULT.json"),
                "read_only_math":pin(ROOT/"numeric_feasibility_001/RESULT.json"),
                "cost_explanation":"Full lane covers GUI creation, ordinary calls, render and delivery verification, cleanup. "
                                   "RPC sum is inside this interval. Native projection and per-strength solver clocks are nested."})
    put(ROOT/"intake/FORMAL_RELEASE.json",{"status":"pass","plan":pin(p),"qualification":pin(qua),
            "metadata":pin(met),"products":plan["products"],"admitted":[i["id"] for i in plan["formal"]],
            "engineering":pin(output)})


if __name__=="__main__":
    release()
