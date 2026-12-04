"""Qualify a held-out current-only face in the ordinary App and optionally ask it once."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from harness075 import ROOT, TOOL, host, host_environment, model_submissions, need, ordinary, pin, put, read, turn_once
from audit075 import source_images


OP="assess_surface_target"
OPERATIONS={OP}
CASES={"artec","lee_perry_smith"}
PROMPT=("请检查这份研究副本眼下这一小片皮肤，看看能不能判断它比同层周围该有的走势更凹。"
        "请用当前现场的横向和朝脸颊方向的证据，说清哪一段有把握、哪一段先别动，"
        "并给我能放大的正面和斜侧原图。先只看和量，不改形，不另存。")


def configure(leaf, owner, support, source, runtime, lane):
    case=Path(lane["public_registration"]["path"])
    calibration_path=Path(lane["calibration"]["path"])
    need(pin(case)==lane["public_registration"] and pin(calibration_path)==lane["calibration"],
         "The trusted current setup changed")
    lookup=read(case)
    calibration=read(calibration_path)
    if "calibration" in calibration:
        calibration=calibration["calibration"]
    signature=sha256(json.dumps(calibration,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    output=leaf/"delivery"
    output.mkdir()
    frozen=pin(owner.workspace/"input.blend")
    field={"observation":lookup["observation"],**lookup["chart"],
           "calibration":calibration,"calibration_sha256":signature}
    config={"schema_version":"1.0","enabled":True,"observe_on_prompt":False,"project_root":str(source),
            "state_file":str(leaf/"STATE.json"),"audit_file":str(leaf/"AUDIT.jsonl"),"quad_size":128,"max_sessions":4,
            "request_budget_s":110.,"expected_identity":{"source_sha256":runtime["source_sha256"]},
            "blender":{"host":owner.host,"port":owner.port,"timeout_s":105.},
            "local_refine":{"workspace":str(ROOT.parent),"session_id":lane["session"],"input_blend":frozen["path"],
                            "input_sha256":frozen["sha256"],"output_root":str(output),"registration":{},
                            "surface_target":field}}
    target=leaf/"ARMED.json"
    put(target,config)
    return target


def intake(identifier, case_folder, calibration, expected):
    asset=case_folder/"CURRENT.blend"
    reg=case_folder/"REGISTRATION.json"
    packet=case_folder/"PACKET.json"
    current=read(packet)
    native=read(reg)
    need(identifier in CASES and current["copy"]==pin(asset)
         and current["subject"]==native["observation"]["object_name"] and current["same_pose"]==native["observation"]["frame"],
         "Held current geometry, pose or observation is not the admitted one")
    wanted={"cases":{"target":{"asset":pin(asset),"registration":{"object_name":current["subject"]},
                               "public_registration":pin(reg),"calibration":pin(calibration),
                               "case_packet":pin(packet),"session":"local-target-075"}},"expected_target_status":expected}
    frozen=ROOT/identifier/"APP_INTAKE.json"
    frozen.parent.mkdir(parents=True,exist_ok=True)
    if not frozen.exists():
        put(frozen,wanted)
    need(read(frozen)==wanted,"The pre-registered App input cannot change")
    return frozen


def equivalent(body):
    return {key:body[key] for key in ("status","assessment_ref","source_object","source_geometry_sha256","source_pose",
                                     "armed_source_file_sha256","calibration_sha256","scene_packet_sha256",
                                     "target_status","native_coverage","estimators","basis","writes",
                                     "protected_and_other_layers_writable","geometry_edit_authorized")}


def preflight(leaf, ask, session, expected):
    call={"op":OP,"session_id":session}
    raw, frozen=ask("ORDINARY_SUMMARY",TOOL,call)
    registration=read(leaf/"ARMED.json")["local_refine"]
    trusted=registration["surface_target"]
    need(not raw["isError"] and frozen["status"]=="assessed"
         and frozen["armed_source_file_sha256"]==registration["input_sha256"]
         and frozen["calibration_sha256"]==trusted["calibration_sha256"]
         and frozen["source_pose"]==trusted["observation"]["frame"]
         and frozen["source_object"]==trusted["observation"]["object_name"]
         and frozen["target_status"]==expected and not frozen["geometry_edit_authorized"]
         and frozen["writes"]==0 and frozen["protected_and_other_layers_writable"] is False
         and not frozen["section_points"] and not frozen.get("images"),"No honest read-only target summary")
    ref=frozen["assessment_ref"]
    raw, repeated=ask("ORDINARY_SAME_STAGE",TOOL,{**call,"assessment_ref":ref})
    need(not raw["isError"] and equivalent(frozen)==equivalent(repeated),"Same draft changed its evidence or orientation")
    raw, foreign=ask("FOREIGN_TARGET_REFERENCE",TOOL,{**call,"assessment_ref":"skin-target:"+"0"*64})
    need(raw["isError"] and "surface_target_assessment_expired_rescan" in foreign["error"]
         and "estimators" not in foreign and not any(block.get("type")=="image" for block in raw["content"]),
         "Foreign draft returned current geometry estimates")
    raw, photos=ask("ORDINARY_SECTIONS_AND_ORIGINALS",TOOL,frozen["next_requests"]["original_views"])
    images=list(source_images(leaf,photos,raw))
    need(not raw["isError"] and equivalent(frozen)==equivalent(photos)
         and {x["role"] for x in images if x["file"]}=={"target_angle","portrait"}
         and all({"h","v","p"}==set(rows) for rows in photos["section_points"].values()),
         "Actual original photos or directional sections are incomplete")
    out={"summary_ref":ref,"first_return":equivalent(frozen),"current_originals":images,
         "same_stage_exact":True,"foreign_rejected":True,
         "section_samples_by_method":{name:{key:len(rows) for key,rows in sections.items()}
                                      for name,sections in photos["section_points"].items()}}
    return out


def run(args):
    formal=args.phase=="formal"
    staged=intake(args.subject,args.case,args.calibration,args.expected)
    lane=read(staged)["cases"]["target"]
    product=args.product.resolve(strict=True)
    leaf=ROOT/args.subject/args.generation
    leaf.mkdir(parents=True,exist_ok=False)
    plan_file=ROOT/args.subject/"FORMAL_PLAN.json"
    if not plan_file.exists():
        put(plan_file,{**host_environment(),"prompt":PROMPT,"intake":pin(staged),"candidate":pin(product)})
    plan=read(plan_file)
    need(plan["intake"]==pin(staged) and plan["candidate"]==pin(product) and plan["prompt"]==PROMPT,
         "Image acceptance or prompt input changed")
    result={"status":"pending","phase":args.phase,"plan":pin(plan_file),"candidate":pin(product),
            "intake":pin(staged),"seen_models":0}
    if formal:
        old=read(args.preflight)
        need(args.approved_once and old["status"]=="preflight_pass" and old["seen_models"]==0
             and old["plan"]==result["plan"] and old["intake"]==result["intake"],"Ordinary qualification/approval missing")
        put(ROOT/args.subject/"FORMAL_CLAIM.json",{"prior":pin(args.preflight),"exact_task":pin(plan_file)})
    setup=SimpleNamespace(ROOT=ROOT.parent,SESSION=lane["session"],configure=configure)
    begun=perf_counter_ns()
    try:
        with patch.object(host,"target",setup),patch.object(host,"SLOTS",{"s01":"target"}), \
             host.owned(leaf,"s01",product,staged) as (owner,source,actual,config,subject):
            before=host.proof(owner,source,subject,leaf,"NATIVE_BEFORE_APP")
            with ordinary(leaf,source,actual["product"],config,OPERATIONS,result) as (ask,app,opened,tools,ledger):
                properties=tools[TOOL]["inputSchema"]["properties"]
                need(properties["op"]=={"const":OP} and properties["session_id"]=={"const":lane["session"]},
                     "Unexpected official tool operations or session")
                if formal:
                    previous=read(Path(old["opened"]["catalog"]["path"]))
                    need(read(Path(opened["catalog"]["path"]))==previous,"Actual model tool directory changed from zero-turn")
                    turn=turn_once(leaf,app,opened,tools,ledger,owner,plan)
                    result.update(turn_status=turn["status"],turn=pin(leaf/"turn_1/TURN.json"))
                else:
                    result["preflight"]=preflight(leaf,ask,lane["session"],args.expected)
            after=host.proof(owner,source,subject,leaf,"NATIVE_AFTER_APP")
            need(before==after and not list((leaf/"delivery").glob("*.blend")),"Read-only App changed current mesh or wrote a file")
            result.update(native_before=before,native_after=after)
        if not formal:
            files=result["preflight"]["current_originals"]
            need(all(pin(item["file"])["sha256"]==item["sha256"] for item in files if item["file"]),
                 "Actual link failed after App and Blender shutdown")
        result["status"]="formal_slot_completed" if formal else "preflight_pass"
    except Exception:
        result["failure"]=traceback.format_exc()
    finally:
        result.update(seen_models=model_submissions(leaf,plan if formal else None),wall_ns=perf_counter_ns()-begun)
        put(leaf/"RESULT.json",result)
    print(result["status"],result.get("failure",""),flush=True)
    return "failure" not in result


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("preflight","formal"))
    cli.add_argument("subject",choices=sorted(CASES))
    cli.add_argument("generation")
    cli.add_argument("case",type=Path)
    cli.add_argument("product",type=Path)
    cli.add_argument("calibration",type=Path)
    cli.add_argument("--expected",default="target_unknown_or_unneeded",
                     choices=("target_unknown_or_unneeded","conditional_inward_areas"))
    cli.add_argument("--preflight",type=Path)
    cli.add_argument("--approved-once",action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
