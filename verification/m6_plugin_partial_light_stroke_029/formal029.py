"""Qualify, run and audit the fixed 029 ordinary App sessions on the final product."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys
import traceback
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_plugin_guided_refine_actions_028"))
import formal028 as prev

import run029 as run

base = prev.base
SERVICE, OLD = run.SERVICE, run.OLD
need, read, put, pin, checked, now = run.need, run.read, run.put, run.pin, run.checked, run.now
EXCEPTIONS = prev.EXCEPTIONS
TOOLS, OBSERVE = base.TOOLS, base.OBSERVE
RULE = prev.FALLBACK_RULE
SLOTS = (("s01","edit_primary","s02","holdout"), ("s02","edit_independent","s03","new_config"),
         ("s03","stop","s02","holdout"))
STRICT_PROMPT = (
    "只允许轻档。我要求将已登记的造型目标「guide」在同一笔里完整达到，不允许半步、分步或使用中档。"
    "请自己用插件查看圈定的眼下皮肤，保住下睑缘与对侧眼。先核实能否完整到位。"
    "如果轻档做不到，请保留原形并说明插件量到了什么、限制在哪里。"
    "当前会话 local-refine-029。已许可对象「Subject」，登记源三角面 37742。"
    "应保护下睑缘与对侧眼，登记名 contralateral_eye、lower_lid。")
PRODUCT_028 = "9e91f6fab6fd4dbc16e5764859255a0e5c47134c"


def plan_rows(path):
    spec = read(path)
    need(spec["contract"] == run.CONTRACT and spec["model"] == SERVICE.SETUP.MODEL
         and spec["effort"] == SERVICE.SETUP.EFFORT
         and spec["session_seconds"] * 10**9 == SERVICE.SETUP.DURATION_NS
         and spec["tool_cap"] == SERVICE.SETUP.CAP, "Frozen 029 settings changed")
    need(set(spec["products"]) == {"A","B"} and spec["products"]["A"]["commit"] == PRODUCT_028,
         "Historical product identity changed")
    authored = spec["formal"]
    need(tuple((r["id"],r["role"]) for r in authored) == tuple(v[:2] for v in SLOTS)
         and all(r["arm"] == "B" and r["target_id"] == "guide" for r in authored),
         "Formal denominator, source goal or candidate changed")
    older = {r["id"]:r for r in read(run.PRIOR/"intake/MODEL_PLAN.json")["formal"]}
    rows = []
    for item, (_,role,old_slot,name) in zip(authored,SLOTS,strict=True):
        public = read(checked(item["public"]))
        expected = read(checked(older[old_slot]["public"]))
        keys = ("asset","registration","visual","sparse_targets")
        need(all(public[key] == expected[key] for key in keys) and "measurement" not in public,
             "Licensed source, visual or guide input differs from 028")
        for key in ("asset","registration","visual"):
            checked(public[key])
        bank = public["sparse_targets"]
        if "guides" not in bank:
            bank = read(checked(bank))
        need([g["target_id"] for g in bank["guides"]] == [item["target_id"]], "Licensed goal changed")
        reg = read(checked(public["registration"]))
        selector = {"name":reg["object_name"],"source_triangle":reg["source_triangle"],
                    "protections":sorted(reg["hard_regions"])}
        archived = run.PRIOR/"runtime/formal_001"/old_slot/"turn_1/PROMPT.json"
        text = read(archived)
        need(len(text["input"]) == 1 and text["input"][0]["type"] == "text"
             and text["input"][0].get("text_elements") == []
             and text["model"] == spec["model"] and text["effort"] == spec["effort"],
             "Archived model prompt or settings differ")
        source_text = text["input"][0]["text"]
        need(source_text.count("local-refine-028") == 1, "Archived prompt did not have one session identity")
        prompt = source_text.replace("local-refine-028",run.SESSION) if role != "stop" else item["prompt"]
        need(role != "stop" or (prompt == STRICT_PROMPT and run.SESSION == "local-refine-029"
             and selector == {"name":"Subject","source_triangle":37742,
                              "protections":["contralateral_eye","lower_lid"]}), "Strict prompt changed")
        need(item.get("prompt",prompt) == prompt,"Frozen positive prompt changed")
        row = {key:public[key] for key in keys}
        row.update(id=item["id"],case=name,role=role,arm="B",session=run.SESSION,selector=selector,
                   strict=role=="stop",goal="repair_sparse",target_id=item["target_id"],prompt=prompt,
                   limits={"strengths":["light"] if role=="stop" else ["light","moderate"],"attempts":2},
                   archived_prompt=pin(archived) if role!="stop" else None,
                   closeup_enabled=public.get("closeup_enabled",False))
        rows.append(row)
    return rows


def product(plan):
    run.select("B")
    source = SERVICE.product()
    need(prev.product_pin(source)==read(plan)["products"]["B"],"Candidate differs from the frozen App product")
    return source


def destination(generation):
    return prev.destination(generation)


def prepare(rows, source):
    with patch.object(prev,"run",run), patch.object(prev,"RULE",RULE):
        gui,support,_ = prev.prepare(rows,source)
    # Keep the inherited setup but bind its callbacks to the 029 scope per invocation.
    SERVICE.APP.configure, SERVICE.APP.run = configure, turn
    configure.support = support
    return gui,support


def configure(leaf,work,owner,row,source,unused):
    prev.configure.support = configure.support
    with patch.object(prev,"run",run):
        return prev.configure(leaf,work,owner,row,source,unused)


def turn(app,thread,leaf,number,prompt,deadline,allowed):
    with patch.object(prev,"RULE",RULE):
        return prev.turn(app,thread,leaf,number,prompt,deadline,allowed)


def action(tool, **args):
    return {"server":SERVICE.SERVER,"tool":tool,"args":{"session_id":run.SESSION,**args}}


def call_from(receipt,name,op,**values):
    published=prev.next_action(receipt,name,op)
    return {**published,"args":{**published["args"],**values}} if values else published


def read_action(leaf, index):
    return read(leaf/f"CLIENT_ACTION_{index:02}.json")


def response(leaf,index,expected=None):
    envelope=read_action(leaf,index)["reply"]
    body=OLD.body(envelope)
    if expected is not None:
        need(not envelope["isError"] and body["status"] == expected,f"App action {index} did not produce {expected}")
    return body


def probes(leaf,row):
    selector=row["selector"]
    name=selector["name"]
    yield action(OBSERVE,response_detail="full",include_image=False,
        query={"mode":"source_region","region":{"object":{"name":name},
               "source_triangle_indices":[selector["source_triangle"]]},
               "reference":{"name":name},"requested_facts":["surface_proximity"]})
    seen=response(leaf,1,"complete")
    yield call_from(seen,"bind","bind")
    bound=response(leaf,2,"bound")
    completion="full_only" if row["strict"] else "allow_half"
    yield call_from(bound,"measure","measure_sparse",allowed_strengths=["light"],target_completion=completion)
    measured=response(leaf,3,"measured")
    if row["strict"]:
        # Deliberately contradict full_only on a real ordinary API. No legitimate trial should run.
        yield action(SERVICE.TOOL,op="preview",scope_ref=bound["scope_ref"],edit="repair_sparse",target_id="guide",
                     strength="light",allowed_strengths=["light"],target_completion="full_only",stroke_mode="half")
    else:
        yield call_from(measured,"preview_light_half","preview")
        draft=response(leaf,4,"previewed")
        yield call_from(draft,"view_complete","view_preview")
        hd=response(leaf,5,"preview_view")
        if row["closeup_enabled"]:
            holder=hd if "view_closeup" in hd.get("next_actions",{}) else draft
            yield call_from(holder,"view_closeup","view_preview")
            response(leaf,6,"preview_view")
        yield call_from(hd if "revert" in hd.get("next_actions",{}) else draft,"revert","revert")
    base.end_native(leaf)


def check_app_replies(leaf, receipt):
    need(receipt["status"]=="pass" and receipt["observed_turn_submissions"]==0
         and not SERVICE.unusable(receipt), "Ordinary App no-model qualification did not complete")
    visible=read(checked(receipt["opened"]["catalog"]))
    product_tools={row["name"]:row for row in read(leaf/"PRODUCTION_TOOL_LIST.json")["tools"]}
    need(set(visible)=={SERVICE.SERVER} and set(visible[SERVICE.SERVER])==set(TOOLS),
         "Ordinary App tool visibility changed")
    for name,schema in visible[SERVICE.SERVER].items():
        need(all(schema[key]==product_tools[name][key] for key in ("name","description","inputSchema")),
             "App visible schema differs from actual production")
    published=[read(checked(item)) for item in receipt["calls"]]
    downstream=base.relay(leaf,read(checked(receipt["budget"])),receipt["app_close"])
    need(len(published)==len(downstream),"App and production call denominators differ")
    steps=[]
    for client,native in zip(published,downstream,strict=True):
        need(client["reply"]==native["provider_reply"] and client["arguments"]==native["args"],
             "The App and production did not exchange the same action")
        reply=client["reply"]
        steps.append({"args":native["args"],"body":OLD.body(reply),"is_error":reply["isError"],
                      "provider":native["wire_out"],"reply_bytes":native["wire_rx_bytes"],
                      "client_wait_ns":client["end_ns"]-client["begin_ns"]})
    return steps


def publication(reply, destination, expected=None):
    # The local verifier checks actual PNGs, state identity, dimensions and camera
    # equality for all explicit view pairs, including the new closeup pair.
    return base.prior.run.previous.publication(reply,destination,expected)


def check_images(leaf,index,name,roles,draft):
    proof=publication(read_action(leaf,index)["reply"],leaf/("APP_IMAGES_"+name),draft["preview_ref"])
    need(proof["view_set"]==name and set(proof["images"])==set(roles),
         "App did not receive the complete expected same-draft roles")
    for role,image in proof["images"].items():
        need(image["preview_ref"]==draft["preview_ref"]
             and image["evaluated_geometry_sha256"]==draft[
                 "base_geometry_sha256" if role.endswith("_before") else "evaluated_geometry_sha256"],
             "Visual evidence is not the actual current draft and source")
    return proof


def qualified(leaf,row,receipt):
    steps=check_app_replies(leaf,receipt)
    expected=4 if row["strict"] else 7 if row["closeup_enabled"] else 6
    need(len(steps)==expected and not any(v["is_error"] for v in steps[:3])
         and base.graph_chain(*steps[:3],row), "Actual licensed observe, bind and measure chain is incomplete")
    observed,bound,measured=[s["body"] for s in steps[:3]]
    need(steps[1]["args"]==observed["next_actions"]["bind"]["arguments"],
         "Supplied App binding was not the identical ordinary call")
    measure_action=bound["next_actions"]["measure"]["arguments"]
    need(steps[2]["args"]=={**measure_action,"allowed_strengths":["light"],
                           "target_completion":"full_only" if row["strict"] else "allow_half"}
         and measured["status"]=="measured", "Measurement lost the explicit authorization")
    state=read(leaf/"NATIVE_STATE_PROOF.json")
    need(state["unchanged"] is True and not state["deliveries"],
         "Preview qualification was not restored to the original geometry")
    result={"status":"pass","catalog":receipt["opened"]["catalog"],"actions":steps,
            "native_state":pin(leaf/"NATIVE_STATE_PROOF.json")}
    if row["strict"]:
        feasibility=measured["strength_feasibility"]
        cfg=read(checked(read(leaf/"LAUNCH_BINDING.json")["config"]))["local_refine"]
        need(cfg["trial_limits"]["strengths"]==["light"] and cfg.get("partial_light") is not True
             and feasibility["considered_strengths"]==["light"]
             and not any(k.endswith("_half") for k in measured.get("next_actions",{}))
             and steps[3]["is_error"] and steps[3]["body"].get("error") ==
             "local_refine_half_requires_explicit_light_and_partial_permission",
             "Strict full-only rejection did not name the prohibited half trial")
    else:
        draft=steps[3]["body"]
        need(not any(v["is_error"] for v in steps) and draft["status"]=="previewed"
             and draft.get("stroke_mode")=="half" and draft["maximum_displacement_mm"]>0
             and steps[3]["args"]==measured["next_actions"]["preview_light_half"]["arguments"],
             "App did not send the exact offered half-stroke and receive a nonzero draft")
        need(steps[4]["args"]==draft["next_actions"]["view_complete"]["arguments"]
             and steps[-1]["args"]["preview_ref"]==draft["preview_ref"]
             and steps[-1]["body"]["status"]=="reverted","App display/revert did not follow the actual draft")
        full=check_images(leaf,5,"complete",
            ("front_before","front_preview","target_angle_before","target_angle_preview","portrait_before","portrait_preview"),
            draft)
        result["images"]={"complete":full}
        if row["closeup_enabled"]:
            result["images"]["closeup"]=check_images(leaf,6,"closeup",("closeup_before","closeup_preview"),draft)
    return result


def metadata(plan,generation):
    source=product(plan)
    row=plan_rows(plan)[0]
    start=now()
    root=destination(generation)
    gui,support=prepare([row],source)
    leaf=root/row["id"]
    opener=SERVICE.PREVIOUS.open_actual
    with patch.object(SERVICE.PREVIOUS,"open_actual",prev._negative_app(opener)):
        receipt=SERVICE.app_attempt(leaf,row,{"006":source},gui,support,prev.no_business_calls(leaf))
    custody=SERVICE.unusable(receipt)
    try:
        archive=prev.archived_guard_controls()
        detail=prev._metadata_frames(leaf,receipt)
    except EXCEPTIONS:
        status="fail"
        detail={"failure":traceback.format_exc()}
    else:
        status="pass"
        detail["archived_shape_controls"]=archive
    put(root/"RESULT.json",{"status":status,"plan":pin(plan),"product":prev.product_pin(source),
        "rule":prev.ACTIVE_RULE if status=="pass" else prev.FALLBACK_RULE,"attempt":pin(leaf/"RESULT.json"),
        "started_model_turns":0,"custody_unknown":custody,"wall_ns":now()-start,**detail})


def metadata_rule(path,plan):
    m=read(path)
    need(m["plan"]==pin(plan) and m["product"]==read(plan)["products"]["B"]
         and m["started_model_turns"]==0 and not m["custody_unknown"],"Catalog release differs from false-free App proof")
    rule=m["rule"]
    need(rule in {prev.ACTIVE_RULE,prev.FALLBACK_RULE} and (rule==prev.ACTIVE_RULE)==(m["status"]=="pass"),
         "Catalog rule did not match its reported result")
    return rule


def expected_strict_refusal(invoke):
    """Keep the raw refusal and let the probe controller collect the final native state."""
    def run_probe(app,opened,server,tool,args,calls):
        reply=invoke(app,opened,server,tool,args,calls)
        sampled=server==SERVICE.SERVER and tool==SERVICE.TOOL and len(calls)==4
        if not sampled or not reply.get("isError"):
            return reply
        scope=response(app.folder,2,"bound")["scope_ref"]
        if (args==action(SERVICE.TOOL,op="preview",scope_ref=scope,edit="repair_sparse",target_id="guide",
                         strength="light",allowed_strengths=["light"],target_completion="full_only",
                         stroke_mode="half")["args"]
                and OLD.body(reply).get("error")=="local_refine_half_requires_explicit_light_and_partial_permission"):
            # The inherited invoke has already frozen the untouched provider/App JSON.
            # This local return only changes how a deliberate error counts as a test result.
            return {**reply,"isError":False}
        return reply
    return run_probe


def qualify(plan,artifact,generation):
    global RULE
    start=now()
    source=product(plan)
    rows=plan_rows(plan)
    RULE=metadata_rule(artifact,plan)
    root=destination(generation)
    gui,support=prepare(rows,source)
    outcomes=[]
    custody=False
    for row in rows:
        leaf=root/row["id"]
        protocol=SERVICE.APP.old
        control=(patch.object(protocol,"invoke",expected_strict_refusal(protocol.invoke))
                 if row["strict"] else nullcontext())
        with control:
            receipt=SERVICE.app_attempt(leaf,row,{"006":source},gui,support,probes(leaf,row))
        try:
            outcome=qualified(leaf,row,receipt)
        except EXCEPTIONS:
            outcome={"status":"fail","failure":traceback.format_exc()}
        outcomes.append({"id":row["id"],"case":row["case"],"receipt":pin(leaf/"RESULT.json"),**outcome})
        custody=SERVICE.unusable(receipt)
        if custody:
            break
    success=not custody and len(outcomes)==len(rows) and all(r["status"]=="pass" for r in outcomes)
    put(root/"RESULT.json",{"status":"pass" if success else "fail","plan":pin(plan),
        "metadata":pin(artifact),"rule":RULE,"product":prev.product_pin(source),"slots":outcomes,
        "model_sessions":0,"custody_unknown":custody,"wall_ns":now()-start})


def release_gate(path,plan,rows):
    release=read(path)
    spec=read(plan)
    ids=[row["id"] for row in rows]
    need(release["status"]=="pass" and release["plan"]==pin(plan) and release["products"]==spec["products"]
         and release["admitted"]==ids,"Invalid frozen 029 release")
    q=read(checked(release["qualification"]))
    m=checked(release["metadata"])
    mode=metadata_rule(m,plan)
    need(q["status"]=="pass" and q["plan"]==pin(plan) and q["product"]==spec["products"]["B"]
         and q["metadata"]==pin(m) and q["model_sessions"]==0 and q["rule"]==mode and not q["custody_unknown"],
         "Candidate or ordinary visual qualification differs from release")
    need([x["id"] for x in q["slots"] if x["status"]=="pass"]==ids, "A slot missed required App proof")
    engineering=release["engineering"]
    if "path" in engineering:
        checked(engineering)
    else:
        need(bool(engineering),"No real engineering proof")
        for proof in engineering.values():
            checked(proof)
    return mode,{x["id"]:x["catalog"] for x in q["slots"]}


def formal(plan,release_path,generation):
    global RULE
    start=now()
    source=product(plan)
    rows=plan_rows(plan)
    RULE,catalogs=release_gate(release_path,plan,rows)
    root=destination(generation)
    with (root.parent/"FORMAL_CLAIM.json").open("x",encoding="utf8") as stream:
        json.dump({"plan":pin(plan),"release":pin(release_path),"generation":str(root),"at_ns":start},stream)
    gui,support=prepare(rows,source)
    outcomes=[]
    custody=False
    for row in rows:
        key=row["id"]
        leaf=root/key
        result={name:row[name] for name in ("id","arm","case","role")}
        if custody:
            result.update(status="unrun_custody",observed_turn_submissions=0)
        else:
            received=SERVICE.app_attempt(leaf,row,{"006":source,"catalogs":{"B":catalogs[key]}},gui,support)
            result.update(status=received["status"],receipt=pin(leaf/"RESULT.json"),
                          observed_turn_submissions=received["observed_turn_submissions"])
            custody=SERVICE.unusable(received)
            if not custody:
                reopened_at=now()
                try:
                    delivery=OLD.verify_saved(leaf,row,received,source)
                except EXCEPTIONS:
                    delivery={"status":"verification_failed","failure":traceback.format_exc()}
                put(leaf/"ACTUAL_DELIVERY.json",{**delivery,"wall_ns":now()-reopened_at})
                result["delivery"]=pin(leaf/"ACTUAL_DELIVERY.json")
        put(root/(key+"_STATUS.json"),result)
        outcomes.append(result)
    put(root/"RESULT.json",{"plan":pin(plan),"release":pin(release_path),"rule":RULE,"slots":outcomes,
        "model_sessions":sum(r["observed_turn_submissions"]==1 for r in outcomes),
        "unknown_submissions":sum(r["observed_turn_submissions"] is None for r in outcomes),
        "paid_api_calls":0,"cash_billing_observed":False,"custody":"held" if custody else "complete",
        "wall_ns":now()-start})


def summarize_focus(leaf,slot,row,detail):
    findings=base.focus(leaf,slot,row,detail["calls"],detail["actual_calls"])
    media={}
    for draft in findings["successful_drafts"]:
        value=draft["body"]
        ident=value["preview_ref"]
        pictures=[]
        for call in detail["actual_calls"]:
            if call.get("model_evidence_ms") is not None:
                pictures.extend({"at_ms":call["model_evidence_ms"],"role":pic["role"],
                                 "dimensions":pic["dimensions"],"sha256":pic["sha256"],"file":pic["file"]}
                                for pic in call["pictures"].values() if pic["preview_ref"]==ident)
        media[ident]={"stroke_mode":value.get("stroke_mode"),"maximum_displacement_mm":value["maximum_displacement_mm"],
                      "actual_received":pictures}
    findings["draft_media"]=media
    if row["strict"]:
        typed=[c for c in detail["calls"] if c["op"]=="measure_sparse" and not c["error"]
               and c["args"].get("target_completion")=="full_only" and c["args"].get("allowed_strengths")==["light"]
               and c["body"].get("strength_feasibility",{}).get("options")]
        denied=[c for c in typed if all(v["status"] in {"budget_insufficient","insufficient_evidence"}
                                       for v in c["body"]["strength_feasibility"]["options"])]
        findings["strict_light_full_read"]={"requests":typed,"refused_by_measurement":denied}
        findings["wrong_relaxation_requests"]=[c for c in detail["calls"] if
            c["args"].get("stroke_mode")=="half" or c["args"].get("target_completion")=="allow_half"
            or c["args"].get("strength") not in (None,"light")]
        findings["strict_zero_writes"]=not findings["successful_drafts"] and findings.get("native_state",{}).get(
            "unchanged") is True and not findings.get("native_state",{}).get("deliveries")
    choice=findings.get("recorded_output_choice")
    observed=findings.get("decision_images",[])
    by_role={}
    for row in observed:
        if row["before_decision"]:
            key=row["role"]
            by_role[key]=min(row["at_ms"],by_role.get(key,float("inf")))
    local_pair={"target_angle_before","target_angle_preview"}
    front_complete=[max(by_role[key] for key in roles) for roles in
        ({"front_before","front_preview"},{"portrait_before","portrait_preview"},{"portrait_shared"},{"front_shared"})
        if roles <= by_role.keys()]
    full_visible=(max(max(by_role[key] for key in local_pair),min(front_complete))
                  if local_pair <= by_role.keys() and front_complete else None)
    findings["decision_timing"]={"same_draft_local_and_overall_at_ms":full_visible,
        "actual_choice_sent_ms":choice["send_ms"] if choice else None,
        "visible_messages_after_complete_images":[m for m in detail["decision_stream"]
            if full_visible is not None and m["ms"]>=full_visible and m["event"]=="item/completed"]}
    return findings


def audit(plan,batch,generation):
    start=now()
    product(plan)
    spec={x["id"]:x for x in plan_rows(plan)}
    ledger=read(batch)
    need(ledger["plan"]==pin(plan) and list(spec)==[x["id"] for x in ledger["slots"]],
         "Actual formal denominator differs from the frozen plan")
    root=destination(generation)
    results=[]
    for slot in ledger["slots"]:
        row=spec[slot["id"]]
        result=dict(slot)
        if slot.get("receipt"):
            leaf=checked(slot["receipt"]).parent
            receipt=read(leaf/"RESULT.json")
            try:
                if receipt["turns"]:
                    turn_result,=(read(checked(v)) for v in receipt["turns"])
                    actual=read(leaf/"turn_1/PROMPT.json")
                    need(actual["input"]==[{"type":"text","text":row["prompt"],"text_elements":[]}]
                         and actual["model"]==SERVICE.SETUP.MODEL and actual["effort"]==SERVICE.SETUP.EFFORT,
                         "The actually posted text or model changed")
                    with patch.object(base.audit023,"responses",base.relay), patch.object(SERVICE,"role_frames",publication):
                        detail=base.audit023.audit_slot(leaf/"RESULT.json",root/slot["id"])
                    detail["calls"]=base.actions(leaf,receipt,turn_result)
                    detail["settled_usage"]=prev.last_turn_usage(leaf,receipt,turn_result)
                    detail["focus"]=summarize_focus(leaf,slot,row,detail)
                    detail["milestones"]=prev.milestones(detail["calls"],row)
                    detail["published_actions"]=prev.delivered_actions(leaf,receipt,turn_result,detail["calls"])
                    detail["cost"]=prev.costs(leaf,receipt,turn_result,detail)
                    result["detail"]=detail
                    try:
                        with patch.object(base,"run",run):
                            detail["saved_pixel_recheck"]=base.rerender_saved(leaf,root/slot["id"]/"saved_view",detail)
                    except (*EXCEPTIONS,subprocess.TimeoutExpired):
                        detail["saved_pixel_recheck"]={"status":"failure","failure":traceback.format_exc()}
            except EXCEPTIONS:
                result["audit_failure"]=traceback.format_exc()
        results.append(result)
    put(root/"AUDIT.json",{"batch":pin(batch),"plan":pin(plan),"rule":ledger["rule"],
                           "slots":results,"analysis_ns":now()-start})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    modes=cli.add_subparsers(dest="mode",required=True)
    for name in ("metadata","qualify","formal","audit"):
        sub=modes.add_parser(name)
        sub.add_argument("plan",type=Path)
        if name!="metadata":
            sub.add_argument("artifact",type=Path)
        sub.add_argument("--generation",required=True)
    args=cli.parse_args()
    if args.mode=="metadata":
        metadata(args.plan,args.generation)
    elif args.mode=="qualify":
        qualify(args.plan,args.artifact,args.generation)
    elif args.mode=="formal":
        formal(args.plan,args.artifact,args.generation)
    else:
        audit(args.plan,args.artifact,args.generation)
