"""The 102 two-slot carrier. Use the exact two previous questions and pictures, with one strict control."""
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"m6_plugin_dense_skin_colour_102/consumer"))
import app102 as runtime
from app102 import read, put, need, checked, pin, stock, digest

CYCLE="M6-PLUGIN-COLOUR-FILE-DELIVERY-103"
ROOT=Path("D:/HumanEye/runs")/CYCLE
CONSUMER=ROOT/"consumer"
PLAN=CONSUMER/"INPUT_FROZEN.json"
PRODUCT="44c9035ea0961526dd1de1f2012d684bcf97afce"
CONTRACT="docs/M6_PLUGIN_COLOUR_FILE_DELIVERY_103_TASK.md"
PLANNING="2168fa7b7ac9cef983a89b9b80b70b6af652a730"
PUBLIC=ROOT/"engineering/inputs/PUBLIC.json"
HISTORIES=[runtime.ROOT/"consumer/m001/1357e946",runtime.prior.ROOT/"consumer/m001/3b853ceb"]
original_verify=runtime.verify


def material():
    prompts,images,receipts=[],[],[]
    for role,previous in zip(("cases","lee"),HISTORIES,strict=True):
        paths=[pin(previous/k) for k in ("turn_1/PROMPT.json","ACTUAL_MODEL_USER_IMAGES.json","SERVICE_WIRE.json")]
        packet,attached,wire=[read(checked(p)) for p in paths]
        need(packet["model"]=="gpt-5.6-sol" and packet["effort"]=="medium" and
             wire["read_only_operations"]==sorted(stock.OPS),"Different original condition")
        text,=packet["input"]
        source=read(PUBLIC)[role]["texture"]
        current=[source["views"][k]["file"] for k in ("front","oblique")]
        need([p["sha256"] for p in attached["attachments"]]==[p["sha256"] for p in current],"Different photos")
        for p in current:
            stock.prior.png(p)
        images.append(current)
        prompts.append(text["text"])
        receipts.append(paths)
    task=subprocess.check_output(["git","show",PLANNING+":"+CONTRACT],cwd=HERE)
    return dict(task=CONTRACT,sha256=digest(task.decode("utf8")),planning=PLANNING,candidate=PRODUCT,
                previous=receipts,prompts=prompts,photos=images,user_utf8_sha256=list(map(digest,prompts)),
                model="gpt-5.6-sol",effort="medium",cap=18,seconds=480,trials=1,formal_count=2,
                authorities=[sorted(stock.OPS)]*3,preflight_actions=["retain","retain","strict"])


def lane(idx,native,plan):
    r=read(runtime.old.owned(native,ROOT/"engineering"))
    src=read(PUBLIC)["lee" if idx==1 else "cases"]["texture"]
    need(r["case"]=="texture" and r["asset"]==src["blend"] and r["source_unchanged"]
         and r["owned_close"]["process_reaped"] and not r["owned_close"]["released_port"]["any_listener"]
         and r["status"]==("strict_pretrial_refusal" if idx==2 else "trial_saved_verified"),"Engineering gate")
    need(read(checked(r["product"]))["product"]["commit"]==PRODUCT,"Product")
    req,err,body,_=stock.real_receipt(r["assessment"])
    need(not err and body["protection_choice"]["selected"] is None and not req.get("preserve_outside_photo_pixels")
         and req["compare_surround_reference"] is True,"Missing comparison")
    return dict(slot=plan["slots"][idx],case_key="texture",positive=True,strict=idx==2,product=r["product"],
                preflight_step=plan["manifest"]["preflight_actions"][idx],gallery=r["gallery"],
                native_receipt=native,configuration=r["actual_config"],asset=src["blend"],
                object_name=src["object_name"],assessment=r["assessment"],native_preview=r.get("preview"),
                photos={k:src["views"][k]["file"] for k in ("front","oblique")},
                operations=plan["manifest"]["authorities"][idx])


def verify(path,item):
    evidence,catalog=original_verify(path,item)
    leaf=path.parent
    registered=read(leaf/"ACTUAL_COLOUR_GALLERY.json")["body"]["registered_originals"]
    measured=read(leaf/"ACTUAL_LAYER_ASSESSMENT.json")
    need(measured["body"]["registered_originals"]==registered and registered["status"]=="complete","Originals")
    for k,photo in item["photos"].items():
        link=Path(registered["links"]["registered_"+k])
        need(link.is_relative_to(leaf/"delivery") and link.stat().st_nlink==1 and
             pin(link)["sha256"]==photo["sha256"] and not link.samefile(checked(photo)),"Original identity")
    prefix=measured["reply"]["content"][0]["text"][:10000]
    need(all(k in prefix for k in ("registered_originals","unverified_texels_kept","original_lighting_outside_box",
                                    "material_and_improvement","exact_photo","both_whole_views")),"Clipped choices")
    if item["strict"]:
        stop=read(leaf/"ACTUAL_EXACT_GUARD.json")["body"]
        need("user_delivery" not in stop and stop["trial_unused"] and stop["registered_originals"]==registered,
             "Strict handoff")
    else:
        keep=read(leaf/"ACTUAL_COLOUR_SAVE.json")
        files=keep["body"]["user_delivery"]
        rows=read(leaf/"ACTUAL_COLOUR_FOUR_IMAGES.json")["body"]["originals_delivery"]["files"]
        actual=read(leaf/"ACTUAL_COLOUR_VERIFY.json")["body"]
        need(files["status"]=="complete" and actual["verified"] and actual["user_delivery"]["links"]==files["links"]
             and files["links"]=={**registered["links"],"repaired_front":rows[1]["path"],
                                  "repaired_oblique":rows[3]["path"],"editable_blend":Path(actual["save_receipt"]["path"]).as_posix()},
             "Wrong saved draft")
        for link in files["links"].values():
            need(Path(link).is_file() and Path(link).stat().st_nlink==1
                 and link in keep["reply"]["content"][0]["text"][:10000],"Truncated delivery")
    return evidence,catalog


if __name__=="__main__":
    with patch.multiple(runtime,ROOT=ROOT,CYCLE=CYCLE,CONSUMER=CONSUMER,PLAN=PLAN,PRODUCT=PRODUCT,
                        material=material,lane=lane,verify=verify,__file__=str(HERE/"app103.py")):
        raise SystemExit(runtime.main())
