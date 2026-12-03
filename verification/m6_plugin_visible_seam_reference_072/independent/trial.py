"""Conduct one live ordinary shading draft with an independent post-preview gate."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import numpy as np
from PIL import Image


HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent")
OLD=ROOT.parent.with_name("M6-PLUGIN-COARSE-EYE-CAUSE-071")/"candidate_002/PRODUCT.json"
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_eye_local_shading_repair_069"))
import run069 as production

old, need, pin, put, read = production.old,production.need,production.pin,production.put,production.read


def opening(path):
    with Image.open(path) as pixels:
        return np.array(pixels.convert("RGB"),dtype=np.int16)


def selection(root):
    maps={}
    for view in ("front","oblique"):
        with np.load(root/f"{view}.npz",allow_pickle=False) as z:
            mask=np.full((1440,1440),False,dtype=bool)
            x0,y0,x1,y1=(int(k) for k in z["box"])
            mask[y0:y1,x0:x1]=z["pixels"]>=0
            maps[view]=mask
    return maps


def width_two(mask):
    padded=np.pad(mask,2)
    h,w=mask.shape
    return np.logical_or.reduce([padded[y:y+h,x:x+w] for y in range(5) for x in range(5)])


def score_frame(before,after,healthy,repeat,mask,rules):
    delta=lambda first,second:np.abs(first-second).max(axis=2)
    first=delta(before,healthy)
    final=delta(after,healthy)
    signal=first>rules["no_visible_change_dn"]
    meaningful=signal&mask
    expanded=width_two(mask)
    before_mean=float(first[mask].mean()); after_mean=float(final[mask].mean())
    better=((final-first)<-rules["no_visible_change_dn"])&mask
    worse=((final-first)>rules["no_visible_change_dn"])&mask
    non_target=delta(before,after)[~expanded]
    repeat_max=int(delta(repeat, before).max())
    outside_max=int(non_target.max())
    pass_gate=(repeat_max <= rules["no_visible_change_dn"]
               and meaningful.sum()>=rules["min_damage_rgb_pixels_per_view"]
               and after_mean <= rules["min_repair_mean_error_fraction"]*before_mean
               and outside_max<=rules["max_outside_dn"] and not worse.any())
    return {"pass":bool(pass_gate),"visible_truth_px":int(mask.sum()),"changed_before_gt2_dn_px":int(meaningful.sum()),
        "remains_gt2_dn_px":int(np.sum((final>rules["no_visible_change_dn"])&mask)),
        "before_mean_max_channel_error_dn":before_mean,"after_mean_max_channel_error_dn":after_mean,
        "improved_gt2_dn_pixels":int(better.sum()),"worsened_gt2_dn_pixels":int(worse.sum()),
        "outside_effect_max_dn":outside_max,"outside_above_2_dn_px":int(np.sum(non_target>rules["max_outside_dn"])),
        "repeat_to_ordinary_before_max_dn":repeat_max,"outside_excludes_two_pixel_antialias_guard":True}


def score_pictures(files):
    folder=ROOT/"fixture_001"
    rules=read(folder/"private/FROZEN.json")["design"]
    maps=selection(ROOT/"truth_001")
    by_view={}
    for role,mask in maps.items():
        tool_role="target_angle" if role=="oblique" else role
        before=opening(files[tool_role+"_before"]["file"]["path"])
        after=opening(files[tool_role+"_preview"]["file"]["path"])
        base=opening(folder/"private/healthy"/(role+".png"))
        repeat=opening(folder/"public/repeat"/(role+".png"))
        by_view[role]=score_frame(before,after,base,repeat,mask,rules)
    return by_view


def drive(case, leaf, owner, client, lane, result):
    registration=lane["registration"]
    subject=registration["object_name"]
    catalogue=client.rpc("tools/list",{})["tools"]
    tool,=[row for row in catalogue if row["name"]==old.older.TOOL]
    need(len(catalogue)==7 and "preview_shading" in tool["inputSchema"]["properties"]["op"]["enum"],
         "Ordinary full catalog did not host the legacy write operation")
    put(leaf/"TOOLS.json",catalogue)
    slot=old.Slot(leaf,client)
    before=old.base.probe(owner,leaf,"NATIVE_BEFORE_072",subject)
    found,envelope=production.call_assess(slot,"ASSESS",registration,registration["source_triangle"])
    result["assessed"]=found
    if envelope["isError"] or found.get("status")!="assessed":
        need(old.base.probe(owner,leaf,"KEPT_072",subject)==before,"Failed authorization changed source")
        result["status"]="held_without_write"
        return
    fresh={k:v for k,v in found["next_requests"]["try_shading"].items() if k not in {"op","session_id"}}
    draft,response=slot.ask("PREVIEW_072","preview_shading",**fresh,amount="full")
    need(not response["isError"] and draft["checks"]["status"]=="pass" and draft["amount"]=="full",
         "Normal pose/scope did not approve this measured draft")
    result["preview"]=draft
    result["pictures"]=production.photographs(slot,"selected",draft,found)
    quality=score_pictures(result["pictures"])
    result["independent_image_quality"]=quality
    put(leaf/"INDEPENDENT_IMAGE_GATE.json",quality)
    reference=draft["preview_ref"]
    if not all(row["pass"] for row in quality.values()):
        reverted,ack=slot.ask("FAILED_VISUAL_QC_REVERT","revert",preview_ref=reference)
        need(not ack["isError"] and reverted["exact_baseline_restored"]
             and old.base.probe(owner,leaf,"NATIVE_REVERTED_072",subject)==before,"Rejected draft did not revert")
        result.update(status="reverted_after_visual_gate",reverted=reverted)
        return
    review,response=slot.ask("REVIEW_072","review",preview_ref=reference)
    need(not response["isError"] and review["checks"]["status"]=="pass" and review["checks"]==draft["checks"],
         "Save review was not bound to the same draft")
    result["review"]=review
    saved,response=slot.ask("SAVE_072","commit",preview_ref=reference,review_ref=review["review_ref"],
        operation_id="native-face-072-controlled-stroke",delivery="save_copy_and_reopen")
    need(not response["isError"] and saved["status"]=="saved","Ordinary save did not deliver actual trial")
    result.update(status="saved",save=saved,delivery=pin(saved["path"]))


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--candidate",type=Path,default=OLD)
    args=cli.parse_args()
    production.ROOT,production.SESSION,production.drive=ROOT,"visible-seam-independent-072",drive
    production.launch(args.generation,args.candidate,ROOT/"permission_001/INPUTS.json","face_independent")
