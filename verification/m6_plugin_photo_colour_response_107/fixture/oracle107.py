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
from context107 import (ROOT,FIX,HERE,VIEW,BRANCHES,SUBJECTS,ORIGINAL_VIEWS,pin,save,read,exact,delta,rgb,public,folder)
from score107 import checked_vault,atlas,photo
from spawn107 import run
from gradient107 import grid, seams
from seal107 import verified
from channel107 import validate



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
    registry,spec,box=public(character,job["entry"].get("control"),job.get("registry"))
    assert spec["blend"]==evidence["source"] and spec["views"]==job["entry"]["views"]
    assert all("vault" not in Path(item["path"]).parts for item in evidence["inputs"])
    approved=read(work/"BACKING.json")
    assert exact(approved["lock"]).is_file() and exact(approved["ordinary"]).is_file()
    current,clean,link=checked_vault(character)
    support=read(exact(evidence["native_support"]))
    rows=np.asarray(support["accepted_rows"],np.int32)
    assert rows.shape==(evidence["authorized"],5)
    candidate,clamp=delta(current,rows)
    metrics=atlas(current,clean,candidate,rows)
    gradient=grid(current,clean,candidate)
    sides=seams(exact(spec["native"]),current,clean,candidate,evidence["permitted_faces"])
    save(output/"GRADIENT.json",gradient)
    save(output/"SEAMS.json",sides)
    source_proof=None
    if approved.get("ordinary"):
        packet=read(exact(approved["ordinary"]))["value"]
        expected=packet["footprint"]["proposed"]
        h=current.shape[0]
        selected={(x,h-1-y) for x,y in [z["texel_top_left"] for z in expected]}
        assert len(selected)==len(expected)
        frozen=decode(expected,h,approved["delta_field"])
        retained=frozen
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
        if source_proof and not approved['reconstruct_full_step'] and packet.get("surround_reference",{}).get("originals_delivery",{}).get("files"):
            published=packet["surround_reference"]["originals_delivery"]["files"]
            checked={}
            for name,file in (("source",source_pin),("candidate",modes["original"]["versions"]["on"]),("registered_reference",ref_pin)):
                stamp,=[q for q in published if q["role"]==view+"_"+name]
                official=pin(exact(stamp))
                assert np.array_equal(rgb(exact(official)),rgb(exact(file)))
                checked[name]=dict(official=official,independent=file,original_bytes_equal=official["sha256"]==file["sha256"])
            source_proof["registered_sources"][view]=checked
    diagnostics={}
    for x,y in ORIGINAL_VIEWS.get(character,[]):
        key=f'{x},{y}'
        history=rgb(exact(registered["oblique"]["historical"]))[y,x]
        record={"historic_rgb8":history.tolist(),"readback":{}}
        for mode,pair in evidence["images"].items():
            frame=pair["oblique"]
            pixel=rgb(exact(frame["file"]))[y,x]
            sample={"rgb8":pixel.tolist(),"error":abs(pixel.astype(int)-history.astype(int)).tolist()}
            if "linear" in frame:
                sample["float32"]=frame["linear"]["samples"][key]
                sample["float32_buffer_sha256"]=frame["linear"]["rgb32"]
            record["readback"][mode]=sample
        record["repeat_float32"]={name:record["readback"][name]["float32_buffer_sha256"]==record["readback"][name+"_again"]["float32_buffer_sha256"] for name in ("on","off")}
        record["repeat_rgb8"]={name:np.array_equal(*(rgb(exact(evidence["images"][m]["oblique"]["file"])) for m in [name,name+"_again"])) for name in ("on","off")}
        diagnostics[key]=record
    ordinary=[row['original']['readback']['whole'] for row in images.values()]
    replay=validate(registered,spec,evidence,packet,approved['reconstruct_full_step'])
    improved=all(plate["closer_only"]>0 and not plate["worse_channels"] and not plate["prior_exact_now_off"] for plate in ordinary)
    outside={k:v["readback"]["outside"]["changed"] for k,v in images[job["selected_view"]].items()}
    direct=outside["base_only"]==outside["zero_bounce"]==0
    physical=bool(evidence.get("delivery"))
    results=dict(measured=pin(output/"MEASURED.json"),worker=pin(work/"PROCESS.json"),ordinary_save_or_trial_readback=physical,
                 actual_case=character,source=pin(registry),job=pin(work/"JOB.json"),backing=pin(work/"BACKING.json"),
                 private_scoring=link,sampler=evidence['mode'],native_candidates=evidence['candidates'],ordinary=source_proof,
                 authorized=evidence['authorized'],selected_camera=job['selected_view'],box=job['box'],channel_replay=replay,
                 clamp_channels=clamp,atlas=metrics,registered=registered,images=images,
                 selected_frame_outside_changes=outside,both_views_improved_no_increase=improved,
                 outside_direct_and_zero_bounce_unchanged=direct,
                 texture_neighbours=pin(output/"GRADIENT.json"),seam_evidence=pin(output/"SEAMS.json"),
                 neighbour_totals=gradient["all"],neighbour_gate=gradient["passes"],remote_lee_points=diagnostics,
                 numerical_and_projection_conditions=metrics["numeric_gate_only"] and metrics["normal_changed"]==0 and improved and direct and gradient["passes"],
                 automatic_writing_or_user_delivery_credit=False,
                 elapsed_s=perf_counter()-start,script=pin(Path(__file__)))
    save(work/"DIAGNOSTIC.json",results)
    print(work.name,evidence['role'],evidence['authorized'],metrics["reduction_fraction"],metrics['normal_changed'],metrics['worse_channels'],
          [(z['before_l1'],z['after_l1'],z['worse_channels'],z['prior_exact_now_off']) for z in ordinary],outside,flush=True)



def decode(proposed,h,field):
    result=[]
    for entry in proposed:
        x,y=entry["texel_top_left"]
        dr,dg,db=entry[field]
        assert all(type(i) is int for i in (x,y,dr,dg,db))
        assert max(abs(dr),abs(dg),abs(db))<=255
        result.append([x,h-1-y,dr,dg,db])
    assert len(result)==len(set((x,y) for x,y,*_ in result))
    return np.asarray(result,np.int32).reshape(-1,5)


def execute(case,approved,label,forecast,delivery=None,box=None,selected_view="front",grade_only=False,control=None,registry=None,full=False,release="SCORING_LOCK.json"):
    lock=verified(approved,release)
    if grade_only:
        path=(FIX/label).resolve(strict=True)
        assert path.parent==FIX
        assert read(path/"BACKING.json")["lock"]==lock
        return grade(path)
    origin,scope,original=public(case,control,registry)
    short={k:scope[k] for k in ('blend','native','material_slot','object_name','uv_map','views','writable_faces',
                                'protected_faces','texel_interpolation','units_m','frame')}
    short["colour_source"]={"current":scope["colour_source"]["current"]}
    if control:
        assert control=="shared" and delivery
        short["control"]=control
    if case in ORIGINAL_VIEWS:
        short['remote_qa']=ORIGINAL_VIEWS[case]
    job={"subject":case,"entry":short,"box":dict(zip(("x1","y1","x2","y2"),box)) if box else original,
         "selected_view":selected_view}
    if registry:
        job["registry"]=registry
    file=(ROOT/forecast).resolve(strict=True)
    assert file.relative_to(ROOT).parts[0] in ("consumer","engineering") and file.suffix.lower()==".json"
    request=read(file)
    assert request["request"]["box"]==job["box"]
    rows=request["value"]["footprint"]["proposed"]
    assert rows
    key="full_delta_rgb" if full else "delta_rgb"
    assert not (full and delivery)
    if delivery:
        source=(ROOT/delivery).resolve(strict=True)
        assert source.suffix==".blend" and source.relative_to(ROOT).parts[0] in ("consumer","engineering")
        job["delivery"]=pin(source)
    else:
        job["requested"]=rows
        h=rgb(exact(scope["colour_source"]["current"]["image"])).shape[0]
        job["predictions"]=decode(rows,h,key).tolist()
    receipt=dict(lock=lock,ordinary=pin(file),reconstruct_full_step=full,delta_field=key,
                 public=pin(origin),script=pin(Path(__file__)),launch=pin(HERE/"spawn107.py"),clock=perf_counter())
    work=folder(label)
    save(work/"BACKING.json",receipt)
    save(work/"JOB.json",job)
    run(work,work/"JOB.json")
    grade(work)


if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("case",choices=list(SUBJECTS))
    ap.add_argument("approved")
    ap.add_argument("label")
    ap.add_argument("--delivery")
    ap.add_argument("--forecast",required=True)
    ap.add_argument("--control",choices=("shared",))
    ap.add_argument("--registry")
    ap.add_argument("--release",default="SCORING_LOCK.json")
    ap.add_argument("--full",action="store_true")
    ap.add_argument("--box",type=int,nargs=4)
    ap.add_argument("--selected-view",choices=VIEW,default="front")
    ap.add_argument("--grade-only",action="store_true")
    execute(**vars(ap.parse_args()))
