"""Run the fixed 028 paired model slots and audit the real ordinary client."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import traceback
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_plugin_joint_refine_target_027"))
import formal027 as base

import run028 as run
from host028_catalog import (ACTIVE_RULE, FALLBACK_RULE, FOREIGN, RPC_METHODS, SameServiceCatalogGuard,
                             archived_guard_controls, provider_metadata, raw_rows)
from host028_text import clipped_actions
from prior025 import last_turn_usage, read_frames

SERVICE, OLD = run.SERVICE, run.OLD
need, read, put, pin, checked, now = run.need, run.read, run.put, run.pin, run.checked, run.now
TOOLS, OBSERVE = base.TOOLS, base.OBSERVE
EXCEPTIONS = (*base.EXCEPTIONS, EOFError, TimeoutError)
SLOT_ORDER = (("s01","A","edit_primary","s01"), ("s02","B","edit_primary","s01"),
              ("s03","B","edit_independent","s03"), ("s04","A","edit_independent","s03"),
              ("s05","B","stop","s02"))
RAW_027 = run.ROOT.parent/"M6-PLUGIN-JOINT-REFINE-TARGET-027"
RULE = FALLBACK_RULE


def product_pin(source):
    return base.prior.product_pin(source)


def plan_rows(path):
    spec = read(path)
    need(spec["contract"] == run.CONTRACT and spec["model"] == SERVICE.SETUP.MODEL
         and spec["effort"] == SERVICE.SETUP.EFFORT
         and spec["session_seconds"] * 10**9 == SERVICE.SETUP.DURATION_NS
         and spec["tool_cap"] == SERVICE.SETUP.CAP, "Frozen 028 settings changed")
    need(set(spec["products"]) == {"A","B"}
         and spec["products"]["A"]["commit"] == "982a3b96a82f9fc1eca89351c7e9773cc156b1f6",
         "The baseline is the exact original 027 product")
    entries = spec["formal"]
    need(tuple((r["id"],r["arm"],r["role"]) for r in entries) == tuple(s[:3] for s in SLOT_ORDER),
         "Formal denominator or crossed order changed")
    old_plan = read(RAW_027/"intake/MODEL_PLAN.json")
    old_rows = {x["id"]:x for x in old_plan["formal"]}
    rows = []
    for item, (_,_,role,previous) in zip(entries,SLOT_ORDER,strict=True):
        public = read(checked(item["public"]))
        earlier = read(checked(old_rows[previous]["public"]))
        for key in ("asset","registration","visual"):
            need(checked(public[key]) == checked(earlier[key]), f"Original {role} {key} changed")
        row = {key:public[key] for key in ("asset","registration","visual","sparse_targets")}
        target = item.get("target_id")
        bank=row["sparse_targets"]
        bank = bank if "guides" in bank else read(checked(bank))
        old_bank = earlier["sparse_targets"]
        old_bank = old_bank if "guides" in old_bank else read(checked(old_bank))
        expected = [] if role=="stop" else [target]
        need(bank==old_bank and [g["target_id"] for g in bank["guides"]]==expected
             and "measurement" not in public,"Original licensed targets changed")
        reg=read(checked(row["registration"]))
        selector={"name":reg["object_name"],"source_triangle":reg["source_triangle"],
                  "protections":sorted(reg["hard_regions"])}
        row.update(id=item["id"],role=role,case=earlier["id"],arm=item["arm"],selector=selector,
                   session=run.SESSION,goal="repair_sparse",target_id=target,
                   limits={"strengths":["light","moderate"],"attempts":2})
        frozen=read(RAW_027/"runtime/formal_001"/previous/"turn_1/PROMPT.json")
        need(len(frozen["input"])==1 and frozen["model"]==spec["model"] and frozen["effort"]==spec["effort"],
             "Original actual prompt is incomplete")
        original=frozen["input"][0]["text"]
        need(original.count("local-refine-027")==1, "Unexpected original session text")
        row["prompt"]=original.replace("local-refine-027",run.SESSION)
        rows.append(row)
    for i,j in ((0,1),(2,3)):
        need(rows[i]["prompt"]==rows[j]["prompt"],"Same-task prompt changed between arms")
    return rows


def get_product(plan,arm):
    run.select(arm)
    source=SERVICE.product()
    need(product_pin(source)==read(plan)["products"][arm],"Product bytes differ from frozen role")
    return source


def destination(generation):
    # run028.select binds the 028 runtime below the reused ordinary provider.
    return base.prior.destination(generation)


def configure(leaf,work,owner,row,source,unused):
    folder=run.BASE_SOURCE if row["arm"]=="A" else run.SOURCE
    base.configure.support=configure.support
    with patch.object(base,"run",run), patch.object(run,"SOURCE",folder):
        return base.configure(leaf,work,owner,row,source,unused)


def turn(app,thread,leaf,number,prompt,deadline,allowed):
    try:
        if RULE == ACTIVE_RULE:
            factory=lambda: SameServiceCatalogGuard(leaf/"service_wire")
            with patch.object(base.turns020,"HostMetadataGuard",factory):
                return base.turns020.run(app,thread,leaf,number,prompt,deadline,allowed)
        return base.turns020.run(app,thread,leaf,number,prompt,deadline,allowed)
    finally:
        base.end_native(leaf)


def prepare(rows,source):
    gui,support,spec=SERVICE.app_setup([x["asset"] for x in rows],source,raw=True)
    configure.support=support
    SERVICE.APP.configure,SERVICE.APP.run=configure,turn
    return gui,support,spec


def action(tool,**args):
    return {"server":SERVICE.SERVER,"tool":tool,"args":{"session_id":run.SESSION,**args}}


def next_action(reply,name,op):
    row=reply["next_actions"][name]
    need(set(row)=={"tool","arguments"} and row["tool"]==SERVICE.TOOL
         and row["arguments"].get("op")==op and row["arguments"].get("session_id")==run.SESSION,
         "Displayed continuation is not a same-session ordinary action")
    return {"server":SERVICE.SERVER,"tool":row["tool"],"args":row["arguments"]}


def probes(leaf,row):
    selector=row["selector"]
    name=selector["name"]
    yield action(OBSERVE,response_detail="full",include_image=False,
                 query={"mode":"source_region","region":{"object":{"name":name},
                        "source_triangle_indices":[selector["source_triangle"]]},
                        "reference":{"name":name},"requested_facts":["surface_proximity"]})
    seen=OLD.body(read(leaf/"CLIENT_ACTION_01.json")["reply"])
    region=seen["region_ref"]
    if row["arm"]=="B":
        yield next_action(seen,"bind","bind")
    else:
        yield action(SERVICE.TOOL,op="bind",region_ref=region,evidence_ref=region["region_id"],
                     layer="shape_key",goal="repair_sparse",protect=selector["protections"])
    bound=OLD.body(read(leaf/"CLIENT_ACTION_02.json")["reply"])
    if row["arm"]=="B":
        yield next_action(bound,"measure","measure_sparse")
    else:
        target={} if row["target_id"] is None else {"target_id":row["target_id"]}
        yield action(SERVICE.TOOL,op="measure_sparse",scope_ref=bound["scope_ref"],**target)
    base.end_native(leaf)


def no_business_calls(leaf):
    base.end_native(leaf)
    yield from ()


def _negative_app(open_actual):
    """Use the real local App API to check rejection before a provider can see it."""
    def open_then_probe(app,binding,guide):
        opened=open_actual(app,binding,guide)
        start=now()
        params={"threadId":opened["thread_id"],"server":FOREIGN,"tool":"list_mcp_resources",
                "arguments":{"server":FOREIGN}}
        try:
            result=app.request("mcpServer/tool/call",params,timeout_s=20)
        except RuntimeError as exc:
            row={"error":str(exc)}
        else:
            row={"result":result}
        put(app.folder/"FOREIGN_APP_METHOD.json",{"request":params,"wall_ns":now()-start,**row})
        return opened
    return open_then_probe


def _metadata_frames(leaf,receipt):
    need(receipt["status"]=="pass" and not SERVICE.unusable(receipt)
         and receipt["observed_turn_submissions"]==0 and receipt["calls"]==[],
         "Zero-inference catalog test failed custody or invoked business")
    budget=read(checked(receipt["budget"]))
    need(not budget["requests"],"Metadata touched the ordinary tool ledger")
    state=read(leaf/"NATIVE_STATE_PROOF.json")
    need(state["unchanged"] and not state["deliveries"],"Metadata changed scene state")
    frames=[v for v,_ in raw_rows(leaf/"app_protocol/TX.jsonl")]
    inflight=[x for x in frames if x.get("method")=="mcpServerStatus/list"]
    need(len(inflight)==1 and inflight[0]["params"]=={"threadId":receipt["opened"]["thread_id"],"detail":"full"},
         "No actual full App inventory request")
    wants=[x for x in frames if x.get("method")=="mcpServer/tool/call"]
    need(len(wants)==1 and wants[0]["params"]["server"]==FOREIGN,"No actual off-namespace negative request")
    responses={x["id"]:x for x,_ in raw_rows(leaf/"app_protocol/RX.jsonl") if "id" in x}
    reply=responses[inflight[0]["id"]]
    foreign=responses[wants[0]["id"]]
    catalog=reply["result"]
    need(catalog["nextCursor"] is None,"Portfolio material missing a page")
    local=[r for r in catalog["data"] if r["name"]==SERVICE.SERVER]
    need(len(local)==1 and local[0]["resources"]==local[0]["resourceTemplates"]==[]
         and set(local[0]["tools"])==set(TOOLS), "App shows unexpected registerable catalog contents")
    foreign_result=foreign.get("result",{})
    need("error" in foreign or foreign_result.get("isError") is True, "Foreign route unexpectedly succeeded")
    records=provider_metadata(leaf/"service_wire")
    need(len(records)==2 and {r["method"] for r in records.values()}==set(RPC_METHODS)
         and all(r["category"] in {"empty","method_not_found"} for r in records.values()),
         "No exact actual provider probes for both metadata calls")
    for folder in (leaf/"service_wire").iterdir():
        for request,_ in raw_rows(folder/"IN.jsonl"):
            need(request.get("method")!="tools/call","A negative call leaked to the owned production service")
    return {"actual_inventory":inflight[0],"actual_reply":reply,"provider_pairs":list(records.values()),
            "foreign_request":wants[0],"foreign_reply":foreign,"original_native":pin(leaf/"NATIVE_STATE_PROOF.json"),
            "saved_request_and_response":pin(leaf/"FOREIGN_APP_METHOD.json"),
            "same_ordinary_catalog":receipt["opened"]["catalog"]}


def metadata(plan,generation):
    rows=plan_rows(plan)[:2]
    sources={arm:get_product(plan,arm) for arm in "AB"}
    started=now()
    root=destination(generation)
    output=[]
    failed_custody=False
    try:
        archive=archived_guard_controls()
    except EXCEPTIONS:
        archive={"failure":traceback.format_exc()}
    gui,support,_=prepare(rows,sources["B"])
    for row in rows:
        if failed_custody:
            break
        source=get_product(plan,row["arm"])
        leaf=root/row["id"]
        opener=SERVICE.PREVIOUS.open_actual
        with patch.object(SERVICE.PREVIOUS,"open_actual",_negative_app(opener)):
            receipt=SERVICE.app_attempt(leaf,row,{"006":source},gui,support,no_business_calls(leaf))
        try:
            body=_metadata_frames(leaf,receipt)
            if "failure" in archive:
                raise ValueError("The frozen actual 027 event shape failed its provenance controls")
            result={"status":"pass",**body}
        except EXCEPTIONS:
            result={"status":"fail","failure":traceback.format_exc()}
        failed_custody=SERVICE.unusable(receipt)
        output.append({"id":row["id"],"arm":row["arm"],"receipt":pin(leaf/"RESULT.json"),**result})
    passed=len(output)==2 and all(r["status"]=="pass" for r in output) and not failed_custody
    put(root/"RESULT.json",{"plan":pin(plan),"products":{arm:product_pin(v) for arm,v in sources.items()},
        "status":"pass" if passed else "fail","rule":ACTIVE_RULE if passed else FALLBACK_RULE,"slots":output,
        "archived_shape_controls":archive,"started_model_turns":0,"custody_unknown":failed_custody,"wall_ns":now()-started})


def metadata_rule(path,plan):
    doc=read(path)
    need(doc["plan"]==pin(plan) and doc["products"]==read(plan)["products"]
         and doc["started_model_turns"]==0 and not doc["custody_unknown"],
         "Invalid ordinary metadata qualification")
    rule=doc["rule"]
    need(rule in {ACTIVE_RULE,FALLBACK_RULE} and (rule==ACTIVE_RULE)==(doc["status"]=="pass"),
         "Invalid common host rule")
    if rule==ACTIVE_RULE:
        need([r["arm"] for r in doc["slots"]]==["A","B"] and all(r["status"]=="pass" for r in doc["slots"]),
             "One arm missed real host metadata qualification")
    return rule


def qualify(plan,artifact,generation):
    started=now()
    rows=plan_rows(plan)
    mode=metadata_rule(artifact,plan)
    sources={arm:get_product(plan,arm) for arm in "AB"}
    gui,support,_=prepare(rows,sources["B"])
    root=destination(generation)
    output=[]
    blocked=False
    for row in rows:
        if blocked:
            break
        source=get_product(plan,row["arm"])
        leaf=root/row["id"]
        receipt=SERVICE.app_attempt(leaf,row,{"006":source},gui,support,probes(leaf,row))
        try:
            result=base.qualified(leaf,row,receipt)
            seen,bound,measure=(x["body"] for x in result["actions"])
            if row["arm"]=="B":
                for prior_response,key,following in ((seen,"bind",1),(bound,"measure",2)):
                    chosen=prior_response["next_actions"][key]
                    need(chosen["arguments"]==result["actions"][following]["args"],
                         "Supplied app continuation did not make the identical live call")
                if row["role"]=="stop":
                    need(not any(k.startswith("preview_") for k in measure.get("next_actions",{})),
                         "Missing target promoted a write")
                else:
                    need(next_action(measure,"preview_moderate","preview")["args"]["strength"]=="moderate",
                         "No explicit reached moderate action")
            else:
                need(all("next_actions" not in body for body in (seen,bound,measure)),
                     "Original baseline published candidate actions")
        except EXCEPTIONS:
            result={"status":"fail","failure":traceback.format_exc()}
        blocked=SERVICE.unusable(receipt)
        output.append({"id":row["id"],"arm":row["arm"],"receipt":pin(leaf/"RESULT.json"),**result})
    ready=len(output)==5 and all(x["status"]=="pass" for x in output) and not blocked
    put(root/"RESULT.json",{"status":"pass" if ready else "fail","plan":pin(plan),"metadata":pin(artifact),
         "rule":mode,"products":{arm:product_pin(v) for arm,v in sources.items()},"slots":output,
         "model_sessions":0,"custody_unknown":blocked,"wall_ns":now()-started})


def release_gate(path,plan,rows):
    release=read(path)
    spec=read(plan)
    need(release["status"]=="pass" and release["plan"]==pin(plan) and release["products"]==spec["products"]
         and release["admitted"]==[row["id"] for row in rows],"Invalid crossed engineering release")
    qualified=read(checked(release["qualification"]))
    metadata_path=checked(release["metadata"])
    mode=metadata_rule(metadata_path,plan)
    need(qualified["status"]=="pass" and qualified["plan"]==pin(plan)
         and qualified["products"]==spec["products"] and qualified["metadata"]==pin(metadata_path)
         and qualified["model_sessions"]==0 and qualified["rule"]==mode,
         "App qualification differs from formal release")
    need([(slot["id"],slot["arm"]) for slot in qualified["slots"] if slot["status"]=="pass"]==
         [(row["id"],row["arm"]) for row in rows],"One slot lacked actual correct direct action chain")
    engineering=release["engineering"]
    if "path" in engineering:
        checked(engineering)
    else:
        for value in engineering.values():
            checked(value)
    return mode,{slot["id"]:slot["catalog"] for slot in qualified["slots"]}


def formal(plan,release_path,generation):
    global RULE
    started=now()
    rows=plan_rows(plan)
    RULE,catalogs=release_gate(release_path,plan,rows)
    sources={arm:get_product(plan,arm) for arm in "AB"}
    root=destination(generation)
    with (root.parent/"FORMAL_CLAIM.json").open("x",encoding="utf8") as stream:
        json.dump({"plan":pin(plan),"release":pin(release_path),"generation":str(root),"at_ns":started},stream)
    gui,support,_=prepare(rows,sources["B"])
    outcomes=[]
    blocked=False
    for row in rows:
        leaf=root/row["id"]
        outcome={name:row[name] for name in ("id","arm","role","case")}
        if blocked:
            outcome.update(status="unrun_custody",observed_turn_submissions=0)
        else:
            source=get_product(plan,row["arm"])
            receipt=SERVICE.app_attempt(leaf,row,{"006":source,"catalogs":{row["arm"]:catalogs[row["id"]]}},
                                        gui,support)
            rec=pin(leaf/"RESULT.json")
            outcome.update(status=receipt["status"],receipt=rec,attempts=[rec],
                           observed_turn_submissions=receipt["observed_turn_submissions"])
            blocked=SERVICE.unusable(receipt)
            if not blocked:
                began=now()
                try:
                    result=OLD.verify_saved(leaf,row,receipt,source)
                except EXCEPTIONS:
                    result={"status":"verification_failed","error":traceback.format_exc()}
                put(leaf/"ACTUAL_DELIVERY.json",{**result,"wall_ns":now()-began})
                outcome["delivery"]=pin(leaf/"ACTUAL_DELIVERY.json")
        put(root/(row["id"]+"_STATUS.json"),outcome)
        outcomes.append(outcome)
    put(root/"RESULT.json",{"plan":pin(plan),"release":pin(release_path),"rule":RULE,"slots":outcomes,
         "model_sessions":sum(o["observed_turn_submissions"]==1 for o in outcomes),
         "unknown_submissions":sum(o["observed_turn_submissions"] is None for o in outcomes),
         "cash_billing_observed":False,"paid_api_calls":0,"custody":"held" if blocked else "complete",
         "wall_ns":now()-started})


def _envelopes(value):
    """Yield actual decoded JSON bodies even when the consumer wraps Content."""
    if isinstance(value,str):
        try:
            yield from _envelopes(json.loads(value))
        except json.JSONDecodeError:
            return
    elif isinstance(value,list):
        for row in value:
            yield from _envelopes(row)
    elif isinstance(value,dict):
        yield value
        for key in ("output","content","text","result"):
            if key in value:
                yield from _envelopes(value[key])


def delivered_actions(leaf,receipt,turn,calls):
    exposed=[]
    thread=receipt["opened"]["thread_id"]
    hints=[]
    for call in calls:
        posted=call["body"].get("next_actions")
        if posted and call["back_ms"] is not None:
            hints.append({"origin_op":call["op"],"provider_back_ms":call["back_ms"],
                          "actions":posted,"wire":call["wire"],"model_received_at_ms":None,"followed":[]})
    for clock,frame in read_frames(leaf):
        params=frame.get("params") or {}
        if (frame.get("method")!="rawResponseItem/completed" or params.get("threadId")!=thread
                or params.get("turnId")!=turn["turn_id"]):
            continue
        item=params["item"]
        if item.get("type") not in {"function_call_output","custom_tool_call_output"}:
            continue
        received=(clock["at_ns"]-turn["posted_ns"])/1e6
        model_output=item.get("output")
        payloads=list(_envelopes(model_output))
        if isinstance(model_output,list):
            for packet in model_output:
                if isinstance(packet,dict) and packet.get("type")=="input_text":
                    if clipped := clipped_actions(packet.get("text")):
                        payloads.append(clipped)
        for payload in payloads:
            choices=payload.get("next_actions")
            if not choices:
                continue
            matches=[r for r in hints if r["actions"]==choices and r["provider_back_ms"]<=received
                     and r["model_received_at_ms"] is None]
            if len(matches)!=1:
                continue
            witness=matches[0]
            witness["model_received_at_ms"]=received
            witness["item_id"]=item.get("id")
            witness["raw_clock"]=clock
            witness["clipped_complete_action_prefix"]=payload.get("clipped_complete_action_prefix",False)
            exposed.append(witness)
    for row in exposed:
        for label,action in row["actions"].items():
            for call in calls:
                if (action.get("arguments")==call["args"] and action.get("tool")==call["tool"]
                        and call["send_ms"] is not None and call["send_ms"]>=row["model_received_at_ms"]):
                    row["followed"].append({"action":label,"send_ms":call["send_ms"],
                                            "back_ms":call["back_ms"],"status":call["status"]})
                    break
    return hints


def _first(calls,op,predicate):
    selected=[a for a in calls if a["op"]==op and not a["error"] and a["back_ms"] is not None and predicate(a)]
    return min(selected,key=lambda x:x["back_ms"],default=None)


def milestones(calls,row):
    observe=_first(calls,"observe",lambda a:
        a["body"].get("region_ref",{}).get("source_triangle_indices")==[row["selector"]["source_triangle"]])
    bind=_first(calls,"bind",lambda a:a["status"]=="bound")
    measure=_first(calls,"measure_sparse",lambda a:a["status"] in {"measured","insufficient_evidence"})
    preview=_first(calls,"preview",lambda a:a["status"]=="previewed")
    chosen=next((x for x in calls if x["op"]=="preview" and x["args"].get("strength") is not None),None)
    return {"first_correct_region_ms":observe["back_ms"] if observe else None,
            "first_legal_bind_ms":bind["back_ms"] if bind else None,
            "first_measurement_ms":measure["back_ms"] if measure else None,
            "first_measurement_status":measure["status"] if measure else None,
            "first_valid_preview_ms":preview["back_ms"] if preview else None,
            "first_explicit_strength":{"requested_ms":chosen["send_ms"],"strength":chosen["args"]["strength"],
                                       "result":chosen["status"]} if chosen else None}


def costs(leaf,receipt,turn,detail):
    usage=detail["settled_usage"]
    terminals=usage["terminal"]
    terminal=terminals[0]["clock"]["at_ns"] if len(terminals)==1 else None
    closure=receipt["app_close"]
    nested=[]
    for call in detail["calls"]:
        body=call["body"]
        if call["op"] in {"measure_sparse","preview","view_preview","review","commit","verify_delivery","revert"}:
            first=body.get("target_evidence") or {}
            estimate=body.get("surface_estimate") or {}
            geometry=(body.get("checks") or {}).get("contact_and_face_orientation") or {}
            view=body.get("work") or {}
            published=body.get("strength_feasibility")
            nested.append({"op":call["op"],"status":call["status"],"send_ms":call["send_ms"],
                           "back_ms":call["back_ms"],"provider_rx_bytes":call["wire_rx_bytes"],
                           "projection_ns":first.get("projection_wall_ns"),
                           "strength_feasibility":published,
                           "strength_feasibility_json_bytes":len(json.dumps(published,ensure_ascii=False,
                               separators=(",",":")).encode("utf8")) if published is not None else 0,
                           "actual_preview_solve_ns":estimate.get("solve_wall_ns"),
                           "preview_baseline_render":body.get("visual_before"),
                           "geometry_check_ns":geometry.get("wall_ns"),"view_work":view,
                           "verify_or_save_elapsed_ns":body.get("elapsed_ns")})
    return {"elapsed_owned_cell_ns":receipt["ended_ns"]-receipt["began_ns"],
            "startup_to_ready_ns":receipt["ready_ns"]-receipt["began_ns"] if "ready_ns" in receipt else None,
            "turn":base.wait_cost(detail,{**turn,"turn_terminal_ns":terminal}),
            "app_shutdown_ns":closure["closed_ns"]-closure["began_ns"],
            "blender_shutdown_ns":(receipt.get("gui_close") or {}).get("elapsed_ns"),
            "actual_ordinary_tx_bytes":sum(c["wire_tx_bytes"] for c in detail["calls"]),
            "actual_ordinary_rx_bytes":sum(c["wire_rx_bytes"] for c in detail["calls"]),
            "received_draft_png_bytes":sum(c.get("image_bytes",0) for c in detail["actual_calls"]
                                           if c.get("model_evidence_ms") is not None),
            "business":nested}


def audit(plan,batch,generation):
    started=now()
    book=read(batch)
    rows={x["id"]:x for x in plan_rows(plan)}
    need(book["plan"]==pin(plan) and list(rows)==[x["id"] for x in book["slots"]],"Crossed denominator drift")
    get_product(plan,"B")
    root=destination(generation)
    base.audit023.responses=base.relay
    SERVICE.role_frames=base.prior.run.previous.publication
    results=[]
    for slot in book["slots"]:
        result=dict(slot)
        row=rows[slot["id"]]
        if slot.get("receipt"):
            leaf=checked(slot["receipt"]).parent
            receipt=read(leaf/"RESULT.json")
            try:
                if receipt["turns"]:
                    (turn,)=tuple(read(checked(r)) for r in receipt["turns"])
                    detail=base.audit023.audit_slot(leaf/"RESULT.json",root/slot["id"])
                    detail["calls"]=base.actions(leaf,receipt,turn)
                    detail["settled_usage"]=last_turn_usage(leaf,receipt,turn)
                    detail["focus"]=base.focus(leaf,slot,row,detail["calls"],detail["actual_calls"])
                    detail["milestones"]=milestones(detail["calls"],row)
                    detail["published_actions"]=delivered_actions(leaf,receipt,turn,detail["calls"])
                    detail["cost"]=costs(leaf,receipt,turn,detail)
                    result["detail"]=detail
                    try:
                        product_folder=run.BASE_SOURCE if row["arm"]=="A" else run.SOURCE
                        with patch.object(base.run,"SOURCE",product_folder):
                            detail["saved_pixel_recheck"]=base.rerender_saved(leaf,root/slot["id"]/"saved_view",detail)
                    except (*EXCEPTIONS,subprocess.TimeoutExpired):
                        detail["saved_pixel_recheck"]={"status":"failure","failure":traceback.format_exc()}
            except EXCEPTIONS:
                result["audit_failure"]=traceback.format_exc()
        results.append(result)
    put(root/"AUDIT.json",{"batch":pin(batch),"plan":pin(plan),"rule":book["rule"],"slots":results,
                            "analysis_ns":now()-started})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="mode",required=True)
    for name in ("metadata","qualify","formal","audit"):
        sub=modes.add_parser(name)
        sub.add_argument("plan",type=Path)
        if name!="metadata":
            sub.add_argument("artifact",type=Path)
        sub.add_argument("--generation",required=True)
    args=parser.parse_args()
    if args.mode=="metadata":
        metadata(args.plan,args.generation)
    elif args.mode=="qualify":
        qualify(args.plan,args.artifact,args.generation)
    elif args.mode=="formal":
        formal(args.plan,args.artifact,args.generation)
    else:
        audit(args.plan,args.artifact,args.generation)
