"""Verify ordinary confirmation binding, invalidation and retaining the current draft."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import traceback

import run041 as run

BASE,REPAIR,TOOL=run.BASE,run.REPAIR,run.TOOL
need,read,put,pin,now=run.need,run.read,run.put,run.pin,run.now


def chosen_plan(rpc,leaf,tag,scope,strength="subtle"):
    data,_=run.offer_plan(rpc,leaf,scope,strength,status="visible_lift_plan",tag=tag)
    return data


def readonly(rpc_leaf,info,leaf):
    config=deepcopy(read(info["cfg"]))
    del config["local_refine"]
    path=leaf/"READONLY_041.json"
    put(path,config)
    with REPAIR.r1.client(rpc_leaf,path,info["source"]["identity"]) as rpc:
        available=rpc.rpc("tools/list",{})["tools"]
        need(TOOL not in {row["name"] for row in available},"Read-only client received a writable local tool")
        source,_=run.PREV.observed(rpc,leaf,info["registration"],tag="READONLY_SOURCE")
        need(not source.get("next_actions"),"Read-only observation received an editing request")
        run.refusal(run.edit(rpc,leaf,"READONLY_NO_PLAN",run.PLAN,scope_ref="bad-scope",strength="subtle"))


def fresh_scope(rpc,leaf,info,suffix=""):
    source,_=run.PREV.observed(rpc,leaf,info["registration"],tag="LIFECYCLE_CURRENT"+suffix)
    return run.edit(rpc,leaf,"LIFECYCLE_BOUND"+suffix,"bind",
                    **BASE.scope_request(source["region_ref"],info["registration"]),status="bound")[0]


def stale(leaf):
    with run.owned("wind_open_subtle",leaf) as info:
        reg=info["registration"]
        readonly(leaf/"readonly",info,leaf)
        with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
            scope=fresh_scope(rpc,leaf,info)
            ref=run.current(info,leaf,"UNTOUCHED_SOURCE_BEFORE_PLANS")
            plans=[chosen_plan(rpc,leaf,f"PLAN_READ_{index+1}",scope) for index in range(4)]
            plan=plans[-1]
            need(run.current(info,leaf,"UNTOUCHED_SOURCE_AFTER_PLANS")==ref,"A plan wrote the template or geometry")
            request={**run.draft_args(scope,"subtle"),run.PLAN_FIELD:plan["plan_ref"]}
            run.refusal(run.edit(rpc,leaf,"FOREIGN_SESSION_NO_PREVIEW","preview",**{**request,"session_id":"not-this-041"}))
            run.refusal(run.edit(rpc,leaf,"OTHER_DOSE_NOT_AUTHORIZED","preview",**{**request,"strength":"light"}))
            run.no_publish(rpc,leaf,"PLAN_REF_ONLY","local-refine-preview:missing-041","041-plan")
            if plans[0]["plan_ref"]!=plan["plan_ref"]:
                run.refusal(run.edit(rpc,leaf,"SUPERSEDED_PROPOSAL_NO_PREVIEW","preview",
                            **{**request,run.PLAN_FIELD:plans[0]["plan_ref"]}))
            trial,_=run.edit(rpc,leaf,"ACTUAL_AFTER_FOUR_PLAN_READS","preview",status="previewed",**request)
            undone,_=run.edit(rpc,leaf,"REVERT_AFTER_FOUR_PLAN_READS","revert",
                             preview_ref=trial["preview_ref"],status="reverted")
            need(undone["base_evaluated_geometry_exact"] and
                 run.current(info,leaf,"FOUR_PLAN_CONFIRM_RESTORED")==ref,
                 "Read-only planning used the native attempt budget or revert lost base")
            scope=fresh_scope(rpc,leaf,info,"_AFTER_REVERT")
            fresh=chosen_plan(rpc,leaf,"BEFORE_FRAME_CHANGE_FRESH_PLAN",scope)
            request={**run.draft_args(scope,"subtle"),run.PLAN_FIELD:fresh["plan_ref"]}
            frame,subframe=reg["frame"]
            BASE.gui_qa(info["owner"],"CHANGE_ACTUAL_POSE",f"import bpy\nbpy.context.scene.frame_set({frame+1})\n",leaf)
            try:
                run.refusal(run.edit(rpc,leaf,"EXTERNAL_FRAME_EXPIRES_PLAN","preview",**request))
                run.no_publish(rpc,leaf,"MOVED_FRAME_NO_SAVE","local-refine-preview:no-trial","041-ext")
            finally:
                BASE.gui_qa(info["owner"],"RESTORE_ACTUAL_POSE",f"import bpy\nbpy.context.scene.frame_set({frame},subframe={subframe})\n",leaf)
            need(run.current(info,leaf,"UNCHANGED_AFTER_REJECTED_PLAN")==ref,"Stale plan changed native state")
    return {"read_only":True,"four_plan_reads_zero_write":True,"stale_proposal_failed":True,
            "retained_native_before":True,"owner_exit":pin(leaf/"OWNER_EXIT.json")}


def retained(leaf):
    with run.owned("wind_open_subtle",leaf) as info:
        reg=info["registration"]
        with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
            scope=fresh_scope(rpc,leaf,info)
            plan=chosen_plan(rpc,leaf,"ACTUAL_INITIAL_PLAN",scope)
            request={**run.draft_args(scope,"subtle"),run.PLAN_FIELD:plan["plan_ref"]}
            first,_=run.edit(rpc,leaf,"CHOSEN_GOOD_PREVIEW","preview",**request,status="previewed")
            good=run.current(info,leaf,"GOOD_STATE_BEFORE_NEXT")
            # Old token and unlicensed magnitude cannot alter the selected draft.
            run.refusal(run.edit(rpc,leaf,"SAME_TOKEN_CANNOT_RESUBMIT","preview",**request))
            run.refusal(run.edit(rpc,leaf,"UNAUTHORIZED_FOLLOWUP","preview",**{**request,"strength":"moderate"}))
            must_preserve=run.current(info,leaf,"GOOD_STATE_AFTER_NEXT")
            need(good==must_preserve,"Existing good draft or keys changed after refusal")
            run.edit(rpc,leaf,"ACTUAL_CURRENT_GOOD_VIEWS","view_preview",preview_ref=first["preview_ref"],
                     view_set="complete",status="preview_view")
            saved=BASE.commit_request(first,
                run.edit(rpc,leaf,"REVIEW_ORIGINAL_STILL_CURRENT","review",
                         preview_ref=first["preview_ref"],status="reviewed")[0],"041-stale-direct")
            # A real external geometry change after the actual accepted result invalidates this saved-preview identity.
            fixture=run.P.plate("wind","front")
            run.P.qa_layer(info,leaf,"EXTERNAL_PROJECTION_CHANGE",fixture,install=True)
            run.refusal(run.edit(rpc,leaf,"OLD_REAL_REVIEW_CANNOT_SAVE","commit",**saved))
            run.refusal(run.edit(rpc,leaf,"REPEATED_SAVE_IS_STILL_BLOCKED","commit",**saved))
            check,_=run.edit(rpc,leaf,"FAILED_SAME_OPERATION_LOOKUP","verify_delivery",
                             operation_id=saved["operation_id"])
            need(check.get("saved") is False and not list((leaf/"delivery").glob("*.blend")),
                 "External geometry was published with old authorization")
            need(run.current(info,leaf,"KEPT_GOOD_NATIVE_GEOMETRY")==good,
                 "Failure cleared the prior preview's base, key or geometry")
    return {"real_good_draft_preserved":True,"invalidated_save":True,"no_delivery":True,"owner_exit":pin(leaf/"OWNER_EXIT.json")}


def before_pictures(leaf):
    with run.owned("wind_open_subtle",leaf) as info:
        with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
            scope=fresh_scope(rpc,leaf,info)
            plan=chosen_plan(rpc,leaf,"EXACT_PLAN",scope)
            draft,_=run.edit(rpc,leaf,"ACTUAL_PREVIEW_NO_PICTURES_YET","preview",status="previewed",
                             **{**run.draft_args(scope,"subtle"),run.PLAN_FIELD:plan["plan_ref"]})
            before=run.current(info,leaf,"PRE_SAVE_DRAFT")
            review,_=run.edit(rpc,leaf,"ACTUAL_REVIEW_BEFORE_PICTURES","review",
                              preview_ref=draft["preview_ref"],status="reviewed")
            request=BASE.commit_request(draft,review,"041-no-delivered-pictures")
            denied,wire=run.edit(rpc,leaf,"DIRECT_SAVE_BEFORE_PICTURES","commit",**request)
            need(wire["isError"] or denied.get("status")=="awaiting_visual_review",
                 "Valid draft saved before same-draft official images")
            found,_=run.edit(rpc,leaf,"UNSAVED_SAME_OPERATION","verify_delivery",operation_id=request["operation_id"])
            need(found["saved"] is False and not list((leaf/"delivery").glob("*.blend")) and
                 run.current(info,leaf,"UNCHANGED_DRAFT_AFTER_NO_PICTURES_REFUSAL")==before,
                 "Real draft was saved or changed by missing-image refusal")
            reverted,_=run.edit(rpc,leaf,"RESTORE_BEFORE_PICTURES","revert",
                               preview_ref=draft["preview_ref"],status="reverted")
            need(reverted["base_evaluated_geometry_exact"] and
                 run.current(info,leaf,"FULL_BASE_RESTORED")==info["before"],"Exact initial mesh not restored")
    return {"real_draft_was_not_saved_before_publication":True,"reverted":True,
            "owner_exit":pin(leaf/"OWNER_EXIT.json")}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("stale","retained","before_pictures"))
    parser.add_argument("path",type=Path)
    args=parser.parse_args()
    run.init()
    result={"status":"fail","models":0}
    started=now()
    try:
        result.update({"stale":stale,"retained":retained,"before_pictures":before_pictures}[args.action](args.path))
        result["status"]="pass"
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        args.path.mkdir(parents=True,exist_ok=True)
        put(args.path/"RESULT.json",{**result,"wall_ns":now()-started})
    if result["status"]!="pass":
        raise SystemExit(1)


if __name__=="__main__":
    main()
