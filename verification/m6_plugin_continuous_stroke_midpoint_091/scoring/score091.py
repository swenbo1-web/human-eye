"""Score only real 091 native output against the immutable 524-face Artec domain."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

import numpy as np
from PIL import Image


HERE=Path(__file__).resolve().parent
VERIFY=HERE.parents[1]
sys.path.insert(0,str(VERIFY/"m6_plugin_subdivided_skin_visibility_090/scoring"))
from rays090 import ROOT as PRIOR, MATE_MM, RaySet, assert_that, checked, pin, read, save
from development089 import DevelopmentOracle
from freeze_holdout089 import ROOT as OLDER
from score_holdout089 import MaterialOracle, raw_engineering_calls
from trial090 import arrays, close_save, contact_check, independent_vertex_visibility
from trial_score089 import artec_data, boundary_angles, integrated_fields, measured_gui_state, view_proof
from rerender090 import run as independent_cold_render


ROOT=PRIOR.parent/"M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091"
PRIVATE=ROOT/"scoring"
LOCK=PRIVATE/"PRIVATE_DOMAIN_091.json"
CONTRACT="1ebf176fd9230fbefc08a775b90ed6e54b256f53"
A="45a3a8bd1fc725d0ea8596d63a901b40e913ba63"
B="aaa07d3dc734b15d62c7b54e36535ebbd838224f"
BOOKDIR="verification/m6_continuous_stroke_midpoint_091/"
HISTORY_MAIN=PRIOR/"scoring/ACTUAL_MODEL_FILE_INDEPENDENT_090.json"
FORMAL_MAIN=PRIOR/"consumer/formal_001/AUDITED.json"
HISTORY_FALLBACK=PRIOR/"scoring/FINAL_TRANSFER_INDEPENDENT_090.json"


def git_book(name):
    obj=f"{CONTRACT}:{BOOKDIR}{name}.json"
    blob=subprocess.check_output(["git","show",obj],cwd=VERIFY.parent)
    return json.loads(blob),{"git_object":obj,"sha256":sha256(blob).hexdigest(),"bytes":len(blob)}


def oracle_for(case):
    if case=="second":
        return DevelopmentOracle(OLDER/"gallery/dev_002/PAIR_INDEX.json","retessellated")
    return MaterialOracle()


def frozen_case(case, documents):
    if case=="second":
        result=documents["HOLDOUT"]["endpoints"]
        return {role:{"triangle":x["native_triangle"],"pixel":x["pixel_xy"],"barycentric":x["barycentric"],"world":x["world_m"],
                      "source_sha256":x["asset"]["sha256"],"image_ref":x["registration_image"]} for role,x in result.items()}
    if case=="main":
        return documents["CASEBOOK"]["known_model_origin"]
    older=read(PRIOR/"engineering/s01/B_holdout/GENUINE_MEDIUM_PREPARATION.json")["value"]["selection"]
    return {"current":older["target"],"historical":older["reference"]}


def domain():
    documents,pins={},{}
    for name in ("CASEBOOK","HOLDOUT"):
        documents[name],pins[name]=git_book(name)
    assert_that(pins["HOLDOUT"]["sha256"]==documents["CASEBOOK"]["holdout_sha256"] and
                documents["HOLDOUT"]["do_not_replace"] and not documents["HOLDOUT"]["candidate_or_RMS_observed_for_selection"],
                "Frozen source or fixed holdout interpretation changed")
    fixed,setup,_,original,faces,allowed,damaged,hard,patch=artec_data()
    assert_that(patch.sum()==524 and fixed["metric"]["repeat_mm"]==.021,"Unexpected independent scoring denominator")
    snap=read(HISTORY_MAIN)
    baseline_file=checked(snap["actual_saved_blender"])
    expected=documents["CASEBOOK"]["known_pair_numerical_preflight"]["known_model"]["stored_input"]
    assert_that(pin(baseline_file)==expected,"Historical physical model draft changed")
    main_cold=checked(snap["native_arrays"])
    fallback=read(HISTORY_FALLBACK)["geometry_native_arrays"]
    cases={}
    for case in ("main","second","fallback"):
        oracle=oracle_for(case)
        endpoint=frozen_case(case,documents)
        for role in ("current","historical"):
            x=endpoint[role]
            source=oracle.gallery[role]
            assert_that(source["source"]["sha256"]==x["source_sha256"] and source["views"]["front"]["image_ref"]==x["image_ref"],
                        f"Mismatched frozen native source for {case}/{role}")
        cases[case]={"expected_endpoints":endpoint,"sources":{role:row["source"] for role,row in oracle.gallery.items()}}
    axis=np.asarray(setup["direction"])
    measure={"frozen_face_rows":np.flatnonzero(patch).tolist(),"faces":int(patch.sum()),
             "held_normal_permission_vertex_count":int(np.count_nonzero(allowed&~damaged)),
             "protected_vertex_counts":{key:int(mask.sum()) for key,mask in hard.items()},
             "strict_gain_threshold_mm":fixed["metric"]["repeat_mm"],"axis_world":axis.tolist(),
             "fold_limit_deg":fixed["metric"]["fold_increase_max_deg"]}
    return {"scope":"Scoring only, excluded from product, ordinary App/model and solver inputs","contract_inputs":pins,
            "baseline_product":A,"measure":measure,"scoring_cases":cases,
            "historical_current_and_saved_73362":{"ordinary":pin(FORMAL_MAIN),"independent_open":pin(HISTORY_MAIN),
                                                  "actual_editable":pin(baseline_file),"native_arrays":pin(main_cold)},
            "historical_selected_73260":{"score":pin(HISTORY_FALLBACK),"real_arrays":fallback}}


def source_endpoints(preparation,case,oracle,lock):
    request=preparation["request"]
    answer=preparation["body"]
    result=answer["selection"]
    assert_that(request["feature"]=="horizontal_relief" and result["strength"]=="moderate" and
                result["preserve"]==["lower_lid","contralateral_eye","other_skin"] and
                answer["writes"]==answer["moved_vertex_count"]==0 and answer["trial_attempts_remaining"]==1,
                "The actual prepared trial changed feature, authority, budget, or geometry")
    expected=lock["scoring_cases"][case]["expected_endpoints"]
    observed={}
    for role,name in (("current","target"),("historical","reference")):
        row=result[name]
        witness=expected[role]
        source=oracle.gallery[role]
        geometry=RaySet.from_native(checked(source["native"]),source["units_m"])
        triangle=row["triangle"]
        measured=np.asarray(row["barycentric"])@geometry.corners[triangle]
        error=float(np.linalg.norm(measured-np.asarray(witness["world"]))*1000)
        assert_that(triangle==row["polygon"]==witness["triangle"] and row["source_sha256"]==witness["source_sha256"] and
                    row["pose_frame"]==source["frame"] and row["image_ref"]==witness["image_ref"] and
                    np.linalg.norm(np.asarray(row["world"])-measured)*1000<=MATE_MM and error<=MATE_MM and
                    np.max(np.abs(np.asarray(row["pixel"])-np.asarray(witness["pixel"])))<=1e-7,
                    f"Actual selected material point differed from {case}/{role}")
        exact={view:geometry.verify(measured,[triangle],source["skin_material_slots"],source["views"][view])
               for view in ("front","oblique")}
        assert_that(all(check["status"]=="verified_first_linked_surface" for check in exact.values()),f"Actual endpoint is not first layer: {role}")
        observed[role]={"actual":row,"local_material_error_to_frozen_mm":error,"independent_rays":exact}
    return observed


def patch_extrema(world, original, face_ids, faces, direction):
    values=((world-original)@direction)[faces[face_ids]]
    result={}
    for label, search in (("worst_absolute",np.abs(values).argmax),("deepest_signed",values.argmin),("highest_signed",values.argmax)):
        row,corner=np.unravel_index(search(),values.shape)
        face=int(face_ids[row])
        idx=int(faces[face,corner])
        result[label]={"original_face":face,"corner":int(corner),"vertex":idx,"signed_axial_mm":float(values[row,corner]),
                       "position_world_mm":world[idx].tolist()}
    return result


def measure(before, after, faces, endpoint):
    fixed,setup,_,original,canonical,allowed,damaged,hard,patch=artec_data()
    assert_that(np.array_equal(faces,canonical) and patch.sum()==524,"Actual output does not have the frozen topology and denominator")
    axis=np.asarray(setup["direction"])
    tolerance=fixed["metric"]["repeat_mm"]
    b,a=integrated_fields(before,after,original,faces,patch,axis,tolerance)
    face_ids=np.flatnonzero(patch)
    b["axial_extrema"]=patch_extrema(before,original,face_ids,faces,axis)
    a["axial_extrema"]=patch_extrema(after,original,face_ids,faces,axis)
    diff=after-before
    moved=np.any(diff!=0.,axis=1)
    mags=np.linalg.norm(diff,axis=1)
    protects={name:int(np.count_nonzero(mask&moved)) for name,mask in hard.items()}
    protects.update({"unlicensed":int(np.count_nonzero(~allowed&moved)),"licensed_healthy":int(np.count_nonzero(allowed&~damaged&moved))})
    t=float(np.linalg.norm(diff-(diff@axis)[:,None]*axis,axis=1).max())
    folds=boundary_angles(before,after,faces,moved,fixed["metric"]["fold_increase_max_deg"])
    at=faces[endpoint["triangle"]]
    w=np.asarray(endpoint["barycentric"])
    values=[w@(world[at]-original[at]) for world in (before,after)]
    gap=float((values[1]-values[0])@axis)
    result={"before":b,"after":a,"axial_gain_mm":b["axial_rms_mm"]-a["axial_rms_mm"],
            "independent_selected_face":endpoint["triangle"],"unmarked_faces":int(patch.sum()),
            "point":{"same_material_axial_offset_before_mm":float(values[0]@axis),"same_material_axial_offset_after_mm":float(values[1]@axis),
                     "actual_outward_change_mm":gap,"tangential_residual_after_mm":float(np.linalg.norm(values[1]-(values[1]@axis)*axis))},
            "independent_folds":folds,"protections":protects,"maximum_tangent_motion_mm":t,
            "moved_vertices":int(moved.sum()),"total_motion_mm":float(mags.sum()),"peak_motion_mm":float(mags.max())}
    return result, moved, original


def stroke_receipt(preview):
    details=preview["body"].get("surface_estimate",{})
    return details.get("continuous_stroke") or details.get("same_side_history",{}).get("continuous_stroke")


def actual_slot(slot,case,arm,lock):
    summary=read(slot/"RESULT.json")
    actual_product=read(checked(summary["product"]))["product"]["commit"]
    assert_that(actual_product=={"A":A,"B":B}[arm] and summary["source_unchanged"],
                "Wrong product arm or modified source")
    raw={row["tag"]:row for row in raw_engineering_calls(slot)}
    setup=raw["GENUINE_MEDIUM_PREPARATION"]
    summary_key={"case":case,"arm":arm,"product_commit":actual_product,"slot":pin(slot/"RESULT.json"),
        "costs":{"full_window_ns":summary["wall_ns"],"closed":summary["closed"],
            "actual_ordinary":[{"stage":tag,"op":row["op"],"wall_ns":row["packet_received_ns"],"wire":row["wire"],"receipt":row["detailed_receipt"]}
                               for tag,row in raw.items()],"actual_response_wire":pin(slot/"stdio/RX.jsonl")}}
    proposal=raw.get("ORDINARY_MEDIUM_PREVIEW")
    if setup["body"]["status"]!="prepared" or not proposal or proposal["body"]["status"]!="previewed":
        base=slot/"ACTUAL_NATIVE_BEFORE.npz"
        refused=slot/"REFUSED_PREVIEW_RESTORED.npz"
        geometry=bool(base.exists() and refused.exists() and all(np.array_equal(a,b) for a,b in zip(arrays(base),arrays(refused),strict=True)))
        before=slot/"SOURCE_BEFORE.json"
        after=slot/"SOURCE_AFTER.json"
        identity=before.exists() and after.exists() and measured_gui_state(before)==measured_gui_state(after)
        return {**summary_key,"status":"refused_or_no_actual_preview","preparation":setup["body"],
                "preview":proposal["body"] if proposal else None,"restored_native_identity_exact":geometry,"restored_gui_identity_exact":identity}
    oracle=oracle_for(case)
    endpoints=source_endpoints(setup,case,oracle,lock)
    baseline=slot/"ACTUAL_NATIVE_BEFORE.npz"
    draft=slot/"ACTUAL_NATIVE_PREVIEW.npz"
    before,faces=arrays(baseline)
    after,new_faces=arrays(draft)
    assert_that(np.array_equal(faces,new_faces) and np.array_equal(before,oracle.world["current"]*1000),
                "Actual native topology or base mismatch")
    stats,moved,original=measure(before,after,faces,endpoints["current"]["actual"])
    visibility=independent_vertex_visibility(oracle,original,moved,faces,before)
    review=raw["ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION"]
    preview_ref=proposal["body"]["preview_ref"]
    contacts=contact_check(review,moved,faces,preview_ref)
    visual=raw["SAME_DRAFT_NEUTRAL_ORIGINALS"]
    assert_that(visual["request"]["preview_ref"]==preview_ref,"Images belong to a different draft")
    images=view_proof(slot,visual)
    checks=review["body"]["checks"]
    info={"normal_count_on_fixed_positions":checks["unchanged_position_changed_corner_normals"],
          "absolute_fixed_corner_delta_deg":checks["max_evaluated_normal_delta_deg_on_fixed_positions"],
          "authored_corner_normals_unchanged":checks.get("authored_corner_normals_unchanged")}
    if "ACTUAL_RETAIN_AND_VERIFY" in raw:
        disposition=close_save(slot,raw,proposal["body"],before,after,faces)
    else:
        restored,rolled_faces=arrays(slot/"ACTUAL_NATIVE_RESTORED.npz")
        rollback=raw["ACTUAL_REVERT_AND_VERIFY"]
        state=rollback["body"]["current_state"]
        assert_that(rollback["body"]["preview_ref"]==preview_ref and state["exact"] and state["trial_attempts_used"]==1 and
                    np.array_equal(restored,before) and np.array_equal(rolled_faces,faces) and
                    measured_gui_state(slot/"SOURCE_BEFORE.json")==measured_gui_state(slot/"SOURCE_AFTER.json") and
                    not list((slot/"delivery").glob("*.blend")),
                    "Model-independent dial returned inexact rollback or refunded the one trial")
        disposition={"disposition":"reverted_exact_attempt_used","restored_native":pin(slot/"ACTUAL_NATIVE_RESTORED.npz"),"ordinary_revert":rollback["detailed_receipt"]}
    safe=(visibility["moved_but_independently_unknown"]==0 and stats["independent_folds"]["status"]=="passed" and
          stats["maximum_tangent_motion_mm"]<=1e-7 and not any(stats["protections"].values()) and stats["after"]["axial_outward_excess_mm2"]==0.)
    return {**summary_key,"status":"actual_preview_scored","same_material_endpoints":endpoints,"physical":stats,
            "passes_effect_gate":bool(safe and stats["axial_gain_mm"]>.021),"passes_native_protections":safe,
            "physical_base":pin(baseline),"physical_preview":pin(draft),"actual_fold_selection":stroke_receipt(proposal),
            "prepare_wall_and_fields":setup["body"]["preparation"],"actual_same_draft_four_originals":images,
            "actual_review_contact_and_orientation":contacts,"neighbor_shading_evidence":info,"actual_disposition":disposition,
            "independent_actual_moved_vertex_visibility":visibility}


def pixels(left, right):
    if not left or not right:
        return None
    out={}
    for view in ("closeup","portrait"):
        role=view+"_before"
        if left[role]["sha256"]!=right[role]["sha256"]:
            out[view+"_camera_and_source"]={"status":"prior_baseline_not_byte_identical","left":left[role],"right":right[role]}
    for role in left:
        if role.replace("_before","").replace("_preview","")+"_camera_and_source" in out:
            continue
        with Image.open(checked(left[role])) as a, Image.open(checked(right[role])) as b:
            assert_that(a.mode==b.mode and a.size==b.size,"Actual comparison images have incompatible dimensions")
            diff=np.abs(np.asarray(a).astype(np.int16)-np.asarray(b).astype(np.int16))
            pix=diff.max(axis=2)
            out[role]={"dimensions":list(a.size),"max_abs_channel":int(pix.max()),"pixels_ge_4":int((pix>=4).sum()),
                       "pixels_ge_8":int((pix>=8).sum()),"pixels_changed":int((pix>0).sum()),
                       "camera_comparison":"Byte-identical baseline roles establish registration; an unmatched baseline is not a paired comparison.",
                       "note":"Image differences alone do not establish aesthetic improvement."}
    return out


def compare(left,right,case):
    assert_that(right["case"]==case and right["status"]=="actual_preview_scored","Fresh B output is required")
    right_before,faces=arrays(checked(right["physical_base"]))
    right_after,right_faces=arrays(checked(right["physical_preview"]))
    b_images=right["actual_same_draft_four_originals"]["required_openable_originals"]
    if case=="main":
        p=read(HISTORY_MAIN)
        left_before,left_after,left_faces=arrays(checked(p["native_arrays"]),("zero_mm","world_mm","faces"))
        selected=p["model_selected_actual_same_material"]["two_ordinary_native_endpoints"]["current"]["address"]
        assert_that(right["same_material_endpoints"]["current"]["actual"]["triangle"]==selected["triangle"] and
                    np.max(np.abs(np.asarray(selected["world"])-right["same_material_endpoints"]["current"]["actual"]["world"]))*1000<=MATE_MM,
                    "Previous actual model draft is bound to a different point")
        raw=read(FORMAL_MAIN)["slots"]["holdout"]
        prior_view,=[row for row in raw["actual_four_roles_resolved_by_final_links"] if row["actual_preview_ref"]==p["actual_preview"]]
        l_images=prior_view["ordinary_openable_links_by_role"]
        assert_that(set(l_images)==set(b_images),"Historical A did not publish the four actual model-received originals")
        a_pin=pin(HISTORY_MAIN)
    elif case=="fallback":
        p=read(HISTORY_FALLBACK)
        left_before,left_faces=arrays(checked(p["geometry_native_arrays"]["before"]))
        left_after,f=arrays(checked(p["geometry_native_arrays"]["preview"]))
        assert_that(np.array_equal(left_faces,f),"Fixed older 73260 topology is inconsistent")
        l_images=p["four_real_draft_photos"]["required_openable_originals"]
        a_pin=pin(HISTORY_FALLBACK)
    else:
        assert_that(left["case"]==case and left["arm"]=="A" and left["status"]=="actual_preview_scored","Fresh A output is required for second point")
        left_before,left_faces=arrays(checked(left["physical_base"]))
        left_after,f=arrays(checked(left["physical_preview"]))
        assert_that(np.array_equal(left_faces,f),"Fresh A second point changed topology")
        l_images=left["actual_same_draft_four_originals"]["required_openable_originals"]
        a_pin=left["slot"]
    assert_that(np.array_equal(faces,left_faces) and np.array_equal(faces,right_faces) and np.array_equal(left_before,right_before),
                "A/B same physical source before the feature was not reproduced")
    left_score,_,_=measure(left_before,left_after,faces,right["same_material_endpoints"]["current"]["actual"])
    same=bool(np.array_equal(left_after,right_after))
    net=right["physical"]["axial_gain_mm"]-left_score["axial_gain_mm"]
    found=(right["passes_effect_gate"] and net>0.) if case in ("main","second") else same and right["passes_native_protections"]
    held=case=="second" and same and left_score["axial_gain_mm"]>.021 and right["passes_effect_gate"]
    return {"case":case,"actual_qualification":bool(found or held),"same_native_draft":same,"same_pre_trial_source_and_topology":True,
            "left":{"actual_kind":"fresh_sibling_A" if case=="second" else "earlier_genuine_090_output","evidence":a_pin,"physical":left_score},
            "right":{"actual_kind":"current_candidate_B","evidence":right["slot"],"physical":right["physical"]},
            "net_axial_rms_gain_mm":net,"apparent_same_view_A_vs_B_pixels":pixels(l_images,b_images),
            "candidate_scene_trial_gain_over_source_pass":right["passes_effect_gate"],"retains_already_qualifying_result":bool(held),
            "research_scope":"Same Artec identity and pose. Applied dose may differ. Prior historical A has no paired run-time attribution."}


def main():
    cli=ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="mode",required=True)
    sub.add_parser("freeze")
    normal=sub.add_parser("slot")
    normal.add_argument("case",choices=("main","second","fallback"))
    normal.add_argument("arm",choices=("A","B"))
    normal.add_argument("source",type=Path)
    pair=sub.add_parser("compare")
    pair.add_argument("case",choices=("main","second","fallback"))
    cold=sub.add_parser("render")
    cold.add_argument("case",choices=("main","second"))
    cold.add_argument("source",type=Path)
    args=cli.parse_args()
    t=perf_counter_ns()
    if args.mode=="freeze":
        PRIVATE.mkdir(parents=True,exist_ok=True)
        save(LOCK,domain())
        print(json.dumps(pin(LOCK)))
        return
    if args.mode in ("slot","render"):
        args.source=args.source.resolve(strict=True)
        assert_that(args.source.is_relative_to((ROOT/"engineering").resolve(strict=True)),"Wrong owned native lane")
    if args.mode=="render":
        independent_cold_render(args.source,PRIVATE/"cold_render"/args.case)
        return
    if args.mode=="slot":
        data=actual_slot(args.source,args.case,args.arm,read(LOCK))
        record=PRIVATE/(args.case+"_"+args.arm+"_NATIVE_091.json")
    else:
        right=read(PRIVATE/(args.case+"_B_NATIVE_091.json"))
        prior=read(PRIVATE/"second_A_NATIVE_091.json") if args.case=="second" else None
        data=compare(prior,right,args.case)
        record=PRIVATE/(args.case+"_A_B_091.json")
    save(record,{**data,"private_evaluation_wall_ns":perf_counter_ns()-t,"source_lock":pin(LOCK)})
    print(json.dumps(pin(record)))


if __name__=="__main__":
    main()
