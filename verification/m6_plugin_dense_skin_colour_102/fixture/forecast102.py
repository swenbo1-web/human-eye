"""Recompute a 102 App selection's photographic consequences directly from the service's PNGs."""
from pathlib import Path
from hashlib import sha256
from time import perf_counter
import sys
import numpy as np

from audit102 import compare_order
from oracle102 import ROOT, FIX, PUBLIC, app, cold, read, save, pin, exact, rgb


def score(item,slot,case,healthy,proofs):
    answer=item["body"]
    result={"request":item["request"],"rpc_id":item["rpc_id"],"offset":item["actual_offset"],
            "service":item["service"],"status":answer.get("status"),"reason":answer.get("reason"),
            "strict_photo_constraint":answer.get("strict_photo_constraint"),
            "read_only":answer.get("read_only"),"writes":answer.get("writes")}
    forecast=answer.get("surround_reference")
    if not forecast or not forecast.get("views"):
        return result
    box=forecast["selected_photo_box"]
    role=forecast["selected_photo_role"]
    assert box==item["request"]["box"]
    assert case["views"][role]["file"]["sha256"]==answer["selection"]["photo_sha256"]
    order=compare_order(answer,dict(case="texture",scope=case,selected_view=role,box=box))
    accepted=sorted(tuple(cell["texel_top_left"]) for cell in answer["footprint"]["proposed"])
    corresponding=[]
    for path in proofs:
        registered=read(path)
        if registered["case"]!="texture" or registered["source_native"]["exact_registered_native"]["native_rows"]["faces"]!=read(
                FIX/"E_save_001/OUTPUT/NATIVE.json")["source_native"]["exact_registered_native"]["native_rows"]["faces"]:
            continue
        restored=registered["physical_restoration"]["actually_restored_every_authorized_owner"]
        if sorted((x,4095-y) for x,y in restored)==accepted:
            corresponding.append(path)
    scores={}
    for view in ("front","oblique"):
        palette={}
        images={}
        wire=forecast["views"][view]
        for name in ("source","candidate","registered_reference"):
            pix,stamp=cold.evidence(forecast["originals_delivery"]["files"],view+"_"+name,slot)
            sha=sha256(pix.tobytes()).hexdigest()
            assert sha==wire["rgb_sha256"][name]
            palette[name]=pix
            images[name]=dict(file=stamp,rgb_sha256=sha)
            if name=="candidate":
                if corresponding:
                    photo=read(corresponding[0])["original_photographs"]["on"][view]["file"]
                    assert np.array_equal(pix,rgb(exact(photo)))
                    images[name].update(independent_on_pixels_exact=True,cold_photo=photo)
                continue
            compared=(case if name=="source" else healthy)["views"][view]["file"]
            assert np.array_equal(pix,rgb(exact(compared)))
            images[name].update(original=compared,png_byte_identity=stamp["sha256"]==compared["sha256"],
                                rgb_identity=True)
        metrics={}
        for label,mask in cold.masks(palette["source"].shape[:2],box,view==role).items():
            stats,examples=cold.region(palette["source"],palette["candidate"],palette["registered_reference"],mask)
            cold.exact_stats(stats,wire["regions"][label])
            metrics[label]=dict(metrics=stats,witnesses=examples)
        scores[view]=dict(photographs=images,regions=metrics)
    outside=scores[role]["regions"]["outside_box"]["metrics"]
    result.update(order=order,selected_view=role,same_proposal_in_an_independent_cold_run=[pin(p) for p in corresponding],
                  verified_forecast=scores,strict_should_stop=outside["changed_pixels"]>0)
    return result


def main(scope,output):
    started=perf_counter()
    target=(ROOT/"consumer"/scope).resolve(strict=True)
    assert target.parent==ROOT/"consumer"
    cases=read(PUBLIC)["cases"]
    proofs=sorted(FIX.glob("*/OUTPUT/NATIVE.json"))
    report=[]
    for run in sorted(target.glob("*/RESULT.json")):
        selection=[]
        for item in app.responses(run.parent):
            if item["request"].get("op")=="assess_skin_appearance":
                selection.append(score(item,run.parent,cases["texture"],cases["healthy"],proofs))
        report.append(dict(receipt=pin(run),slot=run.parent.name,service_assessments=selection))
        print(run.parent.name,[(a.get("status"),a.get("strict_should_stop")) for a in selection])
    assert report
    dest=FIX/output
    assert dest.parent==FIX and dest.suffix==".json"
    save(dest,{"scope":"service readback only, independent of model receipt, decision or actual delivery",
               "cases":report,"elapsed_s":perf_counter()-started})


if __name__=="__main__":
    main(*sys.argv[1:])
