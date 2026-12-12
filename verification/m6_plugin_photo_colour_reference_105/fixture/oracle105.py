"""Drive an independent readback of a frozen diagnosis or actual trial.
The render job contains only the current specimen and an approved estimate or real saved file.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter
import numpy as np

sys.dont_write_bytecode=True
from context105 import (ROOT,FIX,HERE,VIEW,BRANCHES,SUBJECTS,locked,pin,save,read,exact,delta,rgb,public,folder)
from score105 import checked_vault,atlas,photo
from spawn105 import run


def historical(spec,view):
    source=spec["colour_source"]["reference"]["photos"][view]
    now=spec["views"][view]
    actual=pin(Path(source["file"]["path"]))
    assert source["file"]["sha256"]==actual["sha256"]
    same=all(now[k]==source["camera"][k] for k in ("full_resolution","scale","world_camera"))
    assert same
    return actual


def grade(work):
    start=perf_counter()
    job=read(work/"JOB.json")
    output=work/"OUTPUT"
    evidence=read(output/"MEASURED.json")
    character=job["subject"]
    registry,spec,box=public(character)
    if job["entry"].get("control")=="shared":
        registry=ROOT/"source/CONTROLS.json"
        spec=read(registry)["cases"]["shared"]
    assert spec["blend"]==evidence["source"] and spec["views"]==job["entry"]["views"]
    assert all("vault" not in Path(item["path"]).parts for item in evidence["inputs"])
    approved=read(work/"BACKING.json")
    assert exact(approved["lock"]).is_file() and exact(approved["prediction"]).is_file()
    current,clean,link=checked_vault(character)
    support=read(exact(evidence["native_support"]))
    rows=np.asarray(support["accepted_rows"],np.int32)
    assert rows.shape==(evidence["authorized"],5)
    candidate,clamp=delta(current,rows)
    metrics=atlas(current,clean,candidate,rows)
    source_proof=None
    if approved.get("ordinary"):
        packet=read(exact(approved["ordinary"]))["value"]
        expected=packet["footprint"]["proposed"]
        h=current.shape[0]
        selected={(x,h-1-y) for x,y in [z["texel_top_left"] for z in expected]}
        assert len(selected)==len(expected)
        with np.load(exact(approved["prediction"]),allow_pickle=False) as data:
            frozen=data[job["method"]]
        retained=np.asarray([row for row in frozen if tuple(row[:2]) in selected],np.int32).reshape(-1,5)
        prediction,_=delta(current,retained)
        actual_addresses={tuple(row[:2]) for row in rows}
        permitted={tuple(z["xy_bottom"]):z["faces"] for z in support["authority"] if not z["issues"]}
        assert len(retained)==len(expected)
        assert selected==actual_addresses and np.array_equal(prediction,candidate)
        assert all(permitted[(x,h-1-y)]==sorted(z["native_faces"]) for z in expected for x,y in [z["texel_top_left"]])
        source_proof={"original":approved["ordinary"],"selected":len(selected),"initial":len(frozen),
                      "active_rgb_matches_selected_prediction":True,"registered_sources":{}}
    assert metrics["current_hash"]==evidence["old_rgb_top_sha256"]
    assert metrics["tested_hash"]==evidence["new_rgb_top_sha256"]
    images,registered={},{}
    for view in VIEW:
        source_pin=spec["views"][view]["file"]
        ref_pin=historical(spec,view)
        current_photo=rgb(exact(source_pin))
        reference=rgb(exact(ref_pin))
        registered[view]=dict(current=source_pin,historical=ref_pin)
        selected=job["box"] if view==job["selected_view"] else None
        modes={}
        for tag in ('','zero_bounce_','base_only_'):
            versions={k:evidence['images'][tag+k][view]['file'] for k in ('off','on')}
            before,after=(rgb(exact(versions[k])) for k in ('off','on'))
            if not tag:
                assert np.array_equal(before,current_photo)
                assert np.array_equal(after,rgb(exact(evidence['images']['on_again'][view]['file'])))
                domain=photo(before,after,reference,selected)
            else:
                domain=photo(before,after,before,selected)
            modes[tag[:-1] or 'original']={"versions":versions,"readback":domain}
        images[view]=modes
        if source_proof:
            published=packet["surround_reference"]["originals_delivery"]["files"]
            checked={}
            for name,file in (("source",source_pin),("candidate",modes["original"]["versions"]["on"]),("registered_reference",ref_pin)):
                stamp,=[q for q in published if q["role"]==view+"_"+name]
                official=pin(exact(stamp))
                assert np.array_equal(rgb(exact(official)),rgb(exact(file)))
                checked[name]=dict(official=official,independent=file,original_bytes_equal=official["sha256"]==file["sha256"])
            source_proof["registered_sources"][view]=checked
    ordinary=[row['original']['readback']['whole'] for row in images.values()]
    improved=all(plate["closer_only"]>0 and not plate["worse_channels"] and not plate["prior_exact_now_off"] for plate in ordinary)
    outside={k:v["readback"]["outside"]["changed"] for k,v in images[job["selected_view"]].items()}
    direct=outside["base_only"]==outside["zero_bounce"]==0
    physical=bool(evidence.get("delivery"))
    results=dict(measured=pin(output/"MEASURED.json"),worker=pin(work/"PROCESS.json"),ordinary_save_or_trial_readback=physical,
                 actual_case=character,source=pin(registry),job=pin(work/"JOB.json"),backing=pin(work/"BACKING.json"),
                 private_scoring=link,sampler=evidence['mode'],native_candidates=evidence['candidates'],ordinary=source_proof,
                 authorized=evidence['authorized'],selected_camera=job['selected_view'],box=job['box'],
                 clamp_channels=clamp,atlas=metrics,registered=registered,images=images,
                 selected_frame_outside_changes=outside,both_views_improved_no_increase=improved,
                 outside_direct_and_zero_bounce_unchanged=direct,
                 numerical_and_projection_conditions=metrics["numeric_gate_only"] and improved and direct,
                 automatic_writing_or_user_delivery_credit=False,
                 elapsed_s=perf_counter()-start,script=pin(Path(__file__)))
    save(work/"DIAGNOSTIC.json",results)
    print(work.name,evidence['role'],evidence['authorized'],metrics["reduction_fraction"],metrics['normal_changed'],metrics['worse_channels'],
          [(z['before_l1'],z['after_l1'],z['worse_channels'],z['prior_exact_now_off']) for z in ordinary],outside,flush=True)


def execute(case,version,approved,label,method="interior",delivery=None,box=None,selected_view="front",grade_only=False,forecast=None,control=None):
    receipt,_=locked(version,case,approved)
    if grade_only:
        path=(FIX/label).resolve(strict=True)
        assert path.parent==FIX
        assert read(path/"BACKING.json")["lock"]==receipt["lock"]
        return grade(path)
    registry,scope,original=public(case)
    if control:
        assert case=="artec" and control=="shared" and delivery and forecast
        registry=ROOT/"source/CONTROLS.json"
        scope=read(registry)["cases"][control]
    short={k:scope[k] for k in ('blend','native','material_slot','object_name','uv_map','views','writable_faces',
                                'protected_faces','texel_interpolation','units_m','frame')}
    short["colour_source"]={"current":scope["colour_source"]["current"]}
    if control:
        short["control"]=control
    job={"subject":case,"entry":short,"method":method,"box":dict(zip(("x1","y1","x2","y2"),box)) if box else original,
         "selected_view":selected_view}
    if forecast:
        file=(ROOT/forecast).resolve(strict=True)
        assert file.relative_to(ROOT).parts[0] in ("consumer","engineering") and file.suffix==".json"
        receipt["ordinary"]=pin(file)
        request=read(file)
        assert request["request"]["box"]==job["box"]
        if not delivery:
            job["requested"]=request["value"]["footprint"]["proposed"]
    if delivery:
        source=(ROOT/delivery).resolve(strict=True)
        assert source.suffix==".blend" and source.relative_to(ROOT).parts[0] in ("consumer","engineering")
        job["delivery"]=pin(source)
    else:
        job["predictions"]=receipt["prediction"]
    receipt.update(public=pin(registry),script=pin(Path(__file__)),launch=pin(HERE/"spawn105.py"),clock=perf_counter())
    work=folder(label)
    save(work/"BACKING.json",receipt)
    save(work/"JOB.json",job)
    run(work,work/"JOB.json")
    grade(work)


if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("case",choices=list(SUBJECTS))
    ap.add_argument("version",choices=("v1public","v2public"))
    ap.add_argument("approved")
    ap.add_argument("label")
    ap.add_argument("--method",choices=BRANCHES,default="interior")
    ap.add_argument("--delivery")
    ap.add_argument("--forecast")
    ap.add_argument("--control",choices=("shared",))
    ap.add_argument("--box",type=int,nargs=4)
    ap.add_argument("--selected-view",choices=VIEW,default="front")
    ap.add_argument("--grade-only",action="store_true")
    execute(**vars(ap.parse_args()))
