"""Independently reopen and grade a joint proposal against the 026 actual grids."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from run027 import PRIOR, ROOT, checked, guide_bank, need, now, pin, put, read
from truth026 import compare

EXPECTED={"face":3,"holdout":2,"new_config":2}


def private_for(name, out):
    if name=="holdout":
        return PRIOR/"fixture_026a/truth_private/holdout/PRIVATE.json"
    face=PRIOR/"fixture_026_face_d/truth_private/face/PRIVATE.json"
    if name=="face":
        return face
    row=read(ROOT/"intake/new_config.json")
    bank=guide_bank(row)
    approved, = [x for x in bank["guides"] if x["target_id"]==row["target_id"]]
    ids={item["triangle"] for item in approved["points"]}
    source=read(face)
    reference=source["valid_target_intent"]
    reference["points"]=[pt for pt in reference["points"] if pt["triangle"] in ids]
    need(len(reference["points"])==len(approved["points"])==len(ids),"Additional same-role permit lacks independent points")
    reference["target_vertex_ids"]=sorted({v for pt in reference["points"] for v in pt["native_vertices"]})
    file=out/"NEW_CONFIG_PRIVATE_SCORING.json"
    put(file,source)
    return file


def native_arrays(result):
    f=checked(result["independent_reopen"]["arrays"])
    with np.load(f,allow_pickle=False) as records:
        return {name:records[name] for name in records.files}


def quality(name,leaf,out,old_dir=None,external_delivery=None,external_preview=None):
    start=now()
    out.mkdir(parents=True,exist_ok=False)
    private=private_for(name,out)
    receipt=leaf/"PRODUCT_REOPEN.json" if external_delivery is None else external_delivery
    status=leaf/"RESULT.json"
    stage=leaf/"STAGE.json"
    if external_delivery is None:
        if read(status)["status"]!="saved_verified":
            put(out/"QUALITY.json",{"status":"not_saved","reason":pin(status),"wall_ns":now()-start})
            return
        reviewed=read(stage)
        p=reviewed["preview"]
        check=reviewed["review"]["checks"]["contact_and_face_orientation"]
    else:
        p=read(external_preview)
        check=None
    compare(private,receipt,out/"native")
    fresh=read(out/"native/INDEPENDENT_SCORE.json")
    old_name="holdout_sparse" if name=="holdout" else "face_sparse"
    old_score=old_dir or PRIOR/"engineering/live_002"/old_name/"truth_026/INDEPENDENT_SCORE.json"
    old=read(old_score)
    original,actual=native_arrays(old),native_arrays(fresh)
    for field in ("matrix","triangles","loops","polygons"):
        need(np.array_equal(original[field],actual[field]),"Native baseline identity changed")
    old_world,new_world=(a["world"] for a in (original,actual))
    old_local,new_local=(a["local"] for a in (original,actual))
    groups={v for pt in fresh["sparse_points"] for v in pt["vertices"]}
    local_mismatch=np.any(old_local.view(np.uint32)!=new_local.view(np.uint32),axis=1)
    world_mismatch=np.any(old_world.view(np.uint64)!=new_world.view(np.uint64),axis=1)
    delta=np.flatnonzero(local_mismatch|world_mismatch)
    outside=[int(v) for v in delta if int(v) not in groups]
    need(sorted(p["surface_estimate"]["joint"]["marker_vertices"])==sorted(groups),
         "Public joint support and independent mark vertex union differ")
    marks=fresh["sparse_points"]
    hits=sum(abs(pt["operator_intent_residual_mm"])+.003<=.105 for pt in marks)
    bounds=[]
    measured=p["surface_estimate"]["actual_marked_target_measurement"]
    for row,truth in zip(measured,marks,strict=True):
        need(row["triangle"]==truth["triangle"] and
             abs(row["axial_change_mm"]-truth["actual_step_mm"])<1e-8,
             "Live tool output and independently reopened point differ")
        bounds.append({"triangle":row["triangle"],"value":row["axial_change_mm"],
                       "signal_interval_mm":row["interval_mm"],
                       "remaining_interval_mm":row["remaining_target_interval_mm"],
                       "entire_interval_within_tolerance":max(map(abs,row["remaining_target_interval_mm"]))<=.105,
                       "independent_intent_residual_mm":truth["operator_intent_residual_mm"]})
    movement=fresh["movement"]
    ending=fresh["end"]
    actual_checks=(check is None or (check["status"]=="pass" and check["flips"]["fail_count"]==0
                                    and check["contacts"]["new_penetration_count"]==0
                                    and check["contacts"]["unknown_pair_count"]==0))
    pass_gate=(hits==EXPECTED[name] and not outside and not movement["protected_or_outside_changed"]
               and not ending["entire_known_normal"]["moved_3um_vertices"] and movement["maximum_mm"]<=1.02
               and movement["native_maximum_edge_slope"]<=.55
               and ending["entire_registered_writable"]["overfilled_vertices"]==0 and actual_checks)
    put(out/"QUALITY.json",{"id":name,"status":"pass" if pass_gate else "fail",
               "actual":pin(out/"native/INDEPENDENT_SCORE.json"),"original_026":pin(old_score),
               "reopen":pin(receipt),"source_triangle_union":sorted(groups),
               "changed_from_026":delta.tolist(),"outside_union_bit_mismatch":outside,
               "outside_union_count":len(new_world)-len(groups),"marks":bounds,"hits":hits,
               "denominator":EXPECTED[name],"movement":movement,"original_total_mm":old["movement"]["total_mm"],
               "dose_delta_mm":movement["total_mm"]-old["movement"]["total_mm"],
               "normal_moved_above_0_003_mm":ending["entire_known_normal"]["moved_3um_vertices"],
               "independent_lid_and_outside_exact":not movement["protected_or_outside_changed"],
               "no_increased_physical_contact_or_flip":actual_checks,"wall_ns":now()-start})


if __name__=="__main__":
    cli=argparse.ArgumentParser(__doc__)
    cli.add_argument("name",choices=tuple(EXPECTED))
    cli.add_argument("--leaf",required=True,type=Path)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--original-score",type=Path)
    cli.add_argument("--baseline-only",action="store_true")
    cli.add_argument("--delivery-proof",type=Path)
    cli.add_argument("--preview-proof",type=Path)
    args=cli.parse_args()
    if args.baseline_only:
        args.out.mkdir(exist_ok=False,parents=True)
        compare(private_for(args.name,args.out),args.leaf/"PRODUCT_REOPEN.json",args.out/"native")
    else:
        quality(args.name,args.leaf,args.out,args.original_score,args.delivery_proof,args.preview_proof)
