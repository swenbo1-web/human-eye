""" Exercise both registered intents through the real ordinary tool. """
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
from pathlib import Path
import traceback

import run039 as run
import numpy as np

BASE, REPAIR = run.BASE, run.REPAIR
read, pin, put, checked, need = run.read, run.pin, run.put, run.checked, run.need
ROOT, SESSION, TOOL = run.ROOT, run.SESSION, run.TOOL
SHAPES = ("subtle", "light")
HINTS = ("bind_repair_dent", "bind_lift_dent")


def mismatch(value, error):
    body, wire = value
    need(wire["isError"] and error in body.get("error", ""), f"Incorrect refusal: {body}")
    return body


def returned(body, key):
    result = body["next_actions"][key]
    need(result["tool"] == TOOL and result["arguments"]["session_id"] == SESSION, "Wrong action tool or session")
    return result["arguments"]


def same_native(before, after):
    with np.load(before, allow_pickle=False) as a, np.load(after, allow_pickle=False) as b:
        return all(np.array_equal(a[key], b[key]) for key in ("local", "world", "triangles", "matrix"))


def current_probe(info, leaf, mark):
    return BASE.probe(info["owner"], leaf, mark, info["registration"]["object_name"])


def bind_args(body, reg, goal):
    return {"op": "bind", "session_id": SESSION,
            **BASE.scope_request(body["region_ref"], reg), "goal": goal}


def directly(rpc, leaf, reg, mark, current, goal, arm):
    key = f"bind_{goal}"
    expected = bind_args(current, reg, goal)
    if arm == "B":
        need(returned(current,key) == expected, "Suggested bind did not use the exact current registered source")
    return run.tool(rpc, leaf, mark, TOOL, expected, status="bound")[0]


def assert_permitted_reply(body, reg, label):
    need(len(body["region_ref"]) == 8, f"{label} has an incomplete region")
    need(set(HINTS) <= body["next_actions"].keys(), f"{label} lacks both ordinary intents")
    for key, goal in zip(HINTS, ("repair_dent", "lift_dent"), strict=True):
        need(returned(body,key) == bind_args(body,reg,goal), f"{label} offered a different scope")


def image_refs(body):
    yield from (frame["image_ref"] for frame in body.get("frames", []) if "image_ref" in frame)
    for image in body.get("images", []):
        if "image_ref" in image:
            yield image["image_ref"]


def stop_controls(rpc, leaf, info, source):
    reg = info["registration"]
    before = info["before"]
    for mode, replace, error in (
        ("WRONG_SESSION", {"session_id":"private-other-039"}, "session_is_not_editable"),
        ("WRONG_LAYER", {"layer":"direct"}, "shape_key"),
        ("MISSING_PROTECTION", {"protect":[]}, "protection"),
    ):
        request = {**bind_args(source,reg,"lift_dent"), **replace}
        body = mismatch(run.tool(rpc,leaf,mode,TOOL,request),error)
        need(not body.get("next_actions"), f"{mode} promoted an invalid request to writable context")
    wrong_face = deepcopy(bind_args(source,reg,"lift_dent"))
    wrong_face["region_ref"]["source_triangle_indices"] = [reg["source_triangle"] + 1]
    body = mismatch(run.tool(rpc,leaf,"WRONG_NATIVE_FACE",TOOL,wrong_face),"region")
    need(not body.get("next_actions"), "Wrong source has an actionable replacement")
    frame, subframe = reg["frame"]
    BASE.gui_qa(info["owner"],"ALTER_FRAME",f"import bpy\nbpy.context.scene.frame_set({frame+1})\n",leaf)
    try:
        body = mismatch(run.tool(rpc,leaf,"STALE_FRAME_BIND",TOOL,bind_args(source,reg,"lift_dent")),"generation_changed")
        need(not body.get("next_actions"), "Old frame offered new editing permission")
        changed,_ = run.observed(rpc,leaf,reg,tag="WRONG_FRAME_CAPTURE")
        need(not changed.get("next_actions"), "Wrong frame got a new scope offer")
    finally:
        BASE.gui_qa(info["owner"],"RESTORE_FRAME",f"import bpy\nbpy.context.scene.frame_set({frame},subframe={subframe})\n",leaf)
    need(current_probe(info,leaf,"CONTROL_UNCHANGED") == before, "Binding controls changed the original")
    return run.observed(rpc,leaf,reg,tag="SOURCE_AFTER_FRAME")[0]


def physical(slot_id, parent, arm, *, blocked=False):
    label = f"{arm}_" + ("midgap" if blocked else run.row(slot_id)["family"])
    leaf = parent / label
    data = {"arm":arm,"family":run.row(slot_id)["family"],"condition":"midgap" if blocked else "open",
            "trials":{}, "status":"failed"}
    with run.slot(slot_id,leaf,arm=arm,condition=data["condition"]) as info:
        reg = info["registration"]
        with REPAIR.r1.client(leaf/"ordinary",info["cfg"],info["source"]["identity"]) as rpc:
            brief,_ = run.observed(rpc,leaf,reg,detail="brief",tag="BRIEF_SOURCE")
            source,_ = run.observed(rpc,leaf,reg,tag="FULL_SOURCE")
            before = info["before"]
            if arm == "B":
                for body,key in ((brief,"brief"),(source,"full")):
                    assert_permitted_reply(body,reg,key)
                if data["family"]=="wind" and not blocked:
                    with_img,_ = run.observed(rpc,leaf,reg,tag="SOURCE_WITH_IMAGE",image=True)
                    incomplete = bind_args(with_img,reg,"repair_dent")
                    del incomplete["layer"]
                    response = mismatch(run.tool(rpc,leaf,"ORIGINAL_MISSING_LAYER",TOOL,incomplete),
                                        "operation_arguments_invalid")
                    need("layer" in response["missing_fields"] or "layer" in response.get("argument_help",{}).get("missing_fields",[])
                         if "missing_fields" in response else "layer" in str(response), "Actual missing field not named")
                    missing_offered = response["next_actions"][HINTS[0]]["arguments"]
                    need(missing_offered == bind_args(with_img,reg,"repair_dent"), "Missing field guidance changes intent")
                    imgref = next(image_refs(with_img))
                    wrong = {**missing_offered,"evidence_ref":imgref}
                    wrong_response = mismatch(run.tool(rpc,leaf,"ORIGINAL_IMAGE_ID",TOOL,wrong),"evidence_must_match")
                    need(wrong_response["next_actions"][HINTS[0]]["arguments"] == missing_offered,
                         "Wrong image ID guidance misidentifies the source")
                    source = stop_controls(rpc,leaf,info,with_img)
            if data["family"]=="wind" and not blocked:
                bound = directly(rpc,leaf,reg,"BIND_AUTO",source,"repair_dent",arm)
                ret,_ = run.edit(rpc,leaf,"AUTO_DECISION","preview",status="no_repair",
                            scope_ref=bound["scope_ref"],edit="repair_dent",strength="light",direction="surface_outward")
                bad = mismatch(run.edit(rpc,leaf,"NO_CROSS_INTENT","preview",scope_ref=bound["scope_ref"],
                             edit="lift_dent",strength="light",direction="surface_outward"),"scope_or_intent_invalid")
                need(current_probe(info,leaf,"AUTO_STAYED_BEFORE") == before, "Automatic refusal moved native coordinates")
                if arm=="B":
                    data["no_repair"] = ret
                    lift = run.offer(rpc,leaf,"BIND_ACTUAL_LIFT_FROM_AUTO",ret,HINTS[1],status="bound")[0]
                else:
                    data["no_repair"] = ret
                    lift=directly(rpc,leaf,reg,"BIND_LIFT",source,"lift_dent",arm)
            else:
                lift=directly(rpc,leaf,reg,"BIND_LIFT",source,"lift_dent",arm)
            for strength in (("subtle",) if blocked else SHAPES):
                stem=strength.upper()
                request={"op":"preview","session_id":SESSION,"scope_ref":lift["scope_ref"],
                         "edit":"lift_dent","strength":strength,"direction":"surface_outward"}
                if arm=="B":
                    need(returned(lift,"preview_"+strength)==request,"Offer changed strength or intent")
                draft,_=run.tool(rpc,leaf,stem+"_TRIAL",TOOL,request,status="previewed")
                native=run.capture_native(info["owner"],leaf,strength,reg)
                diff=run.geometry(leaf,reg,native)
                need(diff["moved_vertices"] and not diff["protection_broken"] and
                     not diff["nonpositive_orientation_triangles"] and not diff["degenerate_orientation_triangles"],
                     "Real shape was empty, moved protected points or flipped a face")
                if arm=="B":
                    request={"op":"view_preview","session_id":SESSION,"view_set":"complete","preview_ref":draft["preview_ref"]}
                    need(returned(draft,"view_complete")==request,"Wrong offered draft view")
                    if strength=="subtle":
                        active,_=run.observed(rpc,leaf,reg,tag="ACTIVE_DRAFT_SOURCE")
                        need(not active.get("next_actions"), "Active draft observation offered a new binding")
                        body=mismatch(run.tool(rpc,leaf,"NO_CONFLICTING_ACTIVE_BIND",TOOL,
                                               bind_args(active,reg,"repair_dent")),"scope_in_use")
                        need(not body.get("next_actions"),"Live draft conflict offered editing authority")
                view,wire=run.edit(rpc,leaf,stem+"_FULL_PHOTOS","view_preview",view_set="complete",
                                   preview_ref=draft["preview_ref"],status="preview_view")
                images=run.prior.capture(wire,leaf/(strength+"_png"),view,draft)
                review_request={"op":"review","session_id":SESSION,"preview_ref":draft["preview_ref"],"profile_detail":"summary"}
                if arm=="B":
                    need(returned(view,"review")==review_request,"Review did not use same-draft numeric profile")
                review,_=run.tool(rpc,leaf,stem+"_LOCAL_REVIEW",TOOL,review_request,status="reviewed")
                need(run.prior.protected(review["checks"]), "Authoritative current protection did not pass")
                profile=review["local_profile"]
                need(profile["binding"]["preview_ref"]==draft["preview_ref"] and
                     profile["binding"]["current_geometry_sha256"]==draft["evaluated_geometry_sha256"] and
                     profile["writes"]==0 and profile["reference_target_depth_mm"] is None,
                     "Same-draft measurement detached or invented a healthy target")
                if blocked:
                    need(profile["sections"]["horizontal_radius_div_2"]["status"]=="unknown","Midgap promoted a broken line")
                else:
                    need(any(q["status"]=="measured" for q in profile["sections"].values()),
                         "Open current draft had no supported numeric shape")
                capture={"draft":draft,"review":review,"views":images,"motion":diff,"native":pin(native)}
                data["trials"][strength]=capture
                if arm=="B" and strength=="light" and not blocked:
                    selected,_=run.offer(rpc,leaf,"SAVE_CHOSEN",review,"save_if_selected",status="saved")
                    data["saved"]=selected
                else:
                    reverted,_ = run.edit(rpc,leaf,stem+"_REVERT","revert",preview_ref=draft["preview_ref"],status="reverted")
                    need(reverted["base_evaluated_geometry_exact"] and
                         current_probe(info,leaf,stem+"_REVERT_STATE")==before,
                         "Revert did not restore root state")
                    mismatch(run.edit(rpc,leaf,stem+"_REVERTED_REVIEW","review",preview_ref=draft["preview_ref"],
                                      profile_detail="summary"),"preview_reference_expired")
            if "saved" not in data:
                run.prior.no_write(leaf)
    if data.get("saved"):
        selected=data["trials"]["light"]
        delivery=run.cold_verify(leaf,info,data["saved"],selected["draft"],selected["review"])
        need(delivery["independent"]["status"]=="pass","Independent authored key/geometry failed")
        data["delivery"]=delivery
    data["status"]="pass"
    data["leaf"]=str(leaf)
    put(leaf/"CASE.json",data)
    return data


def comparable(a,b):
    for strength in SHAPES:
        before,after=a["trials"][strength],b["trials"][strength]
        need(same_native(checked(before["native"]),checked(after["native"])),
             "Same dose physical A/B point, topology or frame changed")
        hashes=("base_geometry_sha256","evaluated_geometry_sha256","shape_key_coordinate_sha256")
        need(all(before["draft"][key]==after["draft"][key] for key in hashes),"Different preview digest")
        need(all(before["views"][role]["sha256"]==after["views"][role]["sha256"]
                 for role in before["views"]), "Candidate changed existing same-dose pictures")
        need(before["review"]["local_profile"]["sections"]==after["review"]["local_profile"]["sections"],
             "Candidate changed old algorithm measurements")
    left,right=Path(a["leaf"]),Path(b["leaf"])
    increase={}
    ordinary=(left/"FULL_SOURCE.json",left/"BRIEF_SOURCE.json",left/"BIND_LIFT.json",
              left/"SUBTLE_TRIAL.json",left/"SUBTLE_LOCAL_REVIEW.json",left/"SUBTLE_FULL_PHOTOS.json")
    candidate=(right/"FULL_SOURCE.json",right/"BRIEF_SOURCE.json",
               right/("BIND_ACTUAL_LIFT_FROM_AUTO.json" if b["family"]=="wind" else "BIND_LIFT.json"),
               right/"SUBTLE_TRIAL.json",right/"SUBTLE_LOCAL_REVIEW.json",right/"SUBTLE_FULL_PHOTOS.json")
    for x,y in zip(ordinary,candidate,strict=True):
        growth=read(y)["full_reply_utf8_bytes"]-read(x)["full_reply_utf8_bytes"]
        need(growth<=4096,f"Ordinary response increased by more than 4 KiB: {y.name} {growth}")
        increase[y.name]=growth
    return increase


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm",choices=("A","B","paired"))
    parser.add_argument("generation")
    parser.add_argument("--control")
    cfg=parser.parse_args()
    folder=ROOT/"engineering"/cfg.generation
    folder.mkdir(parents=True,exist_ok=False)
    result={"status":"failed","arm":cfg.arm,"cases":{}}
    try:
        for arm in ("A","B") if cfg.arm=="paired" else (cfg.arm,):
            for family,slot_id in (("wind","s01"),("face","s03")):
                outcome=physical(slot_id,folder,arm)
                result["cases"][f"{arm}_{family}"]=pin(Path(outcome["leaf"])/"CASE.json")
            if arm=="B":
                outcome=physical("s01",folder,arm,blocked=True)
                result["cases"]["B_midgap"]=pin(Path(outcome["leaf"])/"CASE.json")
        if cfg.arm in ("B","paired"):
            baseline=result if cfg.arm=="paired" else read(Path(cfg.control))
            result["reply_delta"]={family:comparable(read(checked(baseline["cases"]["A_"+family])),
                                                      read(checked(result["cases"]["B_"+family])))
                                   for family in ("wind","face")}
            result["known_trials"]={family: [
                x["draft"]["evaluated_geometry_sha256"] for x in
                read(checked(result["cases"]["B_"+family]))["trials"].values()]
                for family in ("wind","face")}
        result["status"]="pass"
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        destination=folder/"ENGINEERING.json"
        put(destination,result)
        if result["status"]=="pass" and cfg.arm!="A":
            put(ROOT/"ENGINEERING_ACCEPTED.json",{"result":pin(destination)})
    if result["status"]!="pass":
        raise SystemExit(1)


if __name__=="__main__":
    main()
