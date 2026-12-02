"""Check actual no-edit routing, current-source invalidation and matched host work."""
from copy import deepcopy
import json
from pathlib import Path

import run039 as run
from engineering039 import bind_args, mismatch, same_native

ROOT, BASE, REPAIR = run.ROOT, run.BASE, run.REPAIR
need, read, put, pin, checked = run.need, run.read, run.put, run.pin, run.checked


def physical_negative(leaf):
    with run.slot("s01", leaf) as info:
        reg = info["registration"]
        cfg = read(info["cfg"])
        disabled = deepcopy(cfg)
        del disabled["local_refine"]
        disabled_cfg = leaf/"READONLY_SERVICE.json"
        put(disabled_cfg, disabled)
        with REPAIR.r1.client(leaf/"readonly_stdio", disabled_cfg, info["source"]["identity"]) as client:
            listing = client.rpc("tools/list", {})
            need(run.TOOL not in {x["name"] for x in listing["tools"]}, "Read-only catalog granted editing")
            value,_=run.observed(client,leaf,reg,tag="READONLY_SOURCE")
            need(not value.get("next_actions") and not value.get("guided_refine"),"Read-only source offered write context")
            mismatch(run.tool(client,leaf,"READONLY_BIND",run.TOOL,bind_args(value,reg,"lift_dent")), "local_refine_not_enabled")
        with REPAIR.r1.client(leaf/"changed_source_stdio",info["cfg"],info["source"]["identity"]) as client:
            value,_=run.observed(client,leaf,reg,tag="ACTUAL_STALE_CURRENT")
            current=value["next_actions"]["bind_lift_dent"]["arguments"]
            wrong_reg={**reg,"source_triangle":reg["source_triangle"]+1}
            wrong,_=run.observed(client,leaf,wrong_reg,tag="UNCONFIRMED_NEARBY_SOURCE")
            need(not wrong.get("next_actions"),"Nearby unregistered triangle got actionable scope")
            vid=reg["hard_regions"]["lower_lid"][0]
            code=(f"import bpy\no=bpy.context.scene.objects[{reg['object_name']!r}]\nv=o.data.vertices[{vid}]\n"
                  "bpy.app.driver_namespace['_qa_039_prior']=tuple(v.co)\nv.co.x+=.0002\no.data.update()\nbpy.context.view_layer.update()\n")
            BASE.gui_qa(info["owner"],"EXTERNAL_NATIVE_TEST_CHANGE",code,leaf)
            try:
                rejected=mismatch(run.tool(client,leaf,"EXTERNAL_EDIT_STALE_BIND",run.TOOL,current),"generation_changed")
                need(not rejected.get("next_actions"),"After external edit a stale source granted actionable context")
            finally:
                code=(f"import bpy\no=bpy.context.scene.objects[{reg['object_name']!r}]\nv=o.data.vertices[{vid}]\n"
                      "v.co=bpy.app.driver_namespace.pop('_qa_039_prior');o.data.update()\nbpy.context.view_layer.update()\n")
                BASE.gui_qa(info["owner"],"RESTORE_EXTERNAL_TEST_CHANGE",code,leaf)
        check=run.capture_native(info["owner"],leaf,"after_controls",reg)
        need(same_native(leaf/"NATIVE_BEFORE.npz",check),"Controls did not restore the actual source bytes")
        run.prior.no_write(leaf)


def work_counts(leaf):
    log=[json.loads(line) for line in (leaf/"LIVE_AUDIT.jsonl").read_bytes().splitlines()]
    obs=[event["task_work"] for event in log if event.get("event")=="observe"
         and event.get("observation_mode")=="source_region"]
    need(len(obs)>=3,"No primary service observe calls in real audit")
    maintained=[]
    # Initial ordinary preprobe, brief, full are the same three calls.
    for row in obs[:3]:
        maintained.append({"capture_calls":row["capture_calls"],"raster_attempts":row["raster_attempts"],
                           "PNG_bytes":row["PNG_bytes"],"geometry_normalization_calls":row["geometry_normalization_calls"],
                           "surface_work":row["task_query"].get("surface_work"),
                           "result_cache_hit":row["task_query"]["result_cache_hit"]})
    traces=[x["trace"] for x in log if x["event"]=="request_trace" and x["trace"]["operation"]=="mcp.observe"]
    return {"work":maintained,"first_three_trace_capture_spans":[sum(s["name"]=="host.capture" for s in x["spans"])
                                                                for x in traces[:3]]}


def matched(path):
    b=read(path)
    a=read(ROOT/"engineering/control_001/ENGINEERING.json")
    evidence={}
    for family in ("wind","face"):
        a_path,b_path=(Path(read(checked(r["cases"][side+"_"+family]))["leaf"])
                      for side,r in (("A",a),("B",b)))
        left,right=work_counts(a_path),work_counts(b_path)
        need(left==right,"Matched source guidance changed physical capture or query counts")
        evidence[family]={"A":left,"B":right,
                          "a_body":pin(a_path/"FULL_SOURCE.json"),"b_body":pin(b_path/"FULL_SOURCE.json")}
    return evidence


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=("negative","work"))
    parser.add_argument("destination",type=Path)
    parser.add_argument("--engineering",type=Path)
    args=parser.parse_args()
    if args.command=="negative":
        physical_negative(args.destination)
        put(args.destination/"NEGATIVE_RESULT.json",{"status":"pass","owner_exit":pin(args.destination/"OWNER_EXIT.json")})
    else:
        put(args.destination,{"status":"pass","matched_observation_counts":matched(args.engineering)})
