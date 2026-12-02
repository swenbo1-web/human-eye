"""Recalculate the scoped detector against independently read coordinates."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np

import run032 as run

read, put, pin, checked, need=run.read,run.put,run.pin,run.checked,run.need


def arrays(path):
    with np.load(Path(path),allow_pickle=False) as source:
        return dict(source)


def raw(leaf,name):
    return read(leaf/(name+".json"))["result"]


def public_point_check(name,leaf,cold):
    row=run.row(name)
    reg=read(checked(row["registration"]))
    permission=row["center_permission"]
    before=arrays(checked(row["expected"]["medium_native"]["arrays"]))
    after=arrays(cold)
    reference=read(checked(row["measurement"]))["reference"]
    source=Path(reference["path"])
    need(pin(source)["sha256"]==reference["sha256"],"Approved reference differs")
    target=np.asarray(read(source)["positions_world"])
    hard=set().union(*reg["hard_regions"].values())
    permitted=set(permission["inspection_vertices"])
    result=raw(leaf,"READ_DETECTION_POINTS")["transition_detection"]
    first=raw(leaf,"ACTUAL_TRANSITION_PREVIEW")["transition_detection"]
    draft=raw(leaf,"ACTUAL_TRANSITION_PREVIEW")
    axis=np.asarray(reg["view_direction_outward"],dtype=float)
    axis/=np.linalg.norm(axis)
    scale=reg["units_m"]*1000
    changed=np.flatnonzero(np.any(before["local"].view(np.uint32)!=after["local"].view(np.uint32),axis=1))
    before_signed=(target-before["world"])@axis*scale
    signed=(target-after["world"])@axis*scale
    motion=(after["world"]-before["world"])*scale
    lo=result["thresholds_mm"]["confirmed_within"]
    hi=result["thresholds_mm"]["confirmed_outside"]
    available=result["points"]
    seen={p["source_vertex"]:p for p in available}
    need(first["writes"]==result["writes"]==0 and first["work"]["forecast_used"] is False and
         first["binding"]["evaluated_geometry_sha256"]==result["binding"]["evaluated_geometry_sha256"]==
         draft["evaluated_geometry_sha256"] and first["image_evidence_status"]=="draft_images_not_yet_captured"
         and first["coordinate_checks"]["status"]=="pass","First ordinary output was not an actual, independent probe")
    need(not {"points"}&first.keys() and set(seen)==permitted and len(available)==len(seen)
         and not hard&seen.keys(),"Detector selected undeclared or protected sites")
    need(set(changed)<=set(draft["transition"]["writable_vertices"]) and
         result["motion"]["moved_vertices"]==first["motion"]["moved_vertices"]==len(changed)
         and not hard&set(changed),"A normal, protected or outside row actually moved")
    counts={}
    unknown=[]
    for vertex,item in seen.items():
        observed=item["classification"]
        counts[observed]=counts.get(observed,0)+1
        need(abs(item["new_displacement_mm"]-np.linalg.norm(motion[vertex])) < .000001,
             f"Motion {vertex} differs from independent native coordinates")
        if observed=="unknown":
            need(item["signed_residual_mm"] is None and item["before_signed_residual_mm"] is None
                 and item["residual_change_mm"] is None,"Unknown point got a numerical deficit")
            unknown.append(vertex)
            continue
        need(item["source_face_witness"] is not None and
             abs(signed[vertex]-item["signed_residual_mm"]) < .000001 and
             abs(before_signed[vertex]-item["before_signed_residual_mm"]) < .000001 and
             abs(signed[vertex]-before_signed[vertex]-item["residual_change_mm"]) < .000001,
             "Known detail has the wrong native source or actual residuals")
        a=signed[vertex]
        expected=("remaining_dent" if a>hi else "outward_overshoot" if a< -hi else "within_tolerance"
                  if abs(a)<=lo else "borderline")
        need(observed==expected,"A normal or borderline point was classified as a definite defect")
    other=raw(leaf,"SAME_DRAFT_AFTER_PHOTOS")["transition_detection"]
    need(other["binding"]["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"] and
         other["images"] and other["motion"]==first["motion"],"Actual images did not augment the same unchanged probe")
    old_out=read(checked(row["expected"]["baseline_full_measure"]))["selected_measure"]["points"]
    outside=[p for p in old_out if p["classification"]=="remaining_dent" and
             p["vertex"] not in permitted and p["vertex"] not in hard]
    witnesses=[{"vertex":p["vertex"],"before_residual_mm":float(before_signed[p["vertex"]]),
                "current_residual_mm":float(signed[p["vertex"]]),"moved":p["vertex"] in set(changed)}
               for p in sorted(outside,key=lambda p:-p["signed_target_mm"])[:5]]
    need(witnesses and all(w["before_residual_mm"]>.105 and not w["moved"] and
                           w["vertex"] not in seen for w in witnesses),"Existing out-of-scope damage leaked into findings")
    return {"status":"pass","case":name,"actual_report":pin(leaf/"ACTUAL_TRANSITION_PREVIEW.json"),
            "full_scope_read":pin(leaf/"READ_DETECTION_POINTS.json"),"new_native":pin(cold),
            "residual_counts":counts,"native_scope":len(seen),"true_moved":changed.tolist(),
            "unknown":unknown,"actual_untreated_outside_dents":witnesses,
            "fixed_corner_effects":result["fixed_position_normals"],
            "protection":first["coordinate_checks"]}


def actual_external_check(leaf):
    sys.path.insert(0,str(run.SOURCE))
    from human_eye_plugin.local_refine_detection import coordinate_effects
    need(Path(sys.modules[coordinate_effects.__module__].__file__).resolve().is_relative_to(run.SOURCE.resolve()),
         "Wrong detector module was loaded for the same-data witness")
    stage=read(leaf/"STAGE.json")
    source=stage["external_native_vertex"]["vertex"]
    a=arrays(checked(stage["actual_native_before"]))
    b=arrays(checked(stage["actual_native_after"]))
    mask=np.zeros(len(a["evaluated"]),dtype=bool)
    mask[stage["preview"]["transition"]["writable_vertices"]]=True
    hard={}
    reg=read(checked(run.row("face")["registration"]))
    for role,indices in reg["hard_regions"].items():
        flags=np.zeros_like(mask)
        flags[indices]=True
        hard[role]=flags
    both=coordinate_effects(a["evaluated"],b["evaluated"],a["source"],b["source"],mask,hard,
                            before_key=a["key"],after_key=b["key"])
    need(both["status"]=="fail" and both["violation_source_vertices"]["evaluated_outside"]==[source] and
         both["violation_source_vertices"]["authored_key_outside"]==[source],
         "Real unauthorized vertex was not found by the same-data detector")
    need(not list((leaf/"delivery").glob("*.blend")) and
         "external" in raw(leaf,"UNPERMITTED_EXTERNAL_SAVE")["error"],
         "Stale ordinary preview produced a delivery")
    return {"status":"pass","candidate_reused":run.product_pin("B"),"control":pin(leaf/"STAGE.json"),
            "case":"face","same_data_coordinate_check":both,"verified_illegal_native_vertex":source,
            "ordinary_rejected_save":pin(leaf/"UNPERMITTED_EXTERNAL_SAVE.json")}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("case",choices=(*run.CASES,"external"))
    cli.add_argument("ordinary",type=Path)
    cli.add_argument("--native",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    if args.case=="external":
        result=actual_external_check(args.ordinary)
    else:
        need(args.native is not None,"Require cold independent proof")
        result=public_point_check(args.case,args.ordinary,args.native)
    args.out.parent.mkdir(exist_ok=True,parents=True)
    put(args.out,result)
