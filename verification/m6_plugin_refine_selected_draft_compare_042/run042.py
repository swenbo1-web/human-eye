"""Exercise actual selected-draft replacement using one original ordinary scope."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
import traceback

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_visible_support_041"))
import run041 as prior

P,PREV=prior.P,prior.PREV
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-DRAFT-COMPARE-042")
PAST=prior.ROOT
A="51ec9456fa736a6e520dfdedf0bacfa5be3fa341"
PARENT="521c8d9f5c6a09fc9bc6ac9b145cdcbb1c141110"
DESIGN="fe2abc2ca84f68e3c4e1be958f71e677b74c6d28"
CONTRACT=DESIGN+":docs/M6_PLUGIN_REFINE_SELECTED_DRAFT_COMPARE_042_TASK.md"
BLOB="9570d39f0844d129599b2465e6241ecc27fa9d8c"
FROZEN=ROOT/"intake/FROZEN.json"
SESSION="local-refine-042"
SEQUENCE={"forward":("subtle","light"),"reverse":("light","subtle")}
read,put,pin,checked,need,now=prior.read,prior.put,prior.pin,prior.checked,prior.need,prior.now
BASE,REPAIR,TOOL=prior.BASE,prior.REPAIR,prior.TOOL


def git(args):
    return subprocess.check_output(["git",*args],cwd=HERE.parents[1])


def freeze():
    need(git(["rev-parse",CONTRACT]).decode().strip()==BLOB,"Wrong planning contract")
    old=read(PAST/"intake/FROZEN.json")
    FROZEN.parent.mkdir(parents=True,exist_ok=False)
    held={}
    for dose in ("subtle","light"):
        source=PAST/"engineering/candidate_001"/("wind_open_"+dose)
        held[dose]={"source_native":pin(source/"NATIVE_BEFORE.npz"),
                   "actual_trial":pin(source/"NATIVE_TRIAL.npz"),
                   "cold":pin(source/"cold_scene/NATIVE.npz"),
                   "case":pin(source/"CASE.json"),"independent":pin(PAST/"independent"/("WIND_"+dose.upper()+".json"))}
    put(FROZEN,{"cycle":ROOT.name,"contract":CONTRACT,"contract_blob":BLOB,"implementation_base":PARENT,
        "stock_product":A,"old_041_inventory":pin(PAST/"RAW_INVENTORY.json"),"assets":old["assets"],
        "registered_fixture":old["registered_fixture"],"frozen_041_doses":held,"directions":SEQUENCE,
        "order":["forward","reverse","occlusion","external"],"limits":old["limits"],
        "same_support_scope_required":True,"render_from_source_only_if_original_route":True,
        "tolerance_for_compared_sag_mm":.008,"extra_shapes":0,"model_sessions":0,"deployment":False})


def init():
    P.ROOT,P.INTAKE,P.CONTRACT,P.A,P.SESSION=ROOT,FROZEN,CONTRACT,A,SESSION
    P.CASE_NAMES={"wind_open_subtle":("wind","open","subtle"),
                  "wind_front_subtle":("wind","front","subtle")}
    P.bind_support()


def rpc_call(rpc,leaf,tag,op,*,status=None,**args):
    return PREV.edit(rpc,leaf,tag,op,status=status,**args)


def refused(packet):
    body,wire=packet
    need(wire["isError"] or body.get("status") in ("no_repair","unknown","awaiting_visual_review"),
         "Invalid old identity became an accepted trial or publication")
    return body


def current(owner,leaf,tag,reg):
    return BASE.probe(owner,leaf,tag,reg["object_name"])


def snapshot(info,leaf,tag,dose):
    path=PREV.capture_native(info["owner"],leaf,tag,info["registration"])
    archive=checked(read(FROZEN)["frozen_041_doses"][dose]["actual_trial"])
    with np.load(archive,allow_pickle=False) as a, np.load(path,allow_pickle=False) as b:
        need(all(np.array_equal(a[k],b[k]) for k in ("local","matrix","triangles","world")),
             "041 current authorized dose differs in exact native arrays")
    geometry=PREV.geometry(leaf,info["registration"],path)
    need(geometry["moved_vertices"]==57 and not geometry["protection_broken"]
         and not geometry["nonpositive_orientation_triangles"] and not geometry["degenerate_orientation_triangles"],
         "Reference fit or protection changed")
    return {"array":pin(path),"motion":geometry}


def bind(rpc,leaf,info):
    source,_=PREV.observed(rpc,leaf,info["registration"],tag="CURRENT_ORIGINAL_SOURCE")
    return rpc_call(rpc,leaf,"ORDINARY_BIND","bind",status="bound",
                    **BASE.scope_request(source["region_ref"],info["registration"]))[0]


def plan(rpc,leaf,tag,scope,dose):
    return rpc_call(rpc,leaf,tag,"plan_visible_lift",scope_ref=scope["scope_ref"],strength=dose)


def accept_offer(rpc,leaf,tag,packet,scope,dose,expected_base):
    need(packet.get("status")=="visible_lift_plan","No ordinary scoped plan for this actual draft")
    proof=packet["visible_support"]
    need(proof["basis_preview_ref"]==expected_base and packet["writes"]==0 and
         packet["trial_attempt_consumed"] is False,"Plan detached or consumed a trial")
    offered=packet["next_actions"]["preview_visible_only"]
    need(offered=={"tool":TOOL,"arguments":{"op":"preview","session_id":SESSION,
        "scope_ref":scope["scope_ref"],"edit":"lift_dent","direction":"surface_outward",
        "strength":dose,"visible_lift_plan_ref":packet["plan_ref"]}},
        "The offered, explicit authorized request changed identity or strength")
    return PREV.tool(rpc,leaf,tag,offered["tool"],offered["arguments"])


def review(rpc,leaf,tag,draft):
    body,_=rpc_call(rpc,leaf,tag,"review",preview_ref=draft["preview_ref"],profile_detail="summary",status="reviewed")
    need(PREV.prior.protected(body["checks"]),"Current ordinary review failed original safety gate")
    proof=body["local_profile"]
    need(proof["binding"]["preview_ref"]==draft["preview_ref"] and
         proof["binding"]["current_geometry_sha256"]==draft["evaluated_geometry_sha256"] and
         proof["writes"]==0 and proof["reference_target_depth_mm"] is None,"Wrong registered profile identity or authority")
    need(all(q["status"]=="unknown" for key,q in proof["sections"].items() if key.startswith("vertical")),
         "Vertical unknown lost")
    return body


def views(rpc,leaf,tag,draft):
    body,wire=rpc_call(rpc,leaf,tag,"view_preview",preview_ref=draft["preview_ref"],
                       view_set="complete",status="preview_view")
    payload=PREV.prior.capture(wire,leaf/(tag+"_PNG"),body,draft)
    return {"wire":pin(leaf/(tag+".json")),"meta":payload}


def exact_pics(a,b):
    return {k:(v["sha256"],v["camera"]) for k,v in a["meta"].items()}=={
        k:(v["sha256"],v["camera"]) for k,v in b["meta"].items()}


def run_lane(parent,key,arm):
    leaf=parent/key
    started=now()
    result={"status":"failed","arm":arm,"case":key}
    try:
        slot="wind_front_subtle" if key=="occlusion" else "wind_open_subtle"
        with PREV.slot(slot,leaf,arm=arm) as info:
            reg=info["registration"]
            family,mode,_=P.CASE_NAMES[slot]
            fixture=P.plate(family,mode)
            witness=P.qa_layer(info,leaf,"FIRST_LAYER_CONTROL",fixture,install=True)
            P.check_setup(witness,reg,mode)
            with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
                scope=bind(rpc,leaf,info)
                if key=="occlusion":
                    reply=refused(plan(rpc,leaf,"FOREGROUND_PLAN",scope,"subtle"))
                    need(not reply.get("plan_ref") and current(info["owner"],leaf,"FOREGROUND_UNCHANGED",reg)==info["before"],
                         "Occluded scope received an opt-in trial or moved")
                    result["status"]="occlusion_refused"
                else:
                    first,second=SEQUENCE.get(key,SEQUENCE["forward"])
                    p1,_=plan(rpc,leaf,"FIRST_READONLY_PLAN",scope,first)
                    first_draft,_=accept_offer(rpc,leaf,"FIRST_VISIBLE_PREVIEW",p1,scope,first,None)
                    need(first_draft["status"]=="previewed","First valid ordinary lift did not execute")
                    before_followup=current(info["owner"],leaf,"FIRST_NATIVE_PROBE",reg)
                    first_native=snapshot(info,leaf,"first",first)
                    first_view=views(rpc,leaf,"FIRST_COMPLETE_VIEW",first_draft)
                    first_review=review(rpc,leaf,"FIRST_ORDINARY_REVIEW",first_draft)
                    result.update(first=first_draft, first_view=first_view, first_review=first_review, first_native=first_native)
                    p2,wire=plan(rpc,leaf,"SECOND_READONLY_PLAN",scope,second)
                    result["second_plan"]=p2
                    need(current(info["owner"],leaf,"STATE_AFTER_SECOND_PLAN",reg)==before_followup,
                         "Planning changed existing good draft")
                    if wire["isError"] or p2.get("status")!="visible_lift_plan":
                        result["status"]="second_plan_refused"
                    else:
                        if key=="external":
                            frame,sub=reg["frame"]
                            BASE.gui_qa(info["owner"],"EXTERNAL_FRAME",f"import bpy\nbpy.context.scene.frame_set({frame+1})\n",leaf)
                            try:
                                reply=refused(accept_offer(rpc,leaf,"OLD_PROPOSAL_AFTER_FRAME",p2,scope,second,first_draft["preview_ref"]))
                                result["external_refusal"]=reply
                            finally:
                                BASE.gui_qa(info["owner"],"POSE_RESTORE",f"import bpy\nbpy.context.scene.frame_set({frame},subframe={sub})\n",leaf)
                            need(current(info["owner"],leaf,"EXTERNAL_REFUSE_PRESERVES_SELECTED",reg)==before_followup,
                                 "Stale plan altered existing shape/key or selection")
                            result["status"]="external_refused"
                        else:
                            draft,wire=accept_offer(rpc,leaf,"SECOND_VISIBLE_PREVIEW",p2,scope,second,first_draft["preview_ref"])
                            result["second"]=draft
                            if wire["isError"] or draft.get("status")!="previewed":
                                result["status"]="second_preview_refused"
                                need(current(info["owner"],leaf,"FAILED_SECOND_KEPT_FIRST",reg)==before_followup,
                                     "Refused second draft did not keep current selected shape")
                            else:
                                second_native=snapshot(info,leaf,"second",second)
                                after=current(info["owner"],leaf,"SECOND_NATIVE_PROBE",reg)
                                second_view=views(rpc,leaf,"SECOND_COMPLETE_VIEW",draft)
                                second_review=review(rpc,leaf,"SECOND_ORDINARY_REVIEW",draft)
                                again=review(rpc,leaf,"SECOND_REPEATED_REVIEW",draft)
                                second_again=views(rpc,leaf,"SECOND_REPEATED_VIEW",draft)
                                need(second_review["local_profile"]["sections"]==again["local_profile"]["sections"]
                                     and exact_pics(second_view,second_again)
                                     and after==current(info["owner"],leaf,"AFTER_REPEATED_READS",reg),
                                     "Read-only review and repeated pictures changed their source")
                                refused(rpc_call(rpc,leaf,"FIRST_REF_IS_NOT_CURRENT","review",preview_ref=first_draft["preview_ref"],
                                                profile_detail="summary"))
                                undone,_=rpc_call(rpc,leaf,"REVERT_SECOND","revert",preview_ref=draft["preview_ref"],status="reverted")
                                need(current(info["owner"],leaf,"FIRST_EXACT_AFTER_REVERT",reg)==before_followup,
                                     "Revert lost selected key, native coordinates or weight")
                                first_back=review(rpc,leaf,"RESTORED_FIRST_ORDINARY_REVIEW",first_draft)
                                first_pics=views(rpc,leaf,"RESTORED_FIRST_COMPLETE_VIEW",first_draft)
                                need(first_back["local_profile"]["sections"]==first_review["local_profile"]["sections"]
                                     and exact_pics(first_view,first_pics),"Restored first reference points to different proof or image")
                                refused(rpc_call(rpc,leaf,"REVERTED_SECOND_REF_EXPIRED","review",
                                     preview_ref=draft["preview_ref"],profile_detail="summary"))
                                result.update(second_native=second_native,second_view=second_view,second_review=second_review,
                                      repeated_review=again,restored_review=first_back,restored_view=first_pics,revert=undone,
                                      matched_first_after_revert=True,status="two_actual_drafts")
                need(not list((leaf/"delivery").glob("*.blend")),"Read-only comparison published a new product")
    except Exception:
        result.update(status="failed",error=traceback.format_exc())
        print(result["error"],flush=True)
    finally:
        result["wall_ns"]=now()-started
        leaf.mkdir(parents=True,exist_ok=True)
        put(leaf/"CASE.json",result)
        print(arm,key,result["status"],flush=True)
    return result


def drive(arm,generation,lanes):
    out=ROOT/"engineering"/generation
    out.mkdir(parents=True,exist_ok=False)
    status={}
    for key in lanes:
        row=run_lane(out,key,arm)
        status[key]={"status":row["status"],"case":pin(out/key/"CASE.json")}
    put(out/"RESULT.json",{"arm":arm,"lanes":status,"model_sessions":0,"saved_products":0})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="op",required=True)
    modes.add_parser("freeze")
    stage=modes.add_parser("export")
    stage.add_argument("arm",choices=("A","B"));stage.add_argument("commit")
    job=modes.add_parser("run")
    job.add_argument("arm",choices=("A","B"));job.add_argument("generation")
    job.add_argument("lanes",nargs="+",choices=("forward","reverse","occlusion","external"))
    opt=parser.parse_args()
    init()
    if opt.op=="freeze":
        freeze()
    elif opt.op=="export":
        PREV.export(opt.arm,opt.commit)
    else:
        drive(opt.arm,opt.generation,opt.lanes)
