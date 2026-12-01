"""Independently score saved Face files against the withheld approved native shape."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from face_freeze import CASES, ORIGINAL, RAW, ROOT, copy, get, pin, require, run, save

PRIVATE = ROOT / "private_scoring"
LOCK = PRIVATE / "LOCKED_TRUTH.json"
EPS_M = 1e-6
IDENTITY_FIELDS = ("faces", "loops", "polygons", "authored", "matrix", "material_indices")


def load(r):
    path = Path(r["path"])
    require(pin(path)==r,"Frozen private native array bytes changed")
    with np.load(path,allow_pickle=False) as archive:
        return {name:archive[name] for name in archive.files}


def equal_axes(a,b):
    return {key:np.array_equal(a[key],b[key]) for key in IDENTITY_FIELDS}


def world(row):
    return row["points"].astype(np.float64) @ row["matrix"][:3,:3].T + row["matrix"][:3,3]


def common(a,b):
    return {k:np.array_equal(a[k],b[k]) for k in (*IDENTITY_FIELDS,"points","base","normals")}


def calibrate():
    """Freeze the oracle only after the normal/damaged registrations are sealed."""
    started=perf_counter_ns()
    qualified = get(ROOT/"QUALIFIED.json")
    require(qualified["status"]=="pass" and not qualified["private_reference_opened"],
            "Public shared registration must be sealed before opening approved shape")
    PRIVATE.mkdir(exist_ok=False)
    public=get(ORIGINAL/"PUBLIC.json")
    row=next(item for item in public["slots"] if item["id"]==CASES["normal"])
    source=row["reference_blend"]
    require(source==pin(source["path"]),"Archived scorer-only approved Face bytes changed")
    approved=copy(source,PRIVATE/"oracle.blend")
    paths={case:pin(ROOT/case/"input.blend") for case in CASES}
    reads,proc={}, {}
    for role,st in {**paths,"reference":approved}.items():
        reads[role],proc[role]=run(PRIVATE/("before_"+role),Path(st["path"]),"readback")
    fields = {role:load(row["arrays"]) for role,row in reads.items()}
    d,n,ref=(fields[k] for k in ("damaged","normal","reference"))
    require(all(common(n,ref).values()) and all(equal_axes(d,ref).values()),
            "Frozen Face scene no longer provides same-source native ground truth")
    shift=world(ref)-world(d)
    changed=np.any(d["points"]!=ref["points"],axis=1)
    reg = get(ROOT/"damaged/REGISTRATION.json")
    groups = reg["hard_regions"]
    affected = {k:int(changed[v].sum()) for k,v in groups.items()}
    allowed = np.zeros(len(changed), dtype=bool)
    allowed[reg["transition_vertices"]] = True
    mask=PRIVATE/"PRIVATE_NATIVE_TARGETS.npz"
    with mask.open("xb") as f:
        np.savez_compressed(f,native_damage_mask=changed,ideal_world_displacement=shift,
                            registered_allowed=allowed)
    meta={"status":"pass","report_scope":"PRIVATE SCORES ONLY. Never part of product config or caller-visible assets.",
          "public_lock":pin(ROOT/"FROZEN_DESIGN.json"),"joint_qualification":pin(ROOT/"QUALIFIED.json"),
          "approved_original_file":source,"exact_current_control_arrays_match_approved":common(n,ref),
          "source_correspondence":equal_axes(d,ref),"private_targets":pin(mask),"native_reads":reads,
          "processes":proc,"original_damage_support_count":int(changed.sum()),
          "protected_already_affected_counts":affected,
          "historical_changes_outside_legal_transition":int(np.count_nonzero(changed&~allowed)),
          "original_damage_peak_mm":float(np.linalg.norm(shift[changed],axis=1).max()*1000),
          "reportable_movement_threshold_mm":EPS_M*1000,
          "wall_ns":perf_counter_ns()-started}
    save(LOCK,meta)
    print("Face native truth frozen privately; no private scores inspected by the product.")


def magnitude_summary(dist):
    if not len(dist):
        return {"n":0,"rms_mm":0.0,"p95_mm":0.0,"peak_mm":0.0}
    return {"n":len(dist),"rms_mm":float(np.sqrt(np.mean(dist*dist))*1000),
            "p95_mm":float(np.quantile(dist,.95)*1000),"peak_mm":float(dist.max()*1000)}


def score_state(before, out, ref, affected, reg):
    base,after,truth=(world(a) for a in (before,out,ref))
    motion=after-base
    error=after-truth
    result={"primary_truth_error_by_native_vertex":
            {"damage_domain":magnitude_summary(np.linalg.norm(error[affected],axis=1)),
             "normal_domain":magnitude_summary(np.linalg.norm(error[~affected],axis=1))}}
    if affected.any():
        ideal = truth[affected]-base[affected]
        axis = ideal/np.linalg.norm(ideal, axis=1)[:,None]
        signed=np.einsum("ij,ij->i",error[affected],axis)
        lateral=np.linalg.norm(error[affected]-signed[:,None]*axis,axis=1)
        overshoot=np.maximum(signed,0.0)
        result["damage_shape_detail"] = {
            "outward_overshoot_more_than_epsilon_count":int((signed>EPS_M).sum()),
            "positive_overshoot":magnitude_summary(overshoot),
            "remaining_recess":magnitude_summary(np.maximum(-signed,0.0)),
            "orthogonal_error":magnitude_summary(lateral)}
    displ=np.linalg.norm(motion,axis=1)
    moved=displ>EPS_M
    touched=displ>0
    result["amplitude"]={"coordinates_changed_exactly":int(touched.sum()),
                         "coordinates_changed_above_epsilon":int(moved.sum()),
                         "damaged_coordinates_changed_above_epsilon":int(np.count_nonzero(affected&moved)),
                         "normal_coordinates_changed_above_epsilon":int(np.count_nonzero(~affected&moved)),
                         "maximum_total_mm":float(displ.max()*1000),
                         "normal_movement_summary":magnitude_summary(displ[~affected]),
                         "peak_native_vertex":int(displ.argmax()) if touched.any() else None,
                         "actual_world_centroid_m":np.average(base[touched],axis=0,weights=displ[touched]).tolist() if touched.any() else None}
    outside=np.ones(len(displ),dtype=bool)
    outside[reg["transition_vertices"]]=False
    protect={}
    for label,ids in {**reg["hard_regions"],"outside_transition":np.flatnonzero(outside)}.items():
        protect[label]={"domain_count":len(ids),"exact_coordinate_changes":int(touched[ids].sum()),
                        "more_than_epsilon_count":int(moved[ids].sum()),
                        "peak_movement_mm":float(displ[ids].max(initial=0.0)*1000)}
    result["hard_protection_scores"]=protect
    return result, motion


def parse_saved(path, directory, current):
    read,process=run(directory,path,"readback")
    actual=load(read["arrays"])
    equal={"source_mesh":equal_axes(current,actual), "unchanged_authored_base":np.array_equal(current["base"],actual["base"])}
    require(all(equal["source_mesh"].values()) and equal["unchanged_authored_base"],
            "Saved Face file differs from original authored coordinates, topology or appearance binding")
    require(any(k["name"]=="Human Eye · Local Lift" and k["weight"]==1.0 and not k["mute"] for k in read["keys"]),
            "Saved Face file lacks the enabled and named editable shape layer")
    return actual,{"file":read["file"],"native":pin(directory/"NATIVE.json"),"process":process,"exact_authoring_guard":equal}


def score(generation, results):
    began=perf_counter_ns()
    truth=get(LOCK)
    folder=PRIVATE/generation
    folder.mkdir(exist_ok=False)
    ref=load(truth["native_reads"]["reference"]["arrays"])
    maskref=truth["private_targets"]
    targets=load(maskref)
    require(str(results["source_note"]).strip(), "Outcome manifest must bind absent files to actual runtime status")
    carries={}
    deltas={}
    saved_arms=set()
    for case in CASES:
        current=load(truth["native_reads"][case]["arrays"])
        reg=get(ROOT/case/"REGISTRATION.json")
        affected=targets["native_damage_mask"] if case=="damaged" else np.zeros(len(current["points"]),dtype=bool)
        zero,_=score_state(current,current,ref,affected,reg)
        lookup={"before":{"status":"no_change_control","scores":zero}}
        for arm,lane in results["cases"][case].items():
            path=lane.get("saved_path")
            receipt=lane.get("receipt")
            if receipt:
                require(pin(receipt["path"])==receipt,"Actual runtime receipt changed after handoff")
            if path is None:
                require(lane["status"]!="saved","An alleged saved trial has no actual .blend")
                if lane["status"] == "no_repair":
                    live = []
                    for name in ("before_probe","after_probe"):
                        source = lane[name]
                        require(pin(source["path"])==source,"Live native abstention probe changed")
                        text = get(source["path"])["response"]["result"]["result"]
                        line, = [line for line in text.splitlines() if line.startswith("QA021=")]
                        live.append(json.loads(line.partition("=")[2]))
                    require(live[0] == live[1] and live[0]["keys"] == []
                            and live[0]["evaluated"] == sha256(current["points"].tobytes()).hexdigest(),
                            "The actual abstention did not preserve the independent original coordinates")
                    row = {**zero, "damage_rms_improvement_percent":0.0 if affected.any() else None}
                    lookup[arm]={"status":"observed_unchanged_without_saved_candidate","receipt":receipt,
                                 "independently_bound_live_readback":live[0],"scores":row}
                    deltas[case,arm]=np.zeros_like(world(current))
                else:
                    lookup[arm]={"status":lane["status"],"receipt":receipt,"score":"No actual saved candidate for this arm."}
                continue
            actual,proof=parse_saved(Path(path),folder/(case+"_"+arm),current)
            row,delta=score_state(current,actual,ref,affected,reg)
            initial=zero["primary_truth_error_by_native_vertex"]["damage_domain"]["rms_mm"]
            end=row["primary_truth_error_by_native_vertex"]["damage_domain"]["rms_mm"]
            row["damage_rms_improvement_percent"] = (1-end/initial)*100 if initial else None
            lookup[arm]={"status":"independently_reopened_and_scored","proof":proof,"receipt":receipt,"scores":row}
            deltas[case,arm]=delta
            saved_arms.add((case,arm))
        carries[case]=lookup
    fields=None
    if ("damaged","fixed") in deltas and ("damaged","repair") in deltas:
        a,b=(deltas["damaged",x] for x in ("fixed","repair"))
        a_size=np.linalg.norm(a,axis=1)
        b_size=np.linalg.norm(b,axis=1)
        fields={"both_actual_files_saved":{("damaged","fixed"),("damaged","repair")} <= saved_arms,
                "max_nonzero_displacement_field_difference_mm":float(np.linalg.norm(a-b,axis=1).max()*1000),
                "support_symmetric_difference_above_epsilon":int(np.count_nonzero((a_size>EPS_M)!=(b_size>EPS_M))),
                "shared_nonzero_support_above_epsilon":int(np.count_nonzero((a_size>EPS_M)&(b_size>EPS_M)))}
    final={"status":"pass","score_basis":pin(LOCK),"admission_source":results["source_note"],"cases":carries,
           "field_comparison_of_actual_endpoints":fields,"scope":"Same frozen 018 Face native geometry only. Geometry score and accepted product safety evidence are independent.",
           "wall_ns":perf_counter_ns()-began}
    print(save(folder/"SCORES.json",final))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("calibrate","score"))
    parser.add_argument("--manifest",type=Path)
    parser.add_argument("--generation",default="score_001")
    options=parser.parse_args()
    if options.mode=="calibrate":
        calibrate()
    else:
        if not options.manifest:
            parser.error("--manifest required")
        score(options.generation,get(options.manifest))
