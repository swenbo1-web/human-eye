"""Independently audit an actual 090 ordinary edit and its native protected geometry."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from rays090 import ROOT, RaySet, MATE_MM, assert_that, checked, pin, read, save
from freeze090 import FACE, VIEWS
from development089 import DevelopmentOracle
from freeze_holdout089 import ROOT as PREVIOUS
from score_holdout089 import MaterialOracle, raw_engineering_calls
from trial_score089 import artec_data, integrated_fields, boundary_angles, measured_gui_state, view_proof


FROZEN = ROOT/"scoring/PRIVATE_FROZEN_TRANSFER_090.json"


def arrays(path, keys=("world_mm","faces")):
    with np.load(path,allow_pickle=False) as n:
        return [n[name] for name in keys]


def endpoints(preparation,frozen):
    reply=preparation["body"]
    selection=reply["selection"]
    assert_that(selection["strength"]=="moderate" and preparation["request"]["feature"]=="horizontal_relief" and
                selection["preserve"]==["lower_lid","contralateral_eye","other_skin"] and reply["writes"]==reply["moved_vertex_count"]==0 and
                reply["trial_attempts_remaining"]==1,"Preparation used new authorization, motion, or trial budget")
    result={}
    for key,role in (("target","current"),("reference","historical")):
        got=selection[key]
        expected=frozen[role]
        witness=expected["views"]["front"]
        error=float(np.linalg.norm(np.asarray(got["world"])-expected["world_m"])*1000.)
        assert_that(got["triangle"]==witness["actual_native_triangle"] and got["polygon"]==witness["actual_native_polygon"] and
                    got["image_ref"]==witness["image_ref"] and got["source_sha256"]==expected["source"]["sha256"] and
                    got["pose_frame"]==expected["frame"] and error<=MATE_MM,
                    "Explicit moderate trial is not bound to the independently frozen two-view material point")
        result[role]={"native_triangle":got["triangle"],"native_polygon":got["polygon"],
                      "frozen_same_material_endpoint_error_mm":error,"pixel":got["pixel"],"world_m":got["world"]}
    return result


def independent_vertex_visibility(oracle, original, moved, faces, world):
    """Re-enumerate material memberships and every moved point's true first layers."""
    start=perf_counter_ns()
    scene={role:RaySet.from_native(checked(source["native"]),source["units_m"]) for role,source in oracle.gallery.items()}
    current,history=scene["current"],scene["historical"]
    assert_that(np.array_equal(current.world*1000,world) and np.array_equal(current.faces,faces),
                "Actual ordinary preview moved a different BASE than the frozen visible source")
    exact_ids=np.flatnonzero(moved)
    expected={tuple(x):int(v) for x,v in zip(original[exact_ids]/1000,exact_ids,strict=True)}
    archive={i:[] for i in exact_ids}
    for row,v in enumerate(history.world):
        idx=expected.get(tuple(v))
        if idx is not None:
            archive[idx].append(row)
    facts=[]
    for v in exact_ids:
        old=archive[v]
        if len(old)!=1:
            facts.append({"vertex":int(v),"status":"unknown_original_corner_ambiguous","old_geometry_matches":old})
            continue
        h=old[0]
        own=current.incident_on(v)
        old_rows=history.incident_on(h)
        old_rows=old_rows[np.isin(oracle.parent[old_rows],own)]
        paired={"current":(v,own),"historical":(h,old_rows)}
        result={}
        for role,(owner,eligible) in paired.items():
            mesh=scene[role]
            source=oracle.gallery[role]
            result[role]={view:mesh.verify(mesh.world[owner],eligible,source["skin_material_slots"],source["views"][view])
                          for view in VIEWS}
        supported=all(view["status"]=="verified_first_linked_surface" for value in result.values() for view in value.values())
        # Find one independent strict-interior material point using the actual archive child,
        # then carry its canonical parent coordinates across the same current parent geometry.
        interior=None
        if supported:
            for row in old_rows:
                parent=int(oracle.parent[row])
                triangle=history.faces[row]
                w=np.full(3,.02)
                w[triangle==h]=.96
                old_point=w@history.corners[row]
                a,b,c=original[faces[parent]]/1000
                abac=np.stack((b-a,c-a),axis=1)
                u,t=np.linalg.lstsq(abac,old_point-a,rcond=None)[0]
                bary=np.array([1-u-t,u,t])
                if bary.min()<=0:
                    continue
                current_point=bary@current.corners[parent]
                cases={"current":(current_point,parent),"historical":(old_point,int(row))}
                checks={role:{view:scene[role].verify(pt,[tf],oracle.gallery[role]["skin_material_slots"],oracle.gallery[role]["views"][view])
                              for view in VIEWS} for role,(pt,tf) in cases.items()}
                if all(view["status"]=="verified_first_linked_surface" for value in checks.values() for view in value.values()):
                    interior={"native_parent_triangle":parent,"native_historical_child":int(row),"by_role":checks}
                    break
        facts.append({"vertex":int(v),"historical_real_corner":h,
                      "status":"both_actual_endpoints_and_near_interior_visible" if supported and interior else "unknown_exact_or_interior",
                      "exact_by_role":result,"independent_neighbor_witness":interior})
    counts=Counter(row["status"] for row in facts)
    return {"source_only_full_scene_certificates":{role:oracle.gallery[role]["rendered_meshes"] for role in scene},
            "moved_and_independently_visible":counts["both_actual_endpoints_and_near_interior_visible"],
            "moved_but_independently_unknown":len(exact_ids)-counts["both_actual_endpoints_and_near_interior_visible"],
            "actual_reviewed_moved_vertices":len(exact_ids),"wall_ns":perf_counter_ns()-start,"per_actual_moved_corner":facts}


def contact_check(review,moved,faces,preview_ref):
    body=review["body"]
    target=body["checks"]["contact_and_face_orientation"]
    contact,flip=target["contacts"],target["flips"]
    affected=np.flatnonzero(moved[faces].any(axis=1))
    assert_that(body["preview_ref"]==preview_ref and target["changed_face_rows"]==affected.tolist() and
                target["changed_vertex_count"]==moved.sum() and flip["checked"]==len(affected) and
                target["status"]==contact["status"]==flip["status"]=="pass" and contact["completed"] and
                not any(contact[k] for k in ("unknown_pair_count","new_penetration_count","new_boundary_touch_count")) and not flip["fail_count"] and
                contact["eligible_pairs"]==len(affected)*len(faces)-len(affected)*(len(affected)+1)//2,
                "Contact/orientation did not cover the actual affected faces or found a new conflict")
    return {"ordinary_review":review["detailed_receipt"],"actual_changed_native_faces":len(affected),
            "real_pairs_examined":contact["eligible_pairs"],"contact":contact,"flips":flip}


def close_save(leaf,calls,preview,before,active,faces):
    proposal=calls["ACTUAL_RETAIN_AND_VERIFY"]
    reply=proposal["body"]
    written=checked({"path":reply["save_receipt"]["path"],"sha256":reply["save_receipt"]["saved_sha256"],
                     "bytes":Path(reply["save_receipt"]["path"]).stat().st_size})
    verify=reply["verification"]
    proof=verify["readback"]
    native=leaf/"native_evaluation/NATIVE.npz"
    kept,removed,final_faces=arrays(native,("world","off_world","faces"))
    audit=read(leaf/"native_evaluation/NATIVE.json")
    replay=calls["IDENTICAL_OPERATION_AFTER_LOST_REPLY"]["body"]
    assert_that(reply["status"]=="verified" and verify["process"]["process_reaped"] and all(proof["checks"].values()) and
                preview["evaluated_geometry_sha256"]==proof["evaluated_geometry_sha256"] and proof["pid"]!=audit["pid"] and
                np.array_equal(kept*1000,active) and np.array_equal(removed*1000,before) and np.array_equal(final_faces,faces) and
                audit["keys"]["toggle_restored_exact"] and replay["verification_cache_hit"] and not replay["decision_stages"]["native_host_requests"],
                "The ordinary selected save did not independently reopen with exactly the same editable draft and BASE")
    return {"disposition":"saved_and_independently_reopened","saved":pin(written),"ordinary_commit":proposal["detailed_receipt"],
            "native_cold_checked":pin(native),"ordinary_detached_readback_pid":proof["pid"],
            "additional_independent_native_readback_pid":audit["pid"],"editable_off_on_and_topology_exact":True}


def run(leaf,role):
    source = read(leaf/"RESULT.json")
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    frozen=read(FROZEN)[role]
    prep=calls["GENUINE_MEDIUM_PREPARATION"]
    outcome=prep["body"]["status"]
    program=read(checked(source["product"]))["product"]["commit"]
    base={"terminal":pin(leaf/"RESULT.json"),"native_source_unchanged":source["source_unchanged"],"product_commit":program,
          "frozen_evaluation":pin(FROZEN),"role":role,"actual_ordinary_calls":len(calls),
          "per_stage":[{"stage":stage,"op":call["op"],"wall_ns":call["packet_received_ns"],"images":call["image_count"],
                        "actual_text_utf8_bytes":read(checked(call["detailed_receipt"]))["text_utf8_bytes"],
                        "actual_protocol":call["wire"],"error":call["error"]} for stage,call in calls.items()],
          "preparation_visibility_coverage":prep["body"].get("assessment",{}).get("material_vertex_visibility") or
                                           prep["body"].get("material_vertex_visibility")}
    if outcome!="prepared":
        assert_that(not prep["body"].get("writes") and not prep["body"].get("moved_vertex_count") and
                    not any(row["op"] in {"preview","commit","decide_preview"} for row in calls.values()) and
                    measured_gui_state(leaf/"SOURCE_BEFORE.json")==measured_gui_state(leaf/"SOURCE_AFTER.json"),
                    "A refused ordinary preparation still wrote geometry")
        return {**base,"geometry_outcome":"preparation_refused_and_original_exact","reason":prep["body"].get("reason"),
                "retained_trial_opportunities":prep["body"].get("trial_attempts_remaining"),"passes_effect_gate":False}
    same_material=endpoints(prep,frozen)
    proposed=calls["ORDINARY_MEDIUM_PREVIEW"]["body"]
    if proposed["status"]!="previewed":
        current,faces=arrays(leaf/"ACTUAL_NATIVE_BEFORE.npz")
        held,restored_faces=arrays(leaf/"REFUSED_PREVIEW_RESTORED.npz")
        assert_that(np.array_equal(current,held) and np.array_equal(faces,restored_faces),
                    "Rejected actual trial produced motion or modified topology")
        return {**base,"geometry_outcome":"actual_explicit_preview_refused_and_original_exact",
                "reason":proposed.get("reason") or proposed.get("error"),"passes_effect_gate":False}
    before,faces=arrays(leaf/"ACTUAL_NATIVE_BEFORE.npz")
    active,shown_faces=arrays(leaf/"ACTUAL_NATIVE_PREVIEW.npz")
    assert_that(np.array_equal(shown_faces,faces) and proposed["scope_ref"]==prep["body"]["scope_ref"],
                "Preview was performed in a different region or changed topology")
    config,setup,_,original,canonical,allowed,damaged,hard,patch=artec_data()
    assert_that(np.array_equal(faces,canonical) and np.flatnonzero(patch).tolist()==read(FROZEN)["positive_gate"]["authored_native_faces"],
                "The original unmarked 524 faces have been replaced")
    repeat=config["metric"]["repeat_mm"]
    axis=np.asarray(setup["direction"])
    pre,post=integrated_fields(before,active,original,faces,patch,axis,repeat)
    diff=active-before
    moved=np.any(diff!=0.,axis=1)
    magnitudes=np.linalg.norm(diff,axis=1)
    protected={key:int(np.count_nonzero(mask&moved)) for key,mask in hard.items()}
    protected.update(outside=int(np.count_nonzero(~allowed&moved)),normal_licensed=int(np.count_nonzero(allowed&~damaged&moved)))
    tangential=np.linalg.norm(diff-(diff@axis)[:,None]*axis,axis=1)
    oracle=(DevelopmentOracle(PREVIOUS/"gallery/dev_002/PAIR_INDEX.json","retessellated")
            if role=="development" else MaterialOracle())
    visible=independent_vertex_visibility(oracle,original,moved,faces,before)
    review=contact_check(calls["ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION"],moved,faces,proposed["preview_ref"])
    assert_that(calls["SAME_DRAFT_NEUTRAL_ORIGINALS"]["request"]["preview_ref"]==proposed["preview_ref"],"Unexpected reviewed draft image request")
    images=view_proof(leaf,calls["SAME_DRAFT_NEUTRAL_ORIGINALS"])
    if "ACTUAL_RETAIN_AND_VERIFY" in calls:
        disposition=close_save(leaf,calls,proposed,before,active,faces)
    else:
        restored,rolled_faces=arrays(leaf/"ACTUAL_NATIVE_RESTORED.npz")
        rollback=calls["ACTUAL_REVERT_AND_VERIFY"]
        after=rollback["body"]["current_state"]
        assert_that(after["exact"] and after["trial_attempts_used"]==1 and
                    np.array_equal(restored,before) and np.array_equal(rolled_faces,faces) and
                    measured_gui_state(leaf/"SOURCE_BEFORE.json")==measured_gui_state(leaf/"SOURCE_AFTER.json") and not list((leaf/"delivery").glob("*.blend")),
                    "Unretained ordinary draft was not exactly restored or saved an unqualified file")
        disposition={"disposition":"real_reverted_with_exact_native_state","native_reverted":pin(leaf/"ACTUAL_NATIVE_RESTORED.npz"),
                     "ordinary_revert":rollback["detailed_receipt"],"retained_files":0}
    folds=boundary_angles(before,active,faces,moved,config["metric"]["fold_increase_max_deg"])
    effect=pre["axial_rms_mm"]-post["axial_rms_mm"]
    safe=visible["moved_but_independently_unknown"]==0 and not any(protected.values()) and tangential.max()<=1.e-7 and folds["status"]=="passed"
    return {**base,"same_material_selected":same_material,"geometry_outcome":disposition,"passes_effect_gate":bool(effect>repeat and safe),
            "geometry_native_arrays":{name:pin(leaf/f"ACTUAL_NATIVE_{name.upper()}.npz") for name in ("before","preview")},
            "frozen_unmarked_face_count":int(patch.sum()),"measured_effect":{"before":pre,"after":post,"axial_gain_mm":effect},
            "total_motion_mm":float(magnitudes.sum()),"max_motion_mm":float(magnitudes.max()),"moved_vertices":int(moved.sum()),
            "protected_moves":protected,"maximum_tangent_motion_mm":float(tangential.max()),"folds":folds,"physical_contact_and_faces":review,
            "four_real_draft_photos":images,"independent_visibility_of_actual_moved_vertices":visible}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slot",type=Path,required=True)
    cli.add_argument("--role",choices=("development","transfer"),required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    assert_that(args.slot.resolve().is_relative_to(ROOT.resolve()) and args.out.resolve().is_relative_to((ROOT/"scoring").resolve()),
                "Only use 090 owned inputs and private scoring output")
    save(args.out,run(args.slot,args.role))
    print(json.dumps(pin(args.out)))
