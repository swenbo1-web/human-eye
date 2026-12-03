"""Score one actual saved and independently reopened 061 detail, after technical admission."""
from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from baseline061 import (ROOT, PRIVATE, SOURCE_CURRENT, arrays, authorities, scope_and_line)
from adapter060 import changed_qualified_polygon, native_capture
from lineage061 import activation_receipt, normalize, zero_source_error
from material061 import pair_tiles, require
from metrics061 import all_domains
from witness061 import measure_mark, project_guide
from score046 import pin, put, read


def captured(leaf):
    p=leaf/"NATIVE.json"
    stamp=pin(p)
    record=read(p)
    meta,identity,data=native_capture(stamp,record["arrays"])
    return meta,identity,data,stamp


def raw_reopen(detail, reopened):
    result=read(detail/"RESULT.json")
    cold=read(reopened/"RESULT.json")
    require(result["status"]=="saved_requires_independent_cold_toggle" and result["actual_activations"]==1
            and cold["status"]=="independent_cold_toggle_pass" and cold["toggle_sequence"]==[1,0,1]
            and cold["source_unchanged"] and cold["actual_writes_to_delivery_file"]==0
            and cold["pid"]!=result["pid"],"No proven independently reopened applied detail score")
    gate=detail/"INDEPENDENT_GATE.json"
    reviewed=read(gate)
    ask=detail/"AWAIT_INDEPENDENT_GATE.json"
    staged=detail/"states/detail"
    binding=read(ask)
    require(reviewed["status"]=="allow_research_save" and reviewed["binding"]==binding
            and read(detail/"CONTACT_COMPARE.json")["status"]=="pass"
            and pin(detail/"CONTACT_COMPARE.json")["sha256"]==binding["actual_contact"]
            and pin(staged/"NATIVE.npz")["sha256"]==binding["actual_coordinates"]
            and pin(staged/"IMAGES.json")["sha256"]==binding["review_images"],
            "Actual contact or independent save guard was not passed")
    candidate=pin(Path(result["detail_blend"]))
    require(candidate["sha256"]==result["detail_sha256"]
            and Path(cold["actual_source_file"]).resolve()==Path(candidate["path"]),
            "Independently opened file is not the actual authorized saved candidate")
    definition=reopened/"PLAN.json"
    require(read(definition)["input"]==candidate and all(read(leaf/"CLOSED.json")["exit_code"]==0 for leaf in (detail,reopened)),
            "The captured accepted write or separate reopen did not release")
    states={}
    for label in ("enabled","disabled","enabled_again"):
        meta,source,native,point=captured(reopened/"states"/label)
        require(source==candidate["sha256"] and meta["pid"]==cold["pid"],
                "Fresh toggle does not refer to actual delivery")
        states[label]=(native,point)
    stage_meta,stage_source,stage_native,stage_pin=captured(staged)
    enabled=states["enabled"][0]
    require(stage_source==binding["source_sha256"] and stage_meta["pid"]==result["pid"]
            and set(stage_native)==set(enabled)
            and all(np.array_equal(stage_native[field],enabled[field]) for field in enabled),
            "The cold enabled state does not match the observed staged native state")
    return {"saved":candidate,"actual_trial":pin(detail/"RESULT.json"),"fresh_toggle":pin(reopened/"RESULT.json"),
            "actual_technical_gate":pin(gate),"actual_technical_request":pin(ask),"staged":stage_pin},states


def gradient(zero,active,parents,scale):
    worst=(0.,None)
    flips=[]
    for row,children in parents.items():
        for child in children:
            ids=list(child.nodes)
            a,b=(v["world"][ids]*scale for v in (zero,active))
            old=(a[1:]-a[:1]).T
            newer=(b[1:]-b[:1]).T
            delta=newer-old
            # World tangent displacement field from its genuine affine
            # Jacobian restricted to this actual zero-state planar triangle.
            g=float(np.linalg.norm(delta@np.linalg.pinv(old),ord=2))
            if g>worst[0]:
                worst=(g,child.row)
            w0,w1=np.cross(old[:,0],old[:,1]),np.cross(newer[:,0],newer[:,1])
            require(min(np.linalg.norm(w0),np.linalg.norm(w1))>0,"Physical detail child became degenerate")
            if w0@w1<=0.:
                flips.append((row,child.row))
    return {"maximum_per_child_displacement_gradient":worst[0],"worst_actual_triangle":worst[1],"facing_flips":flips}


def score(detail,reopened,output):
    begin=perf_counter_ns()
    plan,public,(original_stage,healthy_stage),plan_pin,_=authorities()
    fixed_baseline=PRIVATE/"baseline/BASELINE_001.json"
    prior=read(fixed_baseline)
    require(pin(fixed_baseline)["sha256"]=="009ad0fe177238b6cd1c85b73c75521d614613588ee61ff9b38820b912d337dd"
            and prior["status"]=="fixed_baseline_only" and prior["official_public_plan"]==plan_pin,
            "The fixed before-only baseline changed before reading the saved trial")
    saved,states=raw_reopen(detail,reopened)
    active,on=states["enabled"]
    zero,off=states["disabled"]
    restored,restored_file=states["enabled_again"]
    original,orig=original_stage
    healthy,health=healthy_stage
    domain,mark_faces,guide_faces,marks,pieces=scope_and_line(plan,public,original)
    lineage_path=ROOT/"research/zero_001/LINEAGE.npz"
    lineage=arrays(prior["actual_zero_lineage_corroboration"]["lineage"])
    source_rows=set(domain["inspection"])|guide_faces
    parents=normalize(original,active,lineage,source_rows)
    require(not ((source_rows-set(domain["unknown_kept"]))-set(parents)),
            "Readback lost a required originally verified surface")
    actual_motion=activation_receipt(original,zero,active,restored,lineage["new_vertex"],1000.)
    require(actual_motion["nonzero_actually_moved"]>0
            and actual_motion["actual_total_mm"]<=plan["dose"]["original_total_mm"]
            and actual_motion["actual_peak_mm"]<=plan["dose"]["original_per_node_mm"],
            "Actual independently reopened controls exceeded the original dose")
    zero_result=zero_source_error(original,zero,parents,1000.)
    visible_proof=project_guide(plan["guide_pieces"],parents,original,zero,active,1000.)
    require(visible_proof["all_source_segments_checked"] and visible_proof["continuous_maximum_motion_mm"]==0.,
            "The saved continuous guide actually moved or could not be read")
    rates=gradient(zero,active,parents,1000.)
    require(not rates["facing_flips"] and rates["maximum_per_child_displacement_gradient"]<=plan["dose"]["original_slope_cap"],
            "Derived saved triangles did not preserve original edge-slope or orientation gate")
    requested={row["source_triangle"]:row for row in plan["dose"]["marks"]}
    marks_evidence=[]
    for marker in public["marks"]:
        row=marker["triangle"]
        observation=measure_mark(marker,parents,original,zero,active,1000.,plan["outward_world"])
        goal=requested[row]["target_mm_interval"]
        amount=observation["actual_outward_detail_mm"]
        marks_evidence.append({**observation,"desired_public_mm_interval":goal,
                               "remaining_public_mm_interval":[v-amount for v in goal]})
    tiles,unknown,split=pair_tiles(original,healthy,active,parents,domain["inspection"],marks,pieces,
                                   set(domain["unknown_kept"]),1000.,changed_polygon=changed_qualified_polygon(original,healthy))
    scores=all_domains(tiles,set(domain["excluded_direct_inputs"]),set(domain["excluded_additional_common_corner_strict"]),
                       1000.,1e-10,plan["outward_world"])
    receipt={"status":"scored_independently_reopened_private_detail","only_one_active_research_candidate":saved,
             "fixed_public_method":plan_pin,"fixed_before":pin(fixed_baseline),"authorized_original":orig,
             "authorized_healthy_private":health,"fresh_actual_native":{"on":on,"off":off,"restored":restored_file},
             "old_source_triangle_and_loop_lineage":pin(lineage_path),"actual_fixed_original_controls_and_dose":actual_motion,
             "zero_reproduction":zero_result,"actual_original_slope_and_facing":rates,
             "continuous_guide":visible_proof,"public_requested_marks":marks_evidence,
             "private_disjoint_and_strict_scoring":scores,"frozen_unknown_reasons":unknown,
             "actual_reference_quad_identity":split,"separate_actual_visual_result_is_required":True,
             "elapsed_ns":perf_counter_ns()-begin}
    output.parent.mkdir(parents=True,exist_ok=True)
    put(output,receipt)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("detail",type=Path)
    parser.add_argument("reopened",type=Path)
    parser.add_argument("--out",type=Path,default=PRIVATE/"baseline/ACTUAL_SCORE_001.json")
    args=parser.parse_args()
    score(args.detail,args.reopened,args.out)
