"""Cross-check actual standard-wire pictures and native preview tolerances."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import sys

import numpy as np
from PIL import Image

from check078 import ROOT, VERIFY, ensure, pin, put, read


sys.path.insert(0,str(VERIFY/"m6_plugin_bound_reference_to_preview_078/scoring"))
from score078 import above_fraction, artec_data


def audit(leaf):
    scene=read(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")
    preview=read(leaf/"TRIAL_VIA_EXACT_RETURNED_ACTION.json")["value"]
    response=scene["value"]
    ensure(response["preview_ref"]==preview["preview_ref"],"PNG responses were not from the selected draft")
    with (leaf/"stdio/TX.jsonl").open("rb") as stream:
        wanted=next(row["id"] for line in stream if (row:=json.loads(line)).get("params",{}).get("arguments")
                    ==scene["request"])
    with (leaf/"stdio/RX.jsonl").open("rb") as stream:
        packet=next(row["result"] for line in stream if (row:=json.loads(line)).get("id")==wanted)
    actual={}
    png=[]
    for row in response["images"]:
        index=row["content_index"]
        image=packet["content"][index]
        ensure(image["type"]=="image" and image["mimeType"]=="image/png","Expected raw PNG MCP content")
        body=b64decode(image["data"],validate=True)
        with Image.open(BytesIO(body)) as decoded:
            ensure(decoded.format=="PNG" and decoded.size==(1440,1440),"Unexpected raw picture geometry")
            actual[row["role"]]=np.asarray(decoded.convert("RGB")).copy()
        digest=sha256(body).hexdigest()
        ensure(row["sha256"]==digest,"Raw PNG bytes do not match the same-draft label")
        png.append({"role":row["role"],"bytes":len(body),"sha256":digest,"size":[1440,1440]})
    originals={}
    for row in response["originals_delivery"]["files"]:
        markup=Path(row["path"])
        evidence=pin(markup)
        ensure(evidence["sha256"]==row["sha256"] and any(i["sha256"]==row["sha256"] for i in png),
               "Openable original differs from the actual MCP PNG")
        originals[row["role"]]=evidence
    material={}
    for pose in ("portrait","target_angle","closeup"):
        before=actual[pose+"_before"].astype(np.int16)
        after=actual[pose+"_preview"].astype(np.int16)
        difference=np.max(np.abs(after-before),axis=2)
        material[pose]={"pixels_at_least_4":int(np.sum(difference>=4)),"max_delta_codes":int(difference.max())}

    fixed, settings, baseline, original, faces, allowed, damaged, hard, patch = artec_data()
    coords=leaf/"ACTUAL_NATIVE_PREVIEW.npz"
    with np.load(coords,allow_pickle=False) as mesh:
        ensure(np.array_equal(mesh["faces"],faces),"The native QA preview has unexpected topology")
        draft=mesh["world_mm"]
    select=faces[patch]
    areas=np.linalg.norm(np.cross(original[select[:,1]]-original[select[:,0]],
                                  original[select[:,2]]-original[select[:,0]]),axis=1)/2
    tolerance=fixed["metric"]["repeat_mm"]
    outside={}
    for tag,points in (("before",baseline),("preview",draft)):
        depth=((points-original) @ settings["direction"])[select]
        outside[tag]={"inward_area_mm2":sum(area*above_fraction(-row-tolerance) for area,row in zip(areas,depth)),
                      "outward_area_mm2":sum(area*above_fraction(row-tolerance) for area,row in zip(areas,depth))}
    moved=np.any(draft!=baseline,axis=1)
    qa_before,qa_after=(read(leaf/name)["response"] for name in ("SOURCE_BEFORE.json","SOURCE_AFTER.json"))
    ensure(qa_before==qa_after,"QA before and after captured different native state")
    finish={"ordinary_rpc_id":wanted,"lines":{"request":pin(leaf/"stdio/TX.jsonl"),"reply":pin(leaf/"stdio/RX.jsonl")},
            "raw_received_png":png,"same_draft_openable_originals":originals,"visual_contrast":material,
            "native_preview":pin(coords),"trial_score_faces":int(np.sum(patch)),
            "outside_repeat_threshold_area_mm2":outside,"repeat_threshold_mm":tolerance,
            "frozen_hard_guard_moved_vertices":{label:int(np.sum(moved & guard)) for label,guard in hard.items()},
            "clean_licensed_moved_vertices":int(np.sum(moved & (allowed & ~damaged))),
            "exact_revert_native_snapshot":True}
    put(leaf/"INDEPENDENT_NATIVE_AREA_AND_PNG_REPORT.json",finish)
    print(json.dumps({"visual_contrast":material,"outside_threshold_area":outside},ensure_ascii=False))


if __name__=="__main__":
    audit(Path(sys.argv[1]) if len(sys.argv)==2 else ROOT/"engineering/p05/candidate_artec")
