"""Audit 089's actual ordinary accepted/rejected edit stages, native endpoints and costs."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
from statistics import median
import sys

import numpy as np

from freeze_holdout089 import ROOT, assert_that, checked, pin, read, save
from score_holdout089 import raw_engineering_calls
from score078 import artec_data, above_fraction, boundary_angles
from ordinary084 import wire
from wind089 import measured_gui_state


ROLES={"closeup_before","closeup_preview","portrait_before","portrait_preview"}


def integrated_fields(start,trial,original,faces,patch,axis,tolerance):
    indexed=faces[patch]
    triangle=original[indexed]
    area=np.linalg.norm(np.cross(triangle[:,1]-triangle[:,0],triangle[:,2]-triangle[:,0]),axis=1)*.5
    weights=area/area.sum()

    def score(world):
        field=(world-original)[indexed]
        height=field@axis
        vectors=(field,height[...,None],field-height[...,None]*axis)
        rms=[]
        for value in vectors:
            # The exact integral of the squared linear field has diagonal 1/6 and cross 1/12 coefficients.
            vertices=np.einsum("ijk,ijk->i",value,value)
            summed=value.sum(axis=1)
            rms.append(float(np.sqrt(weights@((vertices+np.einsum("ij,ij->i",summed,summed))/12.))))
        return {"vector_rms_mm":rms[0],"axial_rms_mm":rms[1],"tangential_rms_mm":rms[2],
                "axial_outside_tolerance_mm2":float(sum(a*(above_fraction(v-tolerance)+above_fraction(-v-tolerance)) for a,v in zip(area,height,strict=True))),
                "axial_inward_excess_mm2":float(sum(a*above_fraction(-v-tolerance) for a,v in zip(area,height,strict=True))),
                "axial_outward_excess_mm2":float(sum(a*above_fraction(v-tolerance) for a,v in zip(area,height,strict=True)))}
    return score(start),score(trial)


def view_proof(leaf, ordinary):
    packet=ordinary["body"]
    images={row["role"]:row for row in packet["reviewed_draft"]["pictures"]}
    assert_that(images.keys()==ROLES,"Actual same-draft decision view lacks one of the four necessary roles")
    raw=leaf/"stdio/RX.jsonl"
    line,reply,blob=next((n,row,value) for n,row,value in wire.lines(raw) if row.get("id")==ordinary["rpc_id"] and row.get("result"))
    infos=[b64decode(part["data"],validate=True) for part in reply["result"]["content"] if part["type"]=="image"]
    matches={sha256(data).hexdigest():data for data in infos}
    assert_that(ordinary["wire"]["rx_line"]==line and ordinary["wire"]["rx_sha256"]==sha256(blob).hexdigest(),"Wrong actual ordinary view frame")
    deliveries={row["role"]:row for row in packet["originals_delivery"]["files"]}
    retained={}
    for role, item in images.items():
        original=checked(deliveries[role])
        assert_that(original.read_bytes()==matches[item["sha256"]],"A genuine same-draft actual PNG differs from its published original")
        retained[role]=pin(original)
    return {"wire":ordinary["wire"],"receipt":ordinary["detailed_receipt"],"actual_png_count":len(infos),
            "unique_png_count":len(matches),"required_openable_originals":retained}


def actual_score(leaf):
    result=read(leaf/"RESULT.json")
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    trial=calls["ACTUAL_MATCHED_MATERIAL_MODERATE_TRIAL"]
    output=trial["body"]
    accepted=calls["AUTHENTIC_REGISTERED_POINT_PREPARATION"]["body"]
    preview=output["preview_ref"]
    assert_that(accepted["selection"]["target"]["triangle"]==73260 and output["status"]=="previewed" and
                output["strength"]=="moderate" and output["scope_ref"]==accepted["scope_ref"] and not accepted["writes"],
                "The one approved independent engineering point did not produce a real ordinary moderate preview")
    files={phase:leaf/f"ACTUAL_NATIVE_{phase.upper()}.npz" for phase in ("before","preview","restored")}
    with (np.load(files["before"],allow_pickle=False) as a,np.load(files["preview"],allow_pickle=False) as b,
          np.load(files["restored"],allow_pickle=False) as z):
        start,trial_world,restored = a["world_mm"],b["world_mm"],z["world_mm"]
        faces=a["faces"]
        assert_that(np.array_equal(faces,b["faces"]) and np.array_equal(faces,z["faces"]) and np.array_equal(start,restored),
                    "A real geometry protection failure or inexact rollback occurred")
    manifest=read(checked(result["gallery"]))["cases"]["artec"]["sources"]["current"]
    with np.load(checked(manifest["native"]),allow_pickle=False) as source:
        assert_that(np.array_equal(start,source["world"]*1000.) and np.array_equal(faces,source["triangles"]),
                    "Native BASE source does not match the real registered current gallery")
    fixed,setup,_,original,canonical,allowed,damaged,hard,patch=artec_data()
    assert_that(np.array_equal(faces,canonical) and patch.sum()==524,"The exact old unmarked scoring mask was not preserved")
    axis=np.asarray(setup["direction"])
    repeat=fixed["metric"]["repeat_mm"]
    before,after=integrated_fields(start,trial_world,original,faces,patch,axis,repeat)
    d=trial_world-start
    moved=np.any(d!=0.,axis=1)
    tangential=d-(d@axis)[:,None]*axis
    protect={key:int(np.count_nonzero(mask&moved)) for key,mask in hard.items()}
    protect.update(outside=int(np.count_nonzero(moved&~allowed)),normal=int(np.count_nonzero(moved&allowed&~damaged)))
    contact_wire=calls["ACTUAL_REVIEW_CONTACT_ORIENTATION_AND_PROTECTION"]
    contact_record=contact_wire["body"]["checks"]["contact_and_face_orientation"]
    contact=contact_record["contacts"]
    flip=contact_record["flips"]
    changed=np.flatnonzero(moved[faces].any(axis=1))
    edges=boundary_angles(start,trial_world,faces,moved,fixed["metric"]["fold_increase_max_deg"])
    assert_that(contact_wire["body"]["preview_ref"]==preview and contact_record["changed_face_rows"]==changed.tolist() and
                contact_record["changed_vertex_count"]==moved.sum() and flip["checked"]==len(changed) and
                contact_record["status"]==contact["status"]==flip["status"]=="pass" and contact["completed"] and
                not any(contact[k] for k in ("unknown_pair_count","new_penetration_count","new_boundary_touch_count")) and not flip["fail_count"] and
                contact["eligible_pairs"]==len(changed)*len(faces)-len(changed)*(len(changed)+1)//2,
                "Native actual contact readback does not account for the same moved surfaces, unknowns and real topology")
    rollback=calls["ACTUAL_REVERT_AND_VERIFY"]
    status=rollback["body"]["current_state"]
    assert_that(rollback["body"]["preview_ref"]==preview and status["exact"] and status["trial_attempts_used"]==1 and
                "ACTUAL_RETAIN_AND_VERIFY" not in calls and not list((leaf/"delivery").glob("*.blend")) and
                measured_gui_state(leaf/"SOURCE_BEFORE.json")==measured_gui_state(leaf/"SOURCE_AFTER.json"),
                "Actual scope did not return exactly to BASE or saved an unqualified file")
    identical_shots=view_proof(leaf,calls["SAME_DRAFT_NEUTRAL_ORIGINALS"])
    gain=before["axial_rms_mm"]-after["axial_rms_mm"]
    native_conserved=max(np.linalg.norm(tangential,axis=1))<=1e-7 and all(v==0 for v in protect.values())
    return {"native_preview_receipt":trial["detailed_receipt"],"ordinary_trial_endpoint_review":contact_wire["detailed_receipt"],
            "native_arrays_before_preview_restored":{name:pin(path) for name,path in files.items()},"actual_original_sensor_pass":native_conserved,
            "fixed_unmarked_faces":int(patch.sum()),"actual_selected_face":73260,"before":before,"after":after,
            "actual_axial_gain_mm":gain,"required_axial_gain_mm_strictly_greater_than":repeat,"gain_gate_pass":gain>repeat,
            "folds":edges,"moved_vertices":int(moved.sum()),"protected_or_normal_moves":protect,
            "max_actual_tangent_change_mm":float(np.linalg.norm(tangential,axis=1).max()),
            "actual_touches_and_flips_from_the_exact_joined_wire":{"contact":contact,"flip":flip},
            "four_public_same_trial_roles":identical_shots,"after_revert_native_exact_one_attempt_not_refunded":True,
            "revert":rollback["detailed_receipt"],"new_saved_files":0}


def first_refusal(leaf):
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    denied=calls["AUTHENTIC_REGISTERED_POINT_PREPARATION"]
    x=denied["body"]
    assert_that(denied["error"] and x["status"]=="rejected" and x["failed_stage"]=="assess" and x["reason"]=="native_continuous_fold_cap_unverified" and
                x["selection"]["target"]["triangle"]==73270 and x["writes"]==x["moved_vertex_count"]==0 and x["active_preview_ref"] is None and
                all(row["op"] not in {"preview","commit","revert","decide_preview"} for row in calls.values()),"First assess failure was not a strictly zero-motion read")
    return {"false_positive_motion_or_draft":False,"first_actual_refusal_stage_and_selected_point":denied,
            "ordinary_no_save":not list((leaf/"delivery").glob("*.blend")),"ordinary_terminal":pin(leaf/"RESULT.json")}


def costs(leaf):
    calls=raw_engineering_calls(leaf)
    region=[row for row in calls if row["tag"] in {"ORDINARY_CHANGED","ORDINARY_NORMAL"}]
    matched=[row for row in calls if row["tag"].startswith("HOLDOUT_") and row["body"]["material_correspondence"]["status"]=="matched"]
    assert_that(len(matched)==128, "Holdout measurements for the final passing run were not all available")
    duration=lambda key: {"median_ns":median(row[key] for row in matched),"sum_ns":sum(row[key] for row in matched)}
    return {"products_actual_cold_and_warm_region":[{"tag":row["tag"],"wall_ns":row["packet_received_ns"],"regional_work":row["body"]["regional_work"]} for row in region],
            "actual_ordinary_roundtrip_128":duration("packet_received_ns"),
            "actual_warm_material_lookup_median_ns":median(row["body"]["material_index_work"]["index_access_wall_ns"] for row in matched),
            "actual_two_view_resolution_and_ray_validation_median_ns":median(row["body"]["material_correspondence"]["wall_ns"] for row in matched),
            "actual_warm_index_reuse_count":sum(row["body"]["material_index_work"]["index_reused"] for row in matched),
            "matched_reports":len(matched),"complete_private_slot_timing":pin(leaf/"RESULT.json")}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--before-refusal",type=Path,default=ROOT/"engineering/r01/B_retessellated")
    cli.add_argument("--actual-rollback-control",type=Path,default=ROOT/"engineering/r02/B_retessellated")
    cli.add_argument("--holdout",type=Path,default=ROOT/"engineering/h01/B_holdout")
    cli.add_argument("--out",type=Path,required=True)
    opt=cli.parse_args()
    save(opt.out,{"sharp_point_73270_real_refusal":first_refusal(opt.before_refusal),
                  "same_known_point_73260_actual_geometry_and_scope":actual_score(opt.actual_rollback_control),
                  "actual_material_costs":costs(opt.holdout)})
