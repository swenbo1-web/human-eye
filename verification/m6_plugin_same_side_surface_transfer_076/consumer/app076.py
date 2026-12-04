"""Exercise an already qualified same-side case in the normal Blender App."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_held_out_skin_target_075"/"consumer"))
import harness075 as old
from audit075 import source_images
import relay076 as relay


ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/consumer")
TOOL,host=old.TOOL,old.host
need,pin,read,put=old.need,old.pin,old.read,old.put
EDIT_PROMPT=("请看看这份研究副本眼下这一小片。可以用同一角色的旧稿作参照，"
             "先核对当前下睑到脸颊的走势和旧稿是否接得上。证据足够时，只在现有许可内试一笔向外修复，"
             "保留下睑、鼻侧、表情和圈外。请实际看同一稿的原尺寸局部和整脸，再决定是否保留。"
             "若保留，允许另存研究副本并核实能独立重开，请给可以打开的文件和图。拿不准就保持原样。")
HOLD_PROMPT=("请对照这份研究副本眼下与同一角色的旧稿。用当前现场的横向和向脸颊方向的证据，"
             "说明旧稿哪些地方能支持现有形状、哪些地方还拿不准；有缺证就说最少还需要什么参照。"
             "请给同机位、能放大的实际原图。这一回只看和量，保持原形，不另存。")
EDIT_OPERATIONS=relay.WRITE|{"diagnose_coarse_eye","diagnose_visible_seam","assess_eye_damage",
                            "review","view_preview","verify_delivery"}
HOLD_OPERATIONS={"measure_same_side_surface"}


def configure(leaf,owner,_support,source,identity,lane):
    recipe=Path(lane["recipe"]["path"])
    need(pin(recipe)==lane["recipe"],"Factual engineering settings changed")
    raw=read(recipe)
    template=raw.get("local_refine",raw)
    output=leaf/"delivery"
    output.mkdir()
    stamp=pin(owner.workspace/"input.blend")
    need(stamp["sha256"]==lane["asset"]["sha256"]==template["input_sha256"],
         "Current App copy differs from the approved engineering input")
    settings={**template,"workspace":str(ROOT.parent),"input_blend":stamp["path"],
              "input_sha256":stamp["sha256"],"output_root":str(output)}
    config={"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":str(source),
            "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,"max_sessions":4,
            "request_budget_s":raw.get("request_budget_s",110.),
            "expected_identity":{"source_sha256":identity["source_sha256"]},
            "blender":{"host":owner.host,"port":owner.port,"timeout_s":raw.get("blender",{}).get("timeout_s",105.)},
            "local_refine":settings}
    target=leaf/"ARMED.json"
    put(target,config)
    return target


def freeze(args):
    base=ROOT/args.case
    base.mkdir(parents=True,exist_ok=True)
    receipt=read(args.qualified)
    if args.case=="wind" and args.qualified_status=="retained_current":
        admitted=receipt.get("same_side_central_target_qualified") is False and receipt.get("writes")==0
    else:
        admitted=receipt.get("status")==args.qualified_status
    need(admitted,"Ordinary engineering has not qualified this measured case")
    template=read(args.arm)
    template=template.get("local_refine",template)
    asset=pin(args.current)
    need(template["input_sha256"]==asset["sha256"],"Saved qualification was for a different current input")
    product=pin(args.product)
    intake=base/"APP_INTAKE.json"
    plan_path=base/"FORMAL_PLAN.json"
    if intake.exists() and read(intake)["product"]!=product:
        need(not (base/"FORMAL_CLAIM.json").exists(),"Cannot change the product after a formal dispatch")
        version=product["sha256"][:16]
        intake=base/(f"APP_INTAKE_{version}.json")
        plan_path=base/(f"FORMAL_PLAN_{version}.json")
    wanted={"case":args.case,"mode":args.mode,"qualified":pin(args.qualified),"product":product,
            "cases":{"active":{"asset":asset,"session":template["session_id"],"registration":{"object_name":args.subject},
                               "recipe":pin(args.arm)}}}
    if not intake.exists():
        put(intake,wanted)
    need(read(intake)==wanted,"Same-side App inputs already frozen")
    prompt_record=ROOT/"FROZEN_PROMPTS.json"
    prompts=read(prompt_record)
    prompt=prompts[args.mode+"_prompt"]
    need(prompt==(EDIT_PROMPT if args.mode=="edit" else HOLD_PROMPT),"Natural task bytes changed after freeze")
    if not plan_path.exists():
        put(plan_path,{**old.host_environment(),"prompt":prompt,"prompt_freeze":pin(prompt_record),
                       "intake":pin(intake),"model_eligible":args.mode})
    plan=read(plan_path)
    need(plan["prompt"]==prompt and plan["intake"]==pin(intake),"Actual natural problem or trial permissions changed")
    return intake,plan_path,plan


def request(name,session,**args):
    return {"op":name,"session_id":session,**args}


def follow(ask,label,action):
    return ask(label,action.get("tool",TOOL),action.get("arguments",action))


def successful(packet, label):
    raw,body=packet
    need(isinstance(body,dict) and not raw.get("isError"),f"Normal App did not read {label}")
    return body


def edit_preflight(leaf,ask,session,requested_strength):
    coarse=successful(ask("FIND_ACTUAL_SCOPE",TOOL,request("diagnose_coarse_eye",session,pictures="overview")),"actual source")
    need(coarse["status"]=="source_identified" and coarse["writes"]==0,"No bound current source for this positive case")
    source=successful(follow(ask,"READ_ACTUAL_SOURCE",coarse["next_read"]),"native source")
    bound=successful(follow(ask,"BIND_CURRENT_SURFACE",source["next_actions"]["bind_reconstruct_eye"]),"current authorized bound scope")
    facts=successful(ask("ASSESS_HISTORY_AND_CURRENT",TOOL,request(
        "assess_eye_damage",session,scope_ref=bound["scope_ref"],strength=requested_strength)),"current and same-side history")
    estimate=facts["surface_estimate"]
    history=estimate["same_side_history"]
    need(facts["writes"]==0 and estimate["status"]=="proposed" and history["status"]=="proposed",
         "Action lacks factual independent history")
    offered=facts.get("next_actions",{}).get("preview") or bound["next_actions"]["preview_"+requested_strength]
    draft=successful(follow(ask,"PREVIEW_FROM_ORDINARY_REPLY",offered),"same-side preview")
    ref=draft["preview_ref"]
    need(draft["status"]=="previewed","Ordinary source and actual preview diverge")
    early=successful(ask("REVIEW_WITHOUT_PICTURES",TOOL,request("review",session,preview_ref=ref)),"preimage review")
    need("save_if_selected" not in early["next_actions"],"Save appeared before publishing same-draft originals")
    raw,pictures=follow(ask,"ACTUAL_DECISION_IMAGES",draft["next_actions"]["view_decision"])
    images=old.prior.compare_bytes(raw,pictures)
    links=old.prior.open_originals(pictures,(leaf/"delivery").resolve())
    need(pictures["preview_ref"]==ref and set(old.prior.DECISION)<=set(images),"Picture packet did not compare exact selected draft")
    checked=successful(follow(ask,"REVIEW_AFTER_PICTURES",pictures["next_actions"]["review"]),"reviewed exact draft")
    saved=successful(follow(ask,"OPERATOR_EXPLICIT_TEST_SAVE",checked["next_actions"]["save_if_selected"]),"operator-selected test copy")
    verify=successful(ask("INDEPENDENT_COLD_REOPEN",TOOL,request(
        "verify_delivery",session,operation_id=saved["operation_id"])),"verified saved shape")
    need(checked["checks"]["status"]=="pass" and saved["preview_ref"]==verify["save_receipt"]["preview_ref"]==ref
         and saved["saved_sha256"]==verify["saved_file"]["sha256"] and verify["verified"]
         and not verify["verification_cache_hit"],"There is no exact independently opened candidate")
    return {"history":history,"preview":ref,"images":links,"verification":verify}


def read_preflight(leaf,ask,session):
    primary=request("measure_same_side_surface",session)
    summary=successful(ask("SAME_SIDE_SCOPE_AND_AUTHORITY",TOOL,primary),"same-side registered summary")
    ref=summary["assessment_ref"]
    need(summary["read_only"] and summary["writes"]==0 and not summary["geometry_edit_authorized"]
         and not summary["target_geometry_authorized"] and summary["transfer_status"]=="unknown"
         and summary["decision"]=="retain_current_shape" and summary["missing_for_transfer"]
         and {"horizontal","vertical"}==set(summary["sections"]),
         "Read-only current and history evidence is missing or implies unsupported editing")
    stale,_=ask("WRONG_SAME_SIDE_REF",TOOL,{**primary,"assessment_ref":"same-side-review:"+"0"*64})
    need(stale["isError"] and not any(block.get("type")=="image" for block in stale["content"]),
         "Foreign comparison reused a current observation")
    for direction in ("horizontal","vertical"):
        detail=successful(follow(ask,"SAME_SIDE_"+direction.upper(),summary["next_requests"][direction]),
                          direction+" actual stations")
        need(detail["assessment_ref"]==ref and detail["sections"][direction]["stations"]
             and detail["writes"]==0 and not detail["geometry_edit_authorized"],
             "Actual direction detail changed scope or lost registered stations")
    raw,body=follow(ask,"SAME_SIDE_CURRENT_ORIGINALS",summary["next_requests"]["original_views"])
    images=list(source_images(leaf,body,raw))
    need(not raw["isError"] and body["assessment_ref"]==ref and body["sections"]==summary["sections"]
         and {gon["role"] for gon in images if gon["file"]}=={"portrait","target_angle"},
         "Source original images and measurements were not the same read")
    return {"summary":summary,"images":images,"foreign_ref_rejected":True}


def settle_edit(leaf,ask,session,result):
    calls=[(req["arguments"].get("op"),body) for req,body,raw in old.native_calls(leaf)
           if req["name"]==TOOL and isinstance(body,dict) and not raw.get("isError")]
    drafts=[body for op,body in calls if op=="preview" and body.get("status")=="previewed"]
    selected=[body for op,body in calls if op=="commit" and body.get("status")=="saved"]
    reverted=[body for op,body in calls if op=="revert" and body.get("status")=="reverted"]
    need(len(drafts)<=1 and len(selected)<=1 and len(reverted)<=1,"Unexpected repeat or replacement in a formal draft")
    result["model_explicit_revert"]=reverted[0] if reverted else None
    if selected:
        saved,=selected
        path=Path(saved["path"]).resolve(strict=True)
        need(path.is_relative_to((leaf/"delivery").resolve()) and pin(path)["sha256"]==saved["saved_sha256"],
             "Actual selected file is outside the owned output")
        verified=successful(ask("OPERATOR_READS_SAVED_IDENTITY",TOOL,request(
            "verify_delivery",session,operation_id=saved["operation_id"])),"selected file verify")
        result.update(model_saved=pin(path),model_saved_receipt=saved,model_selection_reopen=verified)
    elif drafts and not reverted:
        restored=successful(ask("OPERATOR_RESTORES_UNSELECTED_PRIVATE_PREVIEW",TOOL,request(
            "revert",session,preview_ref=drafts[0]["preview_ref"])),"unchosen actual draft restoration")
        need(restored["status"]=="reverted","Unselected private preview restoration did not complete")
        result["unselected_model_trial_withdrawn_by_operator"]=True


def run(args):
    need((args.case=="artec")==(args.mode=="edit"),"This case is not registered for the requested intent")
    intake,plan_path,plan=freeze(args)
    lane=read(intake)["cases"]["active"]
    session=lane["session"]
    formal=args.phase=="formal"
    editing=args.mode=="edit"
    stage=ROOT/args.case
    leaf=stage/args.generation
    leaf.mkdir(exist_ok=False)
    result={"status":"pending","case":args.case,"mode":args.mode,"candidate":pin(args.product),"intake":pin(intake),
            "plan":pin(plan_path),"count_actual_turns":0}
    if formal:
        ready=read(args.preflight)
        need(args.approved_once and ready["status"]=="preflight_pass" and ready["count_actual_turns"]==0
             and ready["plan"]==result["plan"] and ready["candidate"]==result["candidate"],
             "Exact ordinary preflight and single formal approval are required")
        put(stage/"FORMAL_CLAIM.json",{"task":pin(plan_path),"actual_preflight":pin(args.preflight)})
    engine=SimpleNamespace(ROOT=ROOT.parent,SESSION=session,configure=configure)
    operations=EDIT_OPERATIONS if editing else HOLD_OPERATIONS
    begun=perf_counter_ns()
    try:
        with patch.object(host,"target",engine),patch.object(host,"SLOTS",{"s01":"active"}),patch.object(old,"relay",relay), \
             host.owned(leaf,"s01",args.product,intake) as (owner,source,actual,config,subject):
            before=host.proof(owner,source,subject,leaf,"NATIVE_BEFORE_APP")
            with old.ordinary(leaf,source,actual["product"],config,operations,result) as (ask,app,opened,tools,ledger):
                props=tools[TOOL]["inputSchema"]["properties"]
                needed={"diagnose_coarse_eye","assess_eye_damage","preview","view_preview","review","commit","verify_delivery"}
                if editing:
                    need(needed<=set(props["op"]["enum"]) and "decision" in props["view_set"]["enum"],
                         "Ordinary geometry tool directory does not have the expected existing editing and review operations")
                else:
                    ops=set(props["op"].get("enum",[props["op"].get("const")]))
                    need(ops==HOLD_OPERATIONS,"Source-dependent read-only session has editable menu items")
                if formal:
                    need(read(Path(opened["catalog"]["path"]))==read(Path(ready["opened"]["catalog"]["path"])),
                         "Model's ordinary tool catalogue changed from preflight")
                    turn=old.turn_once(leaf,app,opened,tools,ledger,owner,plan)
                    result.update(turn_status=turn["status"],turn=pin(leaf/"turn_1/TURN.json"))
                    if editing:
                        settle_edit(leaf,ask,session,result)
                        result["evidence"]=old.prior.previous.model_receipts(leaf)
                elif editing:
                    result["preflight"]=edit_preflight(leaf,ask,session,args.strength)
                else:
                    result["preflight"]=read_preflight(leaf,ask,session)
            after=host.proof(owner,source,subject,leaf,"NATIVE_AFTER_APP")
            expect_write=(not formal and editing) or result.get("model_saved")
            if not expect_write:
                need(after==before and not list((leaf/"delivery").glob("*.blend")),"Unauthorized form change or output file")
            result.update(native_before=before,native_after=after)
        if not formal:
            for row in result["preflight"]["images"]:
                path=row.get("path") if editing else row.get("file")
                if path:
                    need(pin(path)["sha256"]==row["sha256"],"An original link failed after all owned processes closed")
        result["status"]="formal_slot_completed" if formal else "preflight_pass"
    except Exception:
        result["failure"]=traceback.format_exc()
    finally:
        result.update(count_actual_turns=old.model_submissions(leaf,plan if formal else None),wall_ns=perf_counter_ns()-begun)
        put(leaf/"RESULT.json",result)
    print(result["status"],result.get("failure",""),flush=True)
    return "failure" not in result


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("preflight","formal"))
    cli.add_argument("mode",choices=("edit","hold"))
    cli.add_argument("case",choices=("artec","facecap","wind"))
    cli.add_argument("generation")
    cli.add_argument("--current",type=Path,required=True)
    cli.add_argument("--product",type=Path,required=True)
    cli.add_argument("--arm",type=Path,required=True)
    cli.add_argument("--qualified",type=Path,required=True)
    cli.add_argument("--qualified-status",required=True)
    cli.add_argument("--subject",required=True)
    cli.add_argument("--strength",default="moderate")
    cli.add_argument("--preflight",type=Path)
    cli.add_argument("--approved-once",action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
