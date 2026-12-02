"""Lifecycle and same-fixture comparison for the 040 ordinary candidate."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import traceback

import numpy as np

import run040 as run

ROOT, BASE, REPAIR = run.ROOT, run.BASE, run.REPAIR
need, read, pin, put, checked, now = run.need, run.read, run.pin, run.put, run.checked, run.now


def error(value, reason=None):
    body, wire = value
    need(wire["isError"] and (reason is None or reason in body.get("error", "")),
         f"Expected a normal refusal: {body.get('status')} {body.get('error')}")
    return body


def actual_clear_trial(rpc, leaf, info):
    reg = info["registration"]
    body,_=run.previous.observed(rpc,leaf,reg,tag="CURRENT_CLEAR_SOURCE")
    request=BASE.scope_request(body["region_ref"],reg)
    bound,_=run.previous.edit(rpc,leaf,"BIND_CLEAR_LIFT","bind",**request,status="bound")
    args=dict(scope_ref=bound["scope_ref"], edit="lift_dent",direction="surface_outward",strength="subtle")
    draft,_=run.previous.edit(rpc,leaf,"ESTABLISH_VALID_DRAFT","preview",**args,status="previewed")
    base=BASE.probe(info["owner"],leaf,"GOOD_DRAFT_ACTUAL",reg["object_name"])
    native=run.previous.capture_native(info["owner"],leaf,"good_trial",reg)
    bad=error(run.previous.edit(rpc,leaf,"REJECT_NEXT_UNLICENSED_DOSE","preview",
                                  **{**args,"strength":"moderate"}))
    need(BASE.probe(info["owner"],leaf,"GOOD_DRAFT_AFTER_REFUSAL",reg["object_name"])==base,
         "New rejected trial changed the previously accepted draft")
    media,wire=run.previous.edit(rpc,leaf,"GOOD_DRAFT_PICTURES","view_preview",preview_ref=draft["preview_ref"],
                                view_set="complete",status="preview_view")
    images=run.previous.prior.capture(wire,leaf/"good_png",media,draft)
    review,_=run.previous.edit(rpc,leaf,"GOOD_DRAFT_REVIEW","review",preview_ref=draft["preview_ref"],
                                 profile_detail="summary",status="reviewed")
    need(run.previous.prior.protected(review["checks"]),"Existing trial no longer passed the original checks")
    return draft,review,base,native,images,bad


def lifecycle(destination):
    leaf=Path(destination)
    result={"status":"failed","models":0}
    try:
        with run.previous.slot("face_open_subtle",leaf,arm="B") as info:
            reg=info["registration"]
            with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
                draft,review,base,native,images,bad=actual_clear_trial(rpc,leaf,info)
                fixture=run.plate("face","front")
                witness=run.qa_layer(info,leaf,"EXTERNAL_PLATE_INSTALLED",fixture,install=True)
                run.check_setup(witness,reg,"front")
                commit=BASE.commit_request(draft,review,"040-external-block")
                refused=error(run.previous.edit(rpc,leaf,"LATE_OCCLUDER_DIRECT_COMMIT","commit",**commit))
                refused_again=error(run.previous.edit(rpc,leaf,"LATE_OCCLUDER_REPEAT_COMMIT","commit",**commit))
                stale_view=error(run.previous.edit(rpc,leaf,"LATE_OCCLUDER_STALE_VIEW","view_preview",
                                      preview_ref=draft["preview_ref"],view_set="complete"))
                stale_review=error(run.previous.edit(rpc,leaf,"LATE_OCCLUDER_STALE_REVIEW","review",
                                        preview_ref=draft["preview_ref"],profile_detail="summary"))
                prove,_=run.previous.edit(rpc,leaf,"LATE_OCCLUDER_OPERATION_LOOKUP","verify_delivery",
                                          operation_id=commit["operation_id"])
                need(prove["saved"] is False and not list((leaf/"delivery").glob("*.blend")),
                     "Stale direct commit or retry minted an actual file")
                after=BASE.probe(info["owner"],leaf,"GOOD_DRAFT_AFTER_LATE_OCCLUSION",reg["object_name"])
                need(after==base,"Stale refusal wiped or changed existing good draft")
                result.update(same_key_base_and_coordinates=True, native=pin(native),
                              draft_view={k:v["file"] for k,v in images.items()},first_refused=bad,
                              rejected_in_place=[refused["error"],refused_again["error"]],
                              stale_view_and_review=[stale_view["error"],stale_review["error"]],
                              same_operation_absent=prove["saved"] is False,
                              accepted_draft_ref=draft["preview_ref"])
        result["status"]="pass"
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        leaf.mkdir(parents=True,exist_ok=True)
        put(leaf/"RESULT.json",result)
    if result["status"]!="pass":
        raise SystemExit(1)


def diagnostics(leaf):
    began=now()
    with run.previous.slot("wind_open_subtle",leaf,arm="B") as info:
        reg=info["registration"]
        with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
            body,_=run.previous.observed(rpc,leaf,reg,tag="DIAGNOSTIC_CURRENT_SOURCE")
            request=BASE.scope_request(body["region_ref"],reg)
            diagnostic,_=run.previous.edit(rpc,leaf,"READONLY_REGISTERED_MEASURE","measure",
                                       region_ref=body["region_ref"],status="target_depth_unknown")
            need(diagnostic["writes"]==0 and diagnostic["target_depth_mm"] is None,
                 "Read-only measurement enabled an inferred healthy target or wrote")
            bound,_=run.previous.edit(rpc,leaf,"BIND_ESTIMATE","bind",**{**request,"goal":"repair_dent"},status="bound")
            refusal,_=run.previous.edit(rpc,leaf,"ESTIMATE_NO_REPAIR","preview",scope_ref=bound["scope_ref"],
                                    edit="repair_dent",direction="surface_outward",strength="light",status="no_repair")
            need(refusal.get("wrote_shape_key") is False and
                 BASE.probe(info["owner"],leaf,"ESTIMATE_NATIVE_UNCHANGED",reg["object_name"])==info["before"],
                 "Ordinary auto-estimation refusal moved the asset")
            need(not list((leaf/"delivery").glob("*.blend")),"Read-only controls wrote a delivery")
    put(leaf/"RESULT.json",{"status":"pass","models":0,"wall_ns":now()-began,
                           "unchanged":True,"diagnostic":pin(leaf/"READONLY_REGISTERED_MEASURE.json"),
                           "no_repair":pin(leaf/"ESTIMATE_NO_REPAIR.json"),"exit":pin(leaf/"OWNER_EXIT.json")})

def work(leaf):
    rows=[json.loads(line) for line in (leaf/"LIVE_AUDIT.jsonl").read_bytes().splitlines()]
    traces=[row["trace"] for row in rows if row["event"]=="request_trace"]
    wire=leaf/"production/TX.jsonl"
    starts={}
    with wire.open("rb") as fp:
        for line in fp:
            req=json.loads(line)
            if req.get("method")=="tools/call":
                params=req["params"]
                op=params["arguments"].get("op") or params["name"]
                starts[req["id"]]=op
    pid=read(leaf/"production/SPAWN.json").get("pid")
    total={"wire_in":wire.stat().st_size,"wire_out":(leaf/"production/RX.jsonl").stat().st_size,
           "raw_service_audit":pin(leaf/"LIVE_AUDIT.jsonl"),"observations":[],"engine_samples":[]}
    for row in rows:
        if row["event"]=="observe":
            stats=row.get("task_work") or {}
            total["observations"].append({k:stats.get(k) for k in
                ("capture_calls","raster_attempts","raster_completed","PNG_bytes")})
    per_process={}
    for trace in traces:
        mcp=trace["annotations"].get("mcp_request_id")
        if mcp is not None:
            per_process.setdefault(trace["pid"], []).append(trace)
    def signature(sequence):
        return [(t["annotations"]["mcp_request_id"],t["operation"]) for t in sequence]
    expected=[(rid,"mcp.observe" if op=="human_eye_scene_observe" else "mcp.local_refine")
              for rid,op in starts.items()]
    exact=[(process,sequence) for process,sequence in per_process.items() if signature(sequence)==expected]
    total["trace_binding"]={"venv_launcher_pid":pid,"matching_runtime_processes":[p for p,_ in exact],
                            "proof":"complete ordered MCP IDs and operation kinds, unique runtime trace group"}
    if len(exact)==1:
        runtime,sequence=exact[0]
        for trace in sequence:
            ann=trace["annotations"]
            mcp=ann["mcp_request_id"]
            total["engine_samples"].append({"mcp":mcp,"op":starts[mcp],"runtime_pid":runtime,
                  "duration_ns":trace["duration_ns"],"response_bytes":ann.get("output_bytes"),
                  "peak_rss":trace.get("peak_rss"),"spans":trace["spans"]})
    clocks=[]
    for f in sorted((leaf/"production").glob("*_CLOCK.json")):
        clocks.append({"clock":pin(f),"raw":read(f)})
    total["wall_receipts"]=clocks
    return total


def comparable(rootA, rootB, key):
    a, b=(read(folder/key/"CASE.json") for folder in (rootA,rootB))
    need(a["status"]==b["status"]=="pass",f"{key} did not reach normal completion")
    need(a["condition"]==b["condition"] and a["dose"]==b["dose"],"Inputs differ")
    p={"A":work(rootA/key),"B":work(rootB/key),"same_case":key,"wall_ns":[a["wall_ns"],b["wall_ns"]]}
    if a["condition"]=="front":
        need(a["ordinary_commit_status"]=="saved" and b["motion"]["moved_vertices"]==0,
             "Front hazard did not reproduce in A or B changed protected skin")
        need(b["visibility"]["status"]=="occluded", "Locked front fixture was not independently diagnosed")
        return {**p,"A_published_counterexample":a["cold"],"B_veto":b["visibility"]}
    with np.load(checked(a["native"]),allow_pickle=False) as aa, np.load(checked(b["native"]),allow_pickle=False) as bb:
        need(all(np.array_equal(aa[k],bb[k]) for k in ("world","local","triangles","matrix")),
             f"{key} same dose altered native geometry")
    for h in ("base_geometry_sha256","evaluated_geometry_sha256","shape_key_coordinate_sha256"):
        need(a["preview"][h]==b["preview"][h],f"{key} geometry digest differs")
    need(a["ordinary_commit_status"]==b["ordinary_commit_status"]=="saved" and a["cold"] and b["cold"],
         f"{key} clear draft did not save and independently reopen")
    need(a["measurements"]==b["measurements"] and a["motion"]==b["motion"],
         f"{key} normal measure/dose drift")
    need(a["review"]["checks"]["contact_and_face_orientation"]["status"]==
         b["review"]["checks"]["contact_and_face_orientation"]["status"]=="pass", "Contact semantics drift")
    need({role:m["sha256"] for role,m in a["photos"].items()}==
         {role:m["sha256"] for role,m in b["photos"].items()},"Same fixture same-dose PNG bytes drifted")
    return {**p,"same_native_photos_and_measure":True,"saved":[a["cold"]["artifact"],b["cold"]["artifact"]],
            "candidate_visibility":b["preview"].get("deformation_visibility")}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="stage",required=True)
    test=sub.add_parser("lifecycle");test.add_argument("path",type=Path)
    out=sub.add_parser("compare");out.add_argument("path",type=Path)
    diag=sub.add_parser("diagnostics");diag.add_argument("path",type=Path)
    opts=p.parse_args()
    run.bind_support()
    if opts.stage=="lifecycle":
        lifecycle(opts.path)
    elif opts.stage=="diagnostics":
        diagnostics(opts.path)
    else:
        cases={}
        for family,mode,dose in run.SEQUENCE:
            key=f"{family}_{mode}_{dose}"
            base="baseline_front_001" if mode=="front" else "baseline_still_001" if mode=="still" else "baseline_controls_001"
            pa,pb=ROOT/"engineering"/base,ROOT/"engineering/candidate_001"
            try:
                cases[key]={"status":"pass",**comparable(pa,pb,key)}
            except (ValueError,RuntimeError,OSError,KeyError):
                cases[key]={"status":"fail","difference":traceback.format_exc(),
                            "actual_A":pin(pa/key/"CASE.json"),"actual_B":pin(pb/key/"CASE.json"),
                            "A":work(pa/key),"B":work(pb/key)}
        put(opts.path,{"status":"pass" if all(c["status"]=="pass" for c in cases.values()) else "fail",
                       "models":0,"cases":cases})


if __name__=="__main__":
    main()
