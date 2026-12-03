"""Exercise the ordinary read-only seam route with owned Blender and production stdio."""
from argparse import ArgumentParser
from functools import partial
from pathlib import Path
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072")
SESSION = "visible-seam-072"
OP = "diagnose_visible_seam"
sys.path.insert(0,str(HERE.parent/"m6_plugin_coarse_eye_cause_071"))
import run071 as earlier

need, put, read, pin = earlier.need,earlier.put,earlier.read,earlier.pin
base_lane = earlier.lane


def lane(path, arm="rules", weights=None):
    result = base_lane(path,arm,weights)
    result["registration"]["visible_seam"] = True
    return result


def check(body, envelope):
    need(not envelope["isError"] and body["writes"] == 0 and body["write_permission"] is False,
         "ordinary seam diagnosis not received as read-only")
    entries = body["candidates"]
    need(len(entries) <= 3 and body["allocated_window_area_px2"] <= body["area_budget_px2"]
         and all(not row["write_permission"] and len(row["native_edge"])==2 for row in entries),
         "ordinary seam region or rights budget not conserved")
    for i,first in enumerate(entries):
        a,b,c,d = first["image_box"]
        for next_row in entries[i+1:]:
            e,f,g,h = next_row["image_box"]
            need(max(a,e)>=min(c,g) or max(b,f)>=min(d,h),"ordinary optical windows overlap")
    return body


def drive(lane, leaf, owner, client, result, *, media=True, check_appearance=False, specified_pixel=None):
    catalogue = client.rpc("tools/list",{})["tools"]
    tool, = [tool for tool in catalogue if tool["name"] == earlier.old.older.TOOL]
    need(len(catalogue)==7 and tool["inputSchema"]["properties"]["op"]["enum"]==[OP,"diagnose_coarse_eye"],
         "visible seam or coarse eye route missing from ordinary catalogue")
    put(leaf/"TOOLS.json",catalogue)
    subject = lane["registration"]["object_name"]
    resolution = lane["registration"]["cameras"]["front"]["full_resolution"]
    before = earlier.old.base.probe(owner,leaf,"SUBJECT_BEFORE",subject)
    slot = earlier.old.Slot(leaf,client)
    baseline,_ = earlier.ask(slot,"ORIGINAL_RULES_071")
    result["baseline_same_session"] = baseline
    value,envelope = slot.ask("AUTO_SEAM",OP,pictures="overview" if media else "none")
    auto = check(value,envelope)
    result["automatic"] = auto
    if media:
        result["overview"] = earlier._frames(leaf,"overview",auto,envelope,resolution)
    ref = auto["picture_ref"]
    if specified_pixel is not None:
        body,wire = slot.ask("EXPLICIT_PUBLIC_PIXEL",OP,picture_ref=ref,pixel=specified_pixel,
                            pictures="detail" if media else "none")
        actual = check(body,wire)
        signed = actual["specified_native"]
        need(actual["mode"]=="specified_pixel" and signed["pixel"]==specified_pixel
             and signed["status"]=="paired" and actual["source_render_counts"]["reused"],
             "same-image specified native pixel is unavailable")
        result["independent_specified"] = actual
        if media:
            result["specified_originals"] = earlier._frames(leaf,"specified",actual,wire,resolution)
    if auto["candidates"]:
        first = auto["candidates"][0]
        if first["next_read"]:
            request = first["next_read"]
            source = client.call(request["tool"],request["arguments"])
            put(leaf/"FIRST_ACTUAL_SOURCE.json",source)
            wanted = request["arguments"]["query"]["region"]["source_triangle_indices"]
            need(source["region_ref"]["source_triangle_indices"]==wanted,"native readback returned a different face")
        point = first["strongest_edge"][0]
        q,data = slot.ask("USER_SPECIFIED_PIXEL",OP,picture_ref=ref,pixel=point)
        located = check(q,data)
        need(located["mode"]=="specified_pixel" and located["picture_ref"]==ref
             and located["source_render_counts"]["reused"] and len(located["candidates"]) <= 1,
             "specified pixel not evaluated against same source frame")
        result["specified_same_source"] = located
        if media and first["close_view"]:
            args = {k:v for k,v in first["close_view"].items() if k not in {"op","session_id"}}
            current,receipt = slot.ask("FIRST_NATIVE_DETAIL",OP,**args)
            check(current,receipt)
            result["close"] = earlier._frames(leaf,"close",current,receipt,resolution)
    _,wrong = slot.ask("STALE_REFERENCE",OP,picture_ref="visible-seam:"+"0"*64,pixel=[0,0])
    _,write = slot.ask("REJECT_SHADING_COMMIT","commit",preview_ref="none",review_ref="none",
                       delivery="save_copy_and_reopen",operation_id="none")
    need(wrong["isError"] and write["isError"],"stale source or write unexpectedly permitted")
    if check_appearance:
        mat_slot = lane["registration"]["skin_material_slots"][0]
        header = f"import bpy\nm=bpy.context.scene.objects[{subject!r}].material_slots[{mat_slot}].material\n"
        earlier.old.base.gui_qa(owner,"PRIVATE_MATERIAL_EDIT",header+
            "m['_restore_diffuse']=list(m.diffuse_color)\nm.diffuse_color=(0.34,0.51,0.13,1)\nprint(m.name)\n",leaf)
        try:
            old,packet = slot.ask("PAST_PHOTO_AFTER_REAL_EDIT",OP,picture_ref=ref,pixel=[0,0])
            result["past_photo_after_edit"] = old
            need(packet["isError"],"past image coordinates accepted after real source appearance change")
        finally:
            earlier.old.base.gui_qa(owner,"RESTORE_PRIVATE_MATERIAL",header+
                "m.diffuse_color=list(m['_restore_diffuse'])\ndel m['_restore_diffuse']\nprint(m.name)\n",leaf)
        same,packet = slot.ask("RESTORED_PICTURE",OP,picture_ref=ref)
        need(check(same,packet)["picture_ref"]==ref and same["source_render_counts"]["reused"],
             "restored private scene did not match original generation")
    after = earlier.old.base.probe(owner,leaf,"SUBJECT_AFTER",subject)
    need(before==after,"seam observation changed the active scene")
    result.update(status="ordinary_verified",no_scene_write=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action",required=True)
    export = actions.add_parser("export")
    export.add_argument("commit")
    export.add_argument("folder",type=Path)
    run = actions.add_parser("run")
    run.add_argument("generation")
    run.add_argument("case")
    run.add_argument("candidate",type=Path)
    run.add_argument("public",type=Path)
    run.add_argument("--check-appearance",action="store_true")
    run.add_argument("--no-media",action="store_true")
    run.add_argument("--pixel",nargs=2,type=int)
    args = cli.parse_args()
    with patch.multiple(earlier,ROOT=ROOT,SESSION=SESSION,lane=lane,
                        drive=partial(drive,specified_pixel=getattr(args,"pixel",None))):
        earlier.old.ROOT,earlier.old.SESSION = ROOT,SESSION
        if args.action == "export":
            print(earlier.old.export_product(args.commit,args.folder))
        else:
            response = earlier.launch(args.generation,args.case,args.candidate,args.public,"rules",
                                       media=not args.no_media,check_appearance=args.check_appearance)
            raise SystemExit(0 if response["status"]=="ordinary_verified" else 1)
