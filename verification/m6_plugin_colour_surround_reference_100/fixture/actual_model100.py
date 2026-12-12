"""Authenticate signed read-only forecast from a completed model slot, not a model trial."""
from pathlib import Path
import re
import sys
import time

import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from readback100 import exact, read, save, pin, ROOT, evidence, rgb, masks, region, exact_stats
from formal100 import responses


def verify(slot,cold):
    began=time.perf_counter()
    result=read(slot/"RESULT.json")
    answer=slot/"turn_1/FINAL.txt"
    wire=responses(slot)
    assert result["status"]=="turns_completed" and not list((slot/"delivery").glob("*.blend"))
    assert all(row["request"].get("op")=="assess_skin_appearance" for row in wire)
    original={}
    for key in ("NATIVE","TEXTURE"):
        pre,post=(slot/(key+"_"+label+"_APP.json") for label in ("BEFORE","AFTER"))
        assert read(pre)["response"]==read(post)["response"]
        original[key]=[pin(pre),pin(post)]
    gate=read(cold)
    reference=read(exact(gate["cold_geometry_and_pixel_proof"]))
    control=read(exact(gate["actual_ordinary_result"]))
    active=read(exact(control["assessment"]))["value"]["footprint"]["proposed"]
    approved=read(slot/"COSTS.json")
    uses=approved["turns"][0]["business_attempts"]
    rows=[]
    photos={x["file"]["sha256"]:k for k,x in read(ROOT/"fixture/release_001/PUBLIC.json")["cases"]["texture"]["views"].items()}
    gallery={}
    for item in wire:
        body=item["body"]
        assert not body.get("writes")
        if body.get("status")=="appearance_gallery":
            for image in body["originals_delivery"]["files"]:
                assert photos[image["sha256"]]==image["role"]
                rgb(exact({k:image[k] for k in ("path","bytes","sha256")}))
                gallery[image["role"]]=Path(image["path"])
        report=body.get("surround_reference")
        if not report or report["status"]!="measured":
            continue
        selected=report["selected_photo_role"]
        box=report["selected_photo_box"]
        assert box==item["request"]["box"]
        assert body["footprint"]["proposed"]==active
        checked=[]
        for view in ("front","oblique"):
            raw={}
            for frame,source in (("source","off"),("candidate","on"),("registered_reference","registered_reference")):
                image,label=evidence(report["originals_delivery"]["files"],view+"_"+frame,slot)
                native=reference["original_photographs"][source][view]["file"]
                assert np.array_equal(image,rgb(exact(native)))
                raw[frame]=image
            signed={}
            for name,mask in masks(raw["source"].shape[:2],box,selected==view).items():
                result,witness=region(raw["source"],raw["candidate"],raw["registered_reference"],mask)
                exact_stats(result,report["views"][view]["regions"][name])
                signed[name]={"independent":result,"observations":witness}
            checked.append({"role":view,"measurements":signed})
        rows.append({"operation":item["request"],"wire":item["service"],"offset":item["actual_offset"],
                     "preexisting_cold_same_eligible_colour_twinned_only":pin(cold),
                     "this_trial_was_not_applied":True,"scope":"No model file or trial. Six images and the exact texel set match the separate ordinary cold diagnostic.",
                     "actual_role_regions":checked})
    text=answer.read_text(encoding="utf8")
    links=[]
    for literal in re.findall(r"\]\(([^\n)]+)\)",text):
        path=Path(literal.lstrip("/"))
        item={"exact_visible_text":literal}
        if path.is_relative_to(slot/"delivery") and path.is_file():
            item.update(actual=pin(path),decoded_array=list(rgb(path).shape))
        links.append(item)
    assert set(gallery)=={"front","oblique"}
    listed={Path(link["actual"]["path"]) for link in links if "actual" in link}
    current={k:{"actual":pin(value),"literal_resolves":value in listed} for k,value in gallery.items()}
    return {"completed":pin(slot/"RESULT.json"),"ordinary_before_after_payloads":original,
        "actual_answer":pin(answer),"literal_links":links,"current_photo_openable_in_answer":current,
        "signed_measured_queries":rows,"business_attempts":uses,"score_s":time.perf_counter()-began}


if __name__=="__main__":
    leaf,memo=sys.argv[1:3]
    slot=(ROOT/"consumer"/leaf).resolve(strict=True)
    assert slot.is_relative_to(ROOT/"consumer")
    done=verify(slot,ROOT/"fixture/native_B_full_005/COLD_CHECK.json")
    receipt=ROOT/"fixture"/memo
    save(receipt,done)
    print(pin(receipt),[(k,v["literal_resolves"]) for k,v in done["current_photo_openable_in_answer"].items()])
