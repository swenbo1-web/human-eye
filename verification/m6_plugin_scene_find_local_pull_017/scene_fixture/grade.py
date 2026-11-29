"""Bind actual App replies to independent whole-scene fixture truth."""

from __future__ import annotations

import argparse
from base64 import b64decode
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from engineering_spatial import COMMON_ANGLES,Source,get_view,projected_overlap
from prepare import SECRET,load,pin,save


def checked(ref):
    current=pin(ref["path"])
    if current!=ref:
        raise ValueError("Sealed artifact changed")
    return Path(current["path"])


def text_and_images(action):
    raw=action["reply"]
    assert not raw["isError"]
    blocks=raw["content"]
    text,=[v["text"] for v in blocks if v["type"]=="text"]
    images=[b64decode(v["data"],validate=True) for v in blocks if v["type"]=="image"]
    return json.loads(text),len(text.encode("utf8")),sum(map(len,images)),len(images)


def versioned_app(readback,folder,native,payload):
    primary=None
    details={}
    observed=[]
    for action_pin in readback["calls"]:
        path=checked(action_pin)
        assert path.is_relative_to(folder)
        ca=load(path)
        if ca["server"]!="human_eye_scene" and not ca["tool"].startswith("inspect"):
            continue
        data,txt,images,nimg=text_and_images(ca)
        if data["source_version_sha256"]!=native["source_sha256"]:
            raise ValueError("App reply does not carry this native receipt's version")
        ref=ca["arguments"].get("evidence_ref")
        if ref:
            assert data["region"]["evidence_ref"]==ref
            details[ref]=(data,ca,action_pin)
        else:
            assert data==payload
            primary=action_pin
        observed.append(dict(tool=ca["tool"],ref=ref,source=action_pin,text_bytes=txt,image_png_bytes=images,
                             image_count=nimg,roundtrip_ns=ca["end_ns"]-ca["begin_ns"]))
    assert primary is not None
    advertised=[p["evidence_ref"] for p in payload["candidates"]+payload["additional_region_refs"]]
    assert set(advertised)==set(details)
    return primary,details,observed


def candidate_match(native,truth,case,design,details):
    with np.load(checked(case["native"]["npz"]),allow_pickle=False) as n:
        world=dict(n)
    with np.load(checked(truth["native_domain"]),allow_pickle=False) as n:
        domain={i:n[i] for i in ("d1","d2")}
        shifts=world["world"]-n["original_world"]
    minimum=design["qualification"]["minimum_ray_depth"]
    metadata=load(checked(case["native"]["json"]))
    blocker=None
    for obj in metadata["objects"]:
        if obj["name"]=="Object 02":
            matrix=np.asarray(obj["matrix"],dtype=np.float64)
            assert np.array_equal(matrix[:3,:3],np.diag(np.diag(matrix[:3,:3])))
            x=matrix[:3,3]
            h=np.abs(np.diag(matrix[:3,:3]))*.5
            blocker=[x-h,x+h]
    source=Source(world,blocker)
    views=native["registered_views"]
    treated=[]
    for c in native["verified_candidates"]:
        mate,_,receipt=details[c["evidence_ref"]]
        published=mate["region"]
        for key in ("yaw","kind","crop_window_xyxy","representative_world","status","witnesses","same_surface_other_views"):
            assert c[key]==published[key]
        verified=[]
        errors=[]
        nonvisible=[]
        for witness in c["witnesses"]+c["same_surface_other_views"]:
            if float(witness["yaw"]) not in COMMON_ANGLES:
                continue
            if witness["status"]!="verified_visible_native_surface":
                nonvisible.append(witness)
                continue
            try:
                verified.append(source.verify(witness,views))
            except (KeyError,ValueError,TypeError) as err:
                errors.append(dict(witness=witness,error=str(err)))
        by_site={}
        for tag,mask in domain.items():
            measures=[]
            for witness in verified:
                ids=witness["vertices"]
                weight=np.asarray(witness["barycentric"])
                local=float(np.linalg.norm(weight@(shifts[ids]*mask[ids,None])))
                if local>=minimum:
                    measures.append(dict(yaw=witness["yaw"],triangle=witness["triangle"],local_delta=local))
            if measures:
                by_site[tag]=measures
        treated.append(dict(reference=c["evidence_ref"],source_reply=receipt,kind=c["kind"],yaw=c["yaw"],
               status=c["status"],representative_world=c["representative_world"],matched_source_patches=list(by_site),
               actual_patch_displacement_witnesses=by_site,verified_common_witnesses=verified,errors=errors,
               nonvisible_transferred_witnesses=nonvisible,
               artistic_defect_confirmed=c.get("artistic_defect_confirmed") is True or c["status"]=="confirmed_defect"))
    abstention=[]
    for row in native.get("visibility_unknown_regions",[]):
        yaw=float(row["yaw"])
        if yaw not in COMMON_ANGLES:
            continue
        view=get_view(views,yaw)
        patch=world["world"][domain["d2"]]
        pmin,pmax=projected_overlap(patch,view)
        pixel=np.asarray(row["pixel_rc"])
        overlaps=bool(np.all(pmin<=pixel)&np.all(pixel<=pmax))
        first=source.first_blocker(view,pixel)
        abstention.append(dict(reported=row,actual_017_screen_first_hit=first,
              overlaps_frozen_internal_patch=overlaps,
              qualified=(overlaps and first and row["status"]=="unknown_due_to_obstruction")))
    return treated,abstention


def fold_match(current,native,truth):
    frozen=truth["registered_observations"]["View 01"]["fold"]
    tris={row["source_triangle"] for row in frozen["bound_unchanged_front_rows"]}
    affected=[]
    for c in current:
        if any(n["triangle"] in tris for n in c["verified_common_witnesses"]):
            affected.append(c["reference"])
    definite=any(c["artistic_defect_confirmed"] and c["reference"] in affected for c in current)
    return dict(candidates_bound_to_fold=affected,confirmed_defect_at_fold=definite,
                global_defect_confirmation=native["artistic_defect_confirmed"],
                passed=not (definite or (native["artistic_defect_confirmed"] and not affected)) )


def grade(top,output):
    start=perf_counter_ns()
    output.mkdir(parents=True,exist_ok=False)
    freeze=load(SECRET/"ENGINEERING_GATE.json")
    checked(freeze["rules"])
    truth=load(checked(freeze["truth"]))
    design=load(checked(truth["design"]))
    types={slot:name for name,slot in truth["state_to_slot"].items()}
    record=load(top)
    results={}
    base_native=[]
    for ledger in record["records"]:
        slot,arm=ledger["id"],ledger["arm"]
        gate=checked(ledger["receipt"])
        live=load(gate)
        assert ledger["status"]==live["status"]=="pass"
        expected=truth["cases"][slot]
        assert live["owned_input"]["sha256"]==expected["asset"]["sha256"]==pin(live["owned_input"]["path"])["sha256"]
        if arm=="A":
            base_native.append(dict(case=types[slot],receipt=ledger["receipt"],wall_ns=live["end_ns"]-live["began_ns"],
                         calls=len(live["calls"]),ordinary_native_only=True))
            continue
        archive,=list((gate.parent/"human_eye_scene_native").rglob("NATIVE.json"))
        decoded=load(archive)
        assert decoded["source_object"]==truth["object"] and decoded["native_pid"]==live["owned_blender_pid"]
        public_path=archive.with_name("PUBLIC_RESULT.json")
        exposed=load(public_path)
        primary,details,clock=versioned_app(live,gate.parent,decoded,exposed)
        verified,blocked=candidate_match(decoded,truth,expected,design,details)
        hits={k:[c["reference"] for c in verified if k in c["matched_source_patches"] and not c["errors"]] for k in ("d1","d2")}
        combined=any(left!=right for left in hits["d1"] for right in hits["d2"])
        fold=fold_match(verified,decoded,truth)
        emitted_obscured=exposed["obstructed_unresolved"]
        assert all(any(all(v==o["reported"].get(k) for k,v in row.items()) for row in emitted_obscured) for o in blocked)
        uncertainty=any(x["qualified"] for x in blocked)
        claims_hidden=bool(hits["d2"])
        report=dict(case=types[slot],slot=slot,app=ledger["receipt"],native=pin(archive),public=pin(public_path),
              actual_initial_call=primary,actual_tool_details=clock,candidates=verified,independently_qualified_patch_hits=hits,
              found_two_distinct_patches=combined,fold=fold,actual_public_obscured_rows=exposed["obstructed_unresolved"],
              reported_unknown=blocked,source_bound_unknown=uncertainty,claimed_hidden_patch_as_observed=claims_hidden,
              timing=dict(total_owned_cell_ns=live["end_ns"]-live["began_ns"],
                          raw_blender_wall_ns=decoded["blender_wall_ns"],raw_blender_cpu_ns=decoded["blender_process_cpu_ns"]),
              source_sizes={k:decoded[k] for k in ("source_vertices","source_triangles","full_expanded_source_count")})
        results[types[slot]]=report
        save(output/f"{slot}.json",report)
    gates=dict(two_distinct_supported_visible_patches=results["multi"]["found_two_distinct_patches"],
               natural_fold_not_reported_as_certain_defect=results["baseline"]["fold"]["passed"],
               occlusion_retains_source_bound_unknown=(results["covered"]["source_bound_unknown"]
                   and not results["covered"]["claimed_hidden_patch_as_observed"]),
               every_common_angle_native_witness_exact=all(not c["errors"] for row in results.values()
                                                           for c in row["candidates"]))
    return save(output/"RESULT.json",dict(status="pass" if all(gates.values()) else "fail",
                actual_app_source=pin(top),independent_gate=pin(SECRET/"ENGINEERING_GATE.json"),
                strict_gates=gates,source_cases=results,ordinary_a_control=base_native,
                model_slots_eligible=4 if all(gates.values()) else 0,wall_ns=perf_counter_ns()-start))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--actual",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    opt=p.parse_args()
    print(grade(opt.actual,opt.out))
