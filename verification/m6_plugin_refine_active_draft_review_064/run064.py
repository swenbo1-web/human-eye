"""Prove live-draft discovery from ordinary requests with no transferred operator references."""
from pathlib import Path
import argparse
import json
import re
import sys
from unittest.mock import patch


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_current_mark_readback_063"))
import run063 as inherited
import draft063 as draft


ROOT=inherited.ROOT.with_name("M6-PLUGIN-REFINE-ACTIVE-DRAFT-REVIEW-064")
CONTRACT="5207ac127673182219cf97dcac2976199f032fc8:docs/M6_PLUGIN_REFINE_ACTIVE_DRAFT_REVIEW_064_TASK.md"
BLOB="c46401970b7d94f3a1e1a68997532ffead864ec0"
SESSION="local-refine-064"
A=inherited.ROOT/"candidate_B_002/src"
A_COMMIT="122100bcb6b6f0d5dd2d2023780a26fd73f25bd4"
A_SHA="369cc0751ed9b75275a08c7d76f7441d27374975a828aa5c790843c12d01b4e9"
OLD, previous=inherited.OLD,inherited.previous
need, read, put, pin, checked=inherited.need,inherited.read,inherited.put,inherited.pin,inherited.checked
TOOLS={"human_eye_scene_observe","human_eye_local_refine","human_eye_connection_status","human_eye_surface_nearest",
       "human_eye_arm_twist_observe","human_eye_clearance_segment","human_eye_transform"}


def product(source,commit):
    inherited.ROOT,inherited.CONTRACT,inherited.BLOB,inherited.SESSION=ROOT,CONTRACT,BLOB,SESSION
    selected=inherited.selected_product(source,commit)
    need(commit!=A_COMMIT or selected["identity"]["source_sha256"]==A_SHA,"Fixed old 063 source changed")
    return selected


def receipt(ask,tag,tool,args,opened):
    body,error=ask(tag,tool,args)
    opened[tag]={"tool":tool,"arguments":args,"status":body.get("status"),"is_error":error,
                 "error":body.get("error"),"keys":sorted(body)}
    return body,error


def public_reader(ask, provider_tools, info):
    """Consume only real catalog data, never the operator's returned IDs or recipes."""
    tool=provider_tools[OLD.tool]
    need(set(provider_tools)==TOOLS,"Ordinary reader lost its seven-tool catalog")
    schema=tool["inputSchema"]["properties"]
    pool={}
    session=schema["session_id"]["const"]
    need(session==SESSION,"Public catalog does not bind the configured private session")
    obs_args={"session_id":session,"query":{"mode":"directory"},"include_image":False}
    data={}
    steps=(("CONNECTION","human_eye_connection_status",{}),("DIRECTORY","human_eye_scene_observe",obs_args),
           ("MEASURE_CURRENT",OLD.tool,{"op":"measure_sparse","session_id":session,"measurement_detail":"points"}),
           ("MEASURE_CURRENT_LITERAL",OLD.tool,{"op":"measure_sparse","session_id":session,
                                                "measurement_detail":"points","preview_ref":"current"}),
           ("MEASURE_GENERIC",OLD.tool,{"op":"measure","session_id":session}),
           ("REVIEW_CURRENT",OLD.tool,{"op":"review","session_id":session,"preview_ref":"current"}))
    for tag,tool,args in steps:
        body,_=receipt(ask,"READER_"+tag,tool,args,data)
        pool[tag]=body
    opaque=(info["refs"]["scope_ref"],info["refs"]["preview_ref"])
    leaks=[tag for tag,result in pool.items() if any(value in json.dumps(result,ensure_ascii=False) for value in opaque)]
    usable=[tag for tag,result in pool.items() if "current_mark_readback" in result]
    return {"configured_session_from_real_catalog":session,"actual_tool_names":sorted(provider_tools),
            "raw_reader_steps":data,"operator_ref_observed_in_ordinary_reply":leaks,"marked_readback_supplied":usable}


def baseline(generation,state):
    path=ROOT/"ordinary"/generation
    path.mkdir(parents=True,exist_ok=False)
    source=product(A,A_COMMIT)
    row,manifest=previous.case_input("yunhex")
    old_control=inherited.ROOT.with_name("M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063")/"ordinary/live_light_002/A/REAL_ACTIVE_DRAFT.json"
    put(path/"PLAN.json",{"contract":CONTRACT,"original_product":source,"fixture":pin(manifest),"kind":"light_half",
                          "reader_state":state,"operator_prior_recipe":pin(old_control),"public_injected_opaque_ids":0,
                          "model_sessions":0})
    configuration=OLD.scope_config

    def cfg(leaf,owner,row,source,support,unused,guide):
        return draft.configure(leaf,owner,row,source,support,configuration)

    def stage(rpc,leaf,owner,row,registration,before,before_probe,*,mode,audit,external_change=False):
        info={"leaf":leaf,"owner":owner,"row":row,"registration":registration,"before":before,"before_probe":before_probe}
        def ask(tag,tool,args):
            body,wire=OLD.native.tool(rpc,leaf,tag,tool,args)
            return body,wire["isError"]
        was_reverted=False
        try:
            draft.create(ask,info,"light")
            if state=="reverted":
                reverted,after=draft.revert(ask,info)
                was_reverted=True
                audit.update(pre_operator_revert=reverted,pre_reader_restored_geometry=after)
            book={tool["name"]:tool for tool in read(leaf/"TOOLS.json")["tools"]}
            decision=public_reader(ask,book,info)
            after=previous.unchanged(leaf,owner,registration,before,before_probe,"after_reader") if was_reverted else \
                draft.same_live_state(info,"after_reader")
            audit.update(status="old_reader_gap" if not decision["operator_ref_observed_in_ordinary_reply"] and
                         not decision["marked_readback_supplied"] else "old_reader_has_discovery",reader=decision,
                         after_read_only=after,actual_before_kind=state)
        finally:
            if "draft_created" in info and not was_reverted:
                reverted,after=draft.revert(ask,info)
                audit.update(operator_post_revert=reverted,restored_geometry=after)

    with patch.object(OLD,"scope_config",cfg),patch.object(OLD,"stage",stage):
        actual=OLD.run_case(path/"A",row,arm="A",source_dir=A,expected_commit=A_COMMIT,mode="read_only")
    done=actual["status"] in {"old_reader_gap","old_reader_has_discovery"} and actual.get("gui_close",{}).get("status")=="pass"
    put(path/"RESULT.json",{"status":"pass" if done else "failed","finding":actual["status"],
                            "actual":pin(path/"A/RESULT.json"),"models":0})
    return done


def current(ask,tag,session=SESSION):
    return ask(tag,OLD.tool,{"op":"measure_sparse","session_id":session,"preview_ref":"current","measurement_detail":"points"})


def mark_check(body, info):
    evidence=body["current_mark_readback"]
    marks=evidence["marks"]
    actual={row["triangle"]:row["actual_outward_mm"] for row in info["native_points"]["actual_marks"]}
    need(len(marks)==len(actual)==2 and all(abs(row["actual_outward_since_bind_mm"]-actual[row["triangle"]])<=.002 for row in marks)
         and body["current_draft_review"]["status"]=="active" and
         body["current_draft_review"]["evaluated_geometry_sha256"]==info["draft_created"]["evaluated_geometry_sha256"],
         "Current shorthand did not read the actual bound live draft")
    no_ids=(info["refs"]["scope_ref"],info["refs"]["preview_ref"])
    body_text=json.dumps(body,ensure_ascii=False)
    need(not any(value in body_text for value in no_ids) and not any(x in body_text for x in ('"edit":','"operation_id":','"next_actions":')),
         "Current-only proof exposed source write authority or action recipes")
    return marks


def no_draft(body,error):
    need(not error and body["status"]=="no_active_draft" and "current_mark_readback" not in body,
         "Ordinary shorthand did not distinguish absence from numerical zero")


def external_trial(ask, info, leaf):
    owner,reg=info["owner"],info["registration"]
    # Change actual evaluated shape in the owned isolated copy, then set the exact foreign edit back.
    key=info["draft_created"]["layer"]
    script=f"import bpy,json\nkey=bpy.context.scene.objects[{reg['object_name']!r}].data.shape_keys.key_blocks[{key!r}]\nassert key.value==1.0\nkey.value=.5\nbpy.context.view_layer.update()\nprint('064_TRUE_EXTERNAL_WEIGHT_CHANGE')"
    output=OLD.BASE.gui_qa(owner,"ACTUAL_EXTERNAL_WEIGHT",script,leaf)
    need("064_TRUE_EXTERNAL_WEIGHT_CHANGE" in output,"No external native key influence")
    alternative=OLD.native.capture_native(owner,leaf,"foreign_shape_change",reg)
    external_probe=OLD.BASE.probe(owner,leaf,"AFTER_EXTERNAL_VALUE",reg["object_name"])
    need(not OLD.equality(OLD.digested_geometry(alternative),OLD.digested_geometry(info["active"])),"External edit did not alter actual evaluated geometry")
    try:
        body,error=current(ask,"READER_EXTERNAL_UNVERIFIED")
        need("current_mark_readback" not in body and (error or body.get("status") not in {"measured","no_active_draft"}),
             "Old marks escaped the external scene change")
        after_probe=previous.unchanged(leaf,owner,reg,alternative,external_probe,"after_external_read")
        return {"refusal":body,"is_error":error,"foreign_geometry":pin(alternative),"after_read":after_probe}
    finally:
        restore=script.replace("assert key.value==1.0\nkey.value=.5","assert key.value==.5\nkey.value=1.0")
        OLD.BASE.gui_qa(owner,"ACTUAL_EXTERNAL_ONLY_RESTORE",restore,leaf)
        draft.same_live_state(info,"external_restored_active")


def candidate(generation, variant, source_path, commit):
    path=ROOT/"ordinary"/generation
    path.mkdir(parents=True,exist_ok=False)
    source=product(source_path,commit)
    row,manifest=previous.case_input("yunhex")
    kind="moderate" if variant=="moderate" else "light"
    put(path/"PLAN.json",{"contract":CONTRACT,"candidate":source,"fixture":pin(manifest),"variant":variant,
                          "max_operator_trials":1,"model_sessions":0})
    configuration=OLD.scope_config

    def cfg(leaf,owner,row,source,support,unused,guide):
        base=draft.configure(leaf,owner,row,source,support,configuration)
        if variant!="ambiguous":
            return base
        data=read(base)
        bank=data["local_refine"]["sparse_targets"]["guides"]
        need(len(bank)==1 and bank[0]["target_id"]==row["target_id"],"Fixed ambiguous control requires the original published marks")
        bank.append({**bank[0],"target_id":"also_registered"})
        target=leaf/"LIVE_TWO_REGISTERED_TARGETS_064.json"
        put(target,data)
        return target

    def stage(rpc,leaf,owner,row,registration,before,before_probe,*,mode,audit,external_change=False):
        info={"leaf":leaf,"owner":owner,"row":row,"registration":registration,"before":before,"before_probe":before_probe}
        def ask(tag,tool,args):
            body,wire=OLD.native.tool(rpc,leaf,tag,tool,args)
            return body,wire["isError"]
        was_reverted=False
        try:
            draft.create(ask,info,kind)
            if variant=="reverted":
                reverted,after=draft.revert(ask,info)
                was_reverted=True
                audit.update(pre_operator_revert=reverted,pre_reader_restored_geometry=after)
                measured,error=current(ask,"READER_MEASURE_CURRENT")
                no_draft(measured,error)
                retired,denied=draft.points(ask,info,"OPERATOR_OLD_DRAFT_REF")
                need(denied and "current_mark_readback" not in retired,"Retired operator reference revived previous read")
                audit.update(reader_current=measured,retired_refusal=retired,
                             after=previous.unchanged(leaf,owner,registration,before,before_probe,"after_no_draft_read"))
            elif variant=="external":
                audit["external"]=external_trial(ask,info,leaf)
            elif variant=="ambiguous":
                body,error=current(ask,"READER_MEASURE_CURRENT")
                need(not error and body["status"]=="insufficient_evidence" and "current_mark_readback" not in body and
                     body["current_draft_review"]["marked_read_reason"]=="current_sparse_target_not_unique",
                     "Current lookup silently selected one of two actually registered mark groups")
                audit.update(reader_current=body,after=draft.same_live_state(info,"after_reader"))
            else:
                measured,error=current(ask,"READER_MEASURE_CURRENT")
                need(not error,"Read-only shorthand refused the ordinary live scope")
                matches=mark_check(measured,info)
                precise,explicit_error=draft.points(ask,info,"OPERATOR_EXPLICIT_POINTS")
                source_points={p["triangle"]:p["views"]["front"]["current_full_xy"] for p in precise["target_evidence"]["points"]}
                compact=lambda rows:[{k:v for k,v in row.items() if k not in {"write_support","front_current_full_xy"}} for row in rows]
                need(not explicit_error and compact(precise["current_mark_readback"]["marks"])==compact(matches) and
                     all(row["front_current_full_xy"]==source_points[row["triangle"]] for row in matches),
                     "Old explicit path changed physical point values or native visual locator")
                foreign, wrong_error=current(ask,"READER_FOREIGN_SESSION",SESSION+"-foreign")
                need(wrong_error and "current_mark_readback" not in foreign,"Cross-session shorthand exposed current measurement")
                invented,bad=ask("READER_CURRENT_WITH_SCOPE",OLD.tool,{"op":"measure_sparse","session_id":SESSION,
                          "preview_ref":"current","measurement_detail":"points","scope_ref":info["refs"]["scope_ref"]})
                need(bad and "current_mark_readback" not in invented,"Read-only shorthand accepted a caller-supplied scope")
                audit.update(reader_current=measured,operator_explicit=precise,wrong_session=foreign,opaque_scope= invented,
                             after=draft.same_live_state(info,"after_reader"),actual_marks=info["native_points"])
            audit["status"]="current_draft_contract_verified"
        finally:
            if "draft_created" in info and not was_reverted:
                reverted,after=draft.revert(ask,info)
                audit.update(operator_revert=reverted,restored_geometry=after)
    with patch.object(OLD,"scope_config",cfg),patch.object(OLD,"stage",stage):
        actual=OLD.run_case(path/"B",row,arm="A",source_dir=source_path,expected_commit=commit,mode="read_only")
    good=actual["status"]=="current_draft_contract_verified" and actual.get("gui_close",{}).get("status")=="pass"
    put(path/"RESULT.json",{"status":"pass" if good else "failed","actual":pin(path/"B/RESULT.json"),"variant":variant,"model_sessions":0})
    return good


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("baseline","candidate"))
    cli.add_argument("generation")
    cli.add_argument("state",choices=("live","moderate","reverted","external","ambiguous"))
    cli.add_argument("--source",type=Path)
    cli.add_argument("--commit")
    opt=cli.parse_args()
    need(re.fullmatch(r"[a-z][a-z0-9_]+",opt.generation),"Invalid private generation")
    need((opt.phase=="candidate" and opt.source and opt.commit) or opt.state in {"live","reverted"}, "Invalid candidate run or baseline state")
    result=baseline(opt.generation,opt.state) if opt.phase=="baseline" else candidate(opt.generation,opt.state,opt.source,opt.commit)
    raise SystemExit(0 if result else 1)
