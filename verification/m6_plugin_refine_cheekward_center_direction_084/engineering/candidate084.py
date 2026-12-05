"""Review and act on real matched cheekward stations in ordinary Blender."""
import json

import numpy as np

from check084 import ABS_083, ensure, follow, host, invoke, load_originals, pick, pin, put, read, real_083_points
from candidate081 import fail, held_wind, prepare, prepare_args, preview_finish
from candidate079 import native_arrays


def controls(receipt, expected):
    evidence = receipt["cheekward_center"]
    ensure(evidence["status"] == "measured" and evidence["paired_stations"] == 8 and
           evidence["center"]["status"] == evidence["far"]["status"] == "paired" and receipt["writes"] == 0, receipt)
    metrics = ("center_to_history_mm", "far_to_history_mm", "center_to_match_slope_if_far_held_mm")
    for key, wanted in zip(metrics, expected, strict=True):
        ensure(abs(evidence[key] - wanted) < .0001, (key, evidence[key], wanted))
    ensure(abs(evidence["center_closure_error_mm"]) < evidence["repeatability_mm"], evidence)
    return evidence


def foreground(rpc, leaf, subject, owner, source, args, evidence):
    front = np.asarray(source["views"]["front"]["world_camera"])
    location = (np.asarray(evidence["far"]["current_world"]) + .005 * front[:3,2]).tolist()
    host.base.gui_qa(owner,"AT_FAR_ONLY_FOREGROUND",f"""import bpy
bpy.ops.mesh.primitive_cube_add(size=.00028,location={location!r})
obj=bpy.context.object
obj.name='M6 084 private cheekward far occluder'
bpy.context.view_layer.update()
print(obj.name, list(obj.location), list(obj.dimensions))
""",leaf)
    try:
        blocked = invoke(rpc,leaf,"ACTUAL_FAR_ONLY_OCCLUDED",args)
        gap = blocked["cheekward_center"]
        ensure(blocked["target"]["triangle"] == evidence["center"]["triangle"] and gap["center"]["status"] == "paired" and
               gap["far"]["status"] == "unknown" and blocked["target"]["section"]["samples"][-1]["reason"] == "other_object_is_first_in_view" and
               gap["status"] == "unknown" and blocked["transfer"] == "unknown", blocked)
        no = fail(rpc,leaf,"ACTUAL_FAR_ONLY_OCCLUDED_PREPARE",prepare_args({k:v for k,v in args.items() if k!="measurement_detail"}))
        return {"occluded":blocked,"prepare":no}
    finally:
        host.base.gui_qa(owner,"REMOVE_ONLY_PRIVATE_FOREGROUND","""import bpy
obj=bpy.data.objects['M6 084 private cheekward far occluder']
bpy.data.objects.remove(obj,do_unlink=True)
bpy.context.view_layer.update()
print('removed private foreground')
""",leaf)


def ship_or_restore(rpc, leaf, session, sources, owner, subject, before, case, measured, save, issued_action=None):
    inputs = prepare_args({k:v for k,v in case.items() if k!="measurement_detail"})
    if issued_action is not None:
        ensure(issued_action["tool"]=="human_eye_local_refine" and issued_action["arguments"]==inputs,issued_action)
    ready = prepare(rpc,leaf,"ACTUAL_SIGNED_CENTER_PREPARATION",issued_action["arguments"] if issued_action else inputs)
    support = ready["cheekward_center"]
    gap = support["after_binding"]["outward_center_gap_for_assessment_mm"]
    ensure(abs(support["before_binding"]["center_to_history_mm"]-measured["center_to_history_mm"]) < .0001 and
           abs(gap-measured["outward_center_gap_for_assessment_mm"]) < .0001 and
           abs(ready["assessment"]["selected_relative_gap_limit_mm"]-gap) < .0001, ready)
    result = preview_finish(rpc,leaf,session,owner,subject,before,inputs,ready,save)
    evaluate_stations(leaf,sources,measured)
    return result


def evaluate_stations(leaf, sources, prior):
    with np.load(leaf/"ACTUAL_NATIVE_PAIR.npz",allow_pickle=False) as raw:
        base, active, faces = raw["zero_mm"], raw["world_mm"], raw["faces"]
    outward = np.asarray(sources["current"]["views"]["front"]["world_camera"],dtype=float)[:3,2]
    rows = []
    for row in prior["station_pairs"]:
        face = row["triangle"]
        bary = row["current_barycentric"]
        ensure(np.array_equal(faces[face],row["ordered_vertices"]),row)
        corners = faces[face]
        displacement = np.asarray(bary) @ (active[corners] - base[corners])
        signed = float(displacement @ outward)
        before = row["historical_minus_current_outward_mm"]
        rows.append({"offset_mm":row["offset_mm"],"face":face,"vertices":corners.tolist(),"current_barycentric":bary,
                     "before_gap_mm":before,"preview_displacement_outward_mm":signed,
                     "preview_world_displacement_mm":displacement.tolist(),"after_gap_mm":before-signed})
    delta = np.linalg.norm(active-base,axis=1)
    result = {"stations":rows, "total_native_displacement_mm":float(delta.sum()), "peak_native_displacement_mm":float(delta.max()),
              "changed_native_vertex_count":int((delta!=0.).sum()),
              "centre_to_far_change_mm":rows[-1]["preview_displacement_outward_mm"]-rows[0]["preview_displacement_outward_mm"],
              "basis":"fixed native material barycentrics from actual double-view before/archived source; draft independently evaluated in Blender"}
    put(leaf/"ACTUAL_PREVIEW_NATIVE_STATIONS.json",result)
    return result


def guidance(rpc,leaf,session,sources,args,arm):
    history=ABS_083/"artec_B/service_wire/7604/IN.jsonl"
    frames=[json.loads(line) for line in history.read_text(encoding="utf-8").splitlines()]
    pending=dict(args["fixed_far"])
    for index in (5,6,9):
        archived=frames[index]["params"]["arguments"]
        err=invoke(rpc,leaf,f"REAL_083_OBSERVATION_ERROR_{index}",archived,expect_error=True)
        ensure("local_refine_expression_observation_arguments_invalid" in str(err) and not err.get("writes",0),err)
        if arm=="B":
            ensure(err["caller_selected_current"]["box" if index!=9 else "pixel"]==
                   archived["target"]["box" if index!=9 else "pixel"] and
                   "historical original and corresponding location" in err["selection_needed"],err)
        else:
            ensure(not err.get("next_actions"),err)
    tag="REAL_EXACT_COMPARE_BEFORE_ORIGINALS"
    refused=invoke(rpc,leaf,tag,pending,expect_error=True)
    ensure("guided_reference_read_exact_original_images_first" in str(refused) and not refused.get("writes",0),refused)
    if arm=="A":
        ensure(not refused.get("next_actions"),refused)
        return False
    actions=refused["next_actions"]
    ensure(actions["retry_after_originals"]["arguments"]==pending,actions)
    restored=follow(rpc,leaf,"READ_EXACT_MISSING_ORIGINALS_FROM_OWN_ACTION",actions["read_missing_originals"])
    hashes=[sources[role]["views"]["front"]["file"]["sha256"] for role in ("current","historical")]
    envelope=read(leaf/"READ_EXACT_MISSING_ORIGINALS_FROM_OWN_ACTION.json")
    ensure(restored["status"]=="gallery_ready" and envelope["image_count"]==2 and
           [v["sha256"] for v in envelope["images"]]==hashes,restored)
    put(leaf/"ORDINARY_GUIDANCE_REPLAY.json",{"original_source":pin(history),"zero_based_frames":[5,6,9],
        "both_exact_originals_delivered":hashes,"explicit_replay_request":actions["retry_after_originals"]})
    return True


def run(rpc, leaf, session, sources, owner, subject, before, arm, lane):
    if lane=="wind":
        return held_wind(rpc,leaf,session,sources)
    if lane in {"normal","far_only","common","higher"}:
        from controlled084 import enforce
        return enforce(rpc,leaf,session,sources,owner,subject,before,lane)
    args=real_083_points(leaf,session,sources)
    if not guidance(rpc,leaf,session,sources,args,arm):
        load_originals(rpc,leaf,session,sources,("front",))
    if lane=="replay":
        return {"errors_and_originals_replayed":True}
    primary=invoke(rpc,leaf,"CORRECTED_FIXED_FAR",args["fixed_far"])
    primary_evidence=controls(primary,(.9077117,0.,.9077124))
    ensure(primary["target"]["triangle"]==73260 and primary_evidence["far"]["triangle"]==219218 and
           primary_evidence["supports_outward_center_trial_assessment"] and
           abs(primary["proposed_outward_gap_mm"]-.90771)<.0001,primary)
    if lane=="main":
        small={k:v for k,v in args["fixed_far"].items() if k!="measurement_detail"}
        summary=invoke(rpc,leaf,"CORRECTED_FIXED_FAR_BRIEF",small)
        ensure("station_pairs" not in summary["cheekward_center"] and
               all(primary_evidence[k]==v for k,v in summary["cheekward_center"].items()),summary)
        see=invoke(rpc,leaf,"CORRECTED_BOTH_ENDPOINTS_DIFFER",args["moving_far"])
        conflict=controls(see,(.1546454,.2063804,-.0517350))
        ensure(see["target"]["triangle"]==73295 and conflict["far"]["triangle"]==219211 and see["transfer"]=="unknown",see)
        forbidden=prepare_args({k:v for k,v in args["moving_far"].items() if k!="measurement_detail"})
        no=fail(rpc,leaf,"CORRECTED_BOTH_ENDPOINTS_DIFFER_NO_PREPARE",forbidden,
                "cheekward_center_and_slope_conflict_if_far_held")
        horizontal=invoke(rpc,leaf,"UNCHANGED_HORIZONTAL_RELIEF",args["horizontal"])
        ensure(horizontal["target"]["triangle"]==73263 and abs(horizontal["proposed_outward_gap_mm"]-.853218)<.00001 and
               "cheekward_center" not in horizontal and horizontal["writes"]==0,horizontal)
        put(leaf/"CORRECTED_ORDINARY_CALIBRATION.json",{"primary":primary_evidence,"conflict":conflict,
            "horizontal":horizontal,"conflict_refusal":no})
        foreground(rpc,leaf,subject,owner,sources["current"],args["fixed_far"],primary_evidence)
        bad={**args["fixed_far"],"reference":args["moving_far"]["reference"]}
        mismatch=invoke(rpc,leaf,"INDIVIDUALLY_VISIBLE_BUT_WRONG_MATERIAL_PAIR",bad)
        ensure(mismatch["transfer"]!="supported" and mismatch["writes"]==0,mismatch)
        ensure(host.base.probe(owner,leaf,"NATIVE_AFTER_READONLY_CONTROLS",subject)==before,
               "controls wrote a player edit")
    if lane=="external":
        return external_edit(rpc,leaf,session,owner,subject,before,args["fixed_far"])
    action = None
    if arm=="B":
        eligible=primary["next_actions"]["prepare_with_confirmed_strength"]
        action=next(row for row in eligible if row["arguments"]["strength"]=="moderate")
    return ship_or_restore(rpc,leaf,session,sources,owner,subject,before,args["fixed_far"],primary_evidence,lane=="save",action)




def external_edit(rpc,leaf,session,owner,subject,before,args):
    inputs=prepare_args({k:v for k,v in args.items() if k!="measurement_detail"})
    native_before=native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_BEFORE")
    ready=prepare(rpc,leaf,"ACTUAL_SIGNED_CENTER_PREPARATION",inputs)
    draft=follow(rpc,leaf,"TRIAL_VIA_EXACT_RETURNED_ACTION",ready["next_actions"]["preview"])
    ref=draft["preview_ref"]
    review_args={"op":"review","session_id":session,"preview_ref":ref}
    review=invoke(rpc,leaf,"GENUINE_REVIEW_BEFORE_EXTERNAL_EDIT",review_args)
    ensure(review["checks"]["status"]=="pass",review)
    good=host.base.probe(owner,leaf,"DRAFT_AS_REVIEWED",subject)
    save={"op":"commit","session_id":session,**host.base.commit_request(draft,review,"084-external-control")}
    host.base.gui_qa(owner,"EXTERNAL_NATIVE_EDIT_AFTER_REVIEW",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
bpy.app.driver_namespace['human_eye_084_pristine_transform']=obj.location.copy()
obj.location.z+=.00030
bpy.context.view_layer.update()
print('actual subject transform changed',list(obj.location))
""",leaf)
    try:
        changed=host.base.probe(owner,leaf,"NATIVE_AFTER_PRIVATE_EXTERNAL_EDIT",subject)
        # Local coordinates remain the same in this transform control. Compare
        # world coordinates from Blender and the actual visible geometry path.
        path=native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_EXTERNAL_TRANSFORM")
        with np.load(path,allow_pickle=False) as external, np.load(native_before,allow_pickle=False) as initial:
            vectors=external["world_mm"]-initial["world_mm"]
            ensure(np.count_nonzero(np.abs(vectors[:,2])>.20)>len(vectors)//2, "Actual world transform not changed")
        rejected=invoke(rpc,leaf,"READING_REVIEW_AFTER_NATIVE_TRANSFORM",review_args,expect_error=None)
        blocked=invoke(rpc,leaf,"REVIEWED_REQUEST_CANNOT_SAVE_AFTER_EXTERNAL_EDIT",save,expect_error=None)
        ensure(blocked.get("status")!="saved" and not list((leaf/"delivery").glob("*.blend")),blocked)
        ensure(host.base.probe(owner,leaf,"EXISTING_DRAFT_AND_EXTERNAL_EDIT_NOT_OVERWRITTEN",subject)==changed,
               "Stale save mutated existing draft or external edit")
    finally:
        host.base.gui_qa(owner,"RESTORE_PRIVATE_AUTHORED_TRANSFORM",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
obj.location=bpy.app.driver_namespace.pop('human_eye_084_pristine_transform')
bpy.context.view_layer.update()
print('restored same native transform')
""",leaf)
    ensure(host.base.probe(owner,leaf,"AFTER_STALE_SAVE_RESTORE_PREV_DRAFT",subject)==good,
           "Stale operation changed shape or keys")
    reverted=invoke(rpc,leaf,"ACTUAL_ROLLBACK",{"op":"revert","session_id":session,"preview_ref":ref})
    ensure(reverted["base_evaluated_geometry_exact"] and host.base.probe(owner,leaf,"NATIVE_EXACTLY_RESTORED",subject)==before,reverted)
    return {"stale_verification":rejected,"stale_save":blocked,"prior_exact_draft_preserved":True,
            "revert":reverted}
