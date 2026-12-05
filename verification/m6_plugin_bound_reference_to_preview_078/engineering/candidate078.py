"""Exercise repaired 078 comparison, authority and draft safeguards against Blender."""
from copy import deepcopy

from check078 import ensure, follow, host, invoke, original_requests, prior, put, read, read_scope, record_failure
from project078 import pair


def compare_args(session,views,point,reference,*,camera="front",donor="historical",feature="horizontal_relief"):
    return {"op":"compare_reference","session_id":session,
            "target":{"image_ref":views["current",camera],"pixel":point},
            "reference":{"image_ref":views[donor,camera],"pixel":reference},
            "feature":feature,"preserve":prior.PRESERVE}


def comparison(rpc,leaf,tag,args,*,scope=None,transfer=None):
    value = invoke(rpc,leaf,tag,args)
    context = value["selection_context"]
    ensure(value["status"]=="reference_compared" and value["writes"]==0
           and value["geometry_edit_authorized"] is False and context["geometry_moved_this_request"] is False,value)
    if scope is not None:
        ensure(context["bound_scope_ref"]==scope["scope_ref"]
               and context["trial_attempts_remaining"]==1,value)
    if transfer is not None:
        ensure(value["transfer"]==transfer,value)
    return value


def bind_observation(rpc,leaf,label,located):
    args = read_scope(rpc,leaf,label,located)
    bound = invoke(rpc,leaf,label+"_BIND",args)
    ensure(bound["status"]=="bound",bound)
    return bound


def route_scope(rpc,leaf,tag,selected,triangle):
    located = follow(rpc,leaf,tag+"_LOCATE",selected["next_actions"]["locate"])
    ensure(located["status"]=="source_identified" and located["source_triangle"]==triangle
           and located["guided_reference_relation_ref"]==selected["relation_ref"],located)
    return bind_observation(rpc,leaf,tag,located)


def compare_with_real_occluder(rpc,leaf,owner,args,scope,point,armed_action):
    host.base.gui_qa(owner,"OWNED_REAL_FOREGROUND",f"""import bpy
p={point!r}
bpy.ops.mesh.primitive_cube_add(size=.002,location=(p[0],p[1],p[2]+.008))
bpy.context.object.name='M6 078 Owned Foreground'
print(bpy.context.object.name)
""",leaf)
    try:
        stale=follow(rpc,leaf,"PRIOR_RELATION_AFTER_REAL_SCENE_CHANGE",armed_action,error=True)
        ensure(not stale.get("host_mutation_started",False),stale)
        region=comparison(rpc,leaf,"ACTUAL_FIRST_SURFACE_OCCLUDED",args,scope=scope,transfer="unknown")
        ensure(region["target"]["reason"]=="other_object_is_first_in_view" and "preview" not in region["next_actions"],region)
    finally:
        host.base.gui_qa(owner,"OWNED_FOREGROUND_REMOVED","""import bpy
bpy.data.objects.remove(bpy.data.objects['M6 078 Owned Foreground'],do_unlink=True)
print('removed owned foreground')
""",leaf)
    return region


def replay_blender_trial(rpc,leaf,owner,subject,before,session,after_select,scope,args):
    assess = follow(rpc,leaf,"ASSESS_SELECTED_REFERENCE_IN_CURRENT_SCOPE",after_select["next_actions"]["assess"])
    status=assess["trial_readiness"]
    ensure(assess["writes"]==0 and status["geometry_moved_this_request"] is False
           and status["moved_vertex_count"]==0 and status["can_start_reversible_preview"] is True
           and status["trial_attempts_remaining"]==1
           and status["final_save_authorized_by_measurement"] is False,status)
    ensure(before==host.base.probe(owner,leaf,"AFTER_READS_BEFORE_PREVIEW",subject),
           "Read-only comparison or assessment changed native shape/key state")
    action=assess["next_actions"]["preview"]
    ensure(action["arguments"]["scope_ref"]==scope["scope_ref"]
           and action["arguments"]["relation_ref"]==after_select["relation_ref"],action)
    draft=follow(rpc,leaf,"TRIAL_VIA_EXACT_RETURNED_ACTION",action)
    ensure(draft["status"]=="previewed",draft)
    ref=draft["preview_ref"]
    try:
        evidence=draft["surface_estimate"]["same_side_history"]
        ensure(evidence["guided_reference_relation_ref"]==after_select["relation_ref"],evidence)
        actual = prior.prior.retained.actual_arrays(leaf,owner,subject)
        inputs=read(prior.PAST/"artec_input/INPUT.json")
        score=prior.prior.score(leaf,inputs,actual,scope["source_vertices"])
        ensure(score["geometry_pass"] and score["unmarked_faces"]==524,score)
        active=host.base.probe(owner,leaf,"ACTUAL_ACTIVE_DRAFT",subject)
        ensure(active["keys"]!=before["keys"] and active["evaluated"]!=before["evaluated"],active)
        stale=invoke(rpc,leaf,"ACTIVE_ORIGINAL_IMAGE_STALE",args,error=True)
        record_failure(stale,"guided_reference_original_image_expired_after_geometry_change")
        bad_args={**args,"reference":{"image_ref":"reference-image:"+"0"*64,"pixel":[996,571]}}
        denied=invoke(rpc,leaf,"ACTIVE_IMAGE_REF_INVALID",bad_args,error=True)
        record_failure(denied,"guided_reference_read_exact_original_images_first")
        spent=invoke(rpc,leaf,"ACTIVE_OLD_RELATION_DENIED",action["arguments"],error=True)
        record_failure(spent,"guided_reference_relation_expired")
        ensure(active==host.base.probe(owner,leaf,"ACTIVE_UNCHANGED_AFTER_FAILED_REQUESTS",subject),
               "Failure changed active draft")
        held=invoke(rpc,leaf,"ACTIVE_ASSESS_DESCRIBES_EXISTING_DRAFT",{
            "op":"assess_eye_damage","session_id":session,"scope_ref":scope["scope_ref"],"strength":"moderate"})
        ensure(held["trial_readiness"]["active_preview_ref"]==ref
               and held["trial_readiness"]["can_start_reversible_preview"] is False
               and held["trial_readiness"]["trial_attempts_remaining"]==0,held)
        pictures=follow(rpc,leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",held["next_actions"]["view_current_draft"])
        ensure(pictures["preview_ref"]==ref and pictures["status"]=="preview_view" and len(pictures["images"])>=4,pictures)
        review=invoke(rpc,leaf,"ACTUAL_PROTECTION_AND_REVIEW",{"op":"review","session_id":session,"preview_ref":ref})
        ensure(review["preview_ref"]==ref and review["checks"]["status"]=="pass",review)
        ensure(active==host.base.probe(owner,leaf,"ACTIVE_UNCHANGED_AFTER_REVIEW",subject),
               "Reading same-draft images or review changed native state")
    finally:
        restored=invoke(rpc,leaf,"ACTUAL_ROLLBACK",{"op":"revert","session_id":session,"preview_ref":ref})
        ensure(restored["base_evaluated_geometry_exact"],restored)

    old_ref=invoke(rpc,leaf,"OLD_RELATION_STILL_INVALID_AFTER_ROLLBACK",action["arguments"],error=True)
    record_failure(old_ref,"guided_reference_relation_expired")
    reread=comparison(rpc,leaf,"ORIGINAL_READABLE_AFTER_ROLLBACK_BUT_NOT_WRITABLE",args,transfer="supported")
    ensure(reread["relation_ref"]!=after_select["relation_ref"]
           and reread["selection_context"]["trial_attempts_remaining"]==0
           and reread["selection_context"]["next_stage"]=="trial_attempt_limit_reached",reread)
    exhausted=invoke(rpc,leaf,"READINESS_AFTER_ROLLBACK_ATTEMPT_SPENT",{
        "op":"assess_eye_damage","session_id":session,"scope_ref":scope["scope_ref"],"strength":"moderate",
        "relation_ref":reread["relation_ref"]})
    ensure(exhausted["trial_readiness"]["can_start_reversible_preview"] is False
           and exhausted["trial_readiness"]["reason"]=="trial_attempt_limit_reached"
           and exhausted["trial_readiness"]["trial_attempts_remaining"]==0,exhausted)
    return {"draft":draft,"score":score,"picture_licenses":pictures["originals_delivery"],"review":review}


def artec(rpc,leaf,session,sources,summary,owner,subject,before):
    views=prior.gallery(rpc,leaf,session)
    raw=original_requests(leaf)
    baseline=deepcopy(raw[1])
    baseline["preserve"]=baseline.pop("protect")
    initial=baseline["target"]["pixel"]
    own=compare_args(session,views,initial,initial,donor="current")
    unguided=comparison(rpc,leaf,"NEW_SCOPE_SAME_CURRENT_MATERIAL",own,transfer="unchanged")
    ensure(unguided["selection_context"]["registered_source_triangle"] is None
           and unguided["selection_context"]["bound_scope_ref"] is None,unguided)
    located=invoke(rpc,leaf,"REGISTERED_WITHOUT_PRIOR_BIND",{"op":"diagnose_coarse_eye","session_id":session})
    registered=comparison(rpc,leaf,"OLD_LEGAL_REQUEST_AFTER_OBSERVATION",baseline,transfer="supported")
    ensure(registered["selection_context"]["bound_scope_ref"] is None
           and registered["selection_context"]["registered_source_triangle"]==located["source_triangle"],registered)
    bound=bind_observation(rpc,leaf,"ORIGINAL_PERMISSION",located)
    slope,relief=(comparison(rpc,leaf,"REPLAY_077_LITERAL_"+str(i),arg,scope=bound) for i,arg in enumerate(raw))
    for side in ("target","reference"):
        section=slope[side]["section"]
        ensure(section.get("unit")=="mm/mm" and len(section["samples"])==section["stations"]==8
               and all("reason" in row and "outward_mm" in row and "offset_mm" in row for row in section["samples"]),slope)
    ensure(relief["transfer"]=="supported" and relief["preserve"]==baseline["preserve"]
           and relief["next_actions"]["assess"]["arguments"]["scope_ref"]==bound["scope_ref"],relief)
    pos=comparison(rpc,leaf,"REORDERED_COMPLETE_LEGACY_PROTECTIONS",
                   {**raw[1],"protect":list(reversed(raw[1]["protect"]))},scope=bound,transfer="supported")
    conflict=invoke(rpc,leaf,"CONFLICTING_PROTECTION_NAMES",
                    {**baseline,"protect":["lower_lid","contralateral_eye"]},error=True)
    ensure("protect" in str(conflict) and "conflict" in str(conflict),conflict)
    missing=invoke(rpc,leaf,"MISSING_PROTECTION_NAMES",
                   {**baseline,"preserve":["lower_lid","contralateral_eye"]},error=True)
    ensure("guided_reference_preserve_requires_lower_lid_contralateral_eye_and_other_skin" in str(missing),missing)
    comparison(rpc,leaf,"BOUND_SCOPE_UNCHANGED_AFTER_SELECTING_ITSELF",own,scope=bound,transfer="unchanged")
    opposite=compare_args(session,views,initial,[1440-initial[0],initial[1]],donor="current")
    comparison(rpc,leaf,"BOUND_SCOPE_OPPOSITE_NOT_PROVEN",opposite,scope=bound,transfer="unknown")
    comparison(rpc,leaf,"BOUND_SCOPE_HARD_PROTECTION_STOP",
               compare_args(session,views,[420,470],initial),scope=bound,transfer="unknown")

    multi=pair(leaf,sources,initial)
    views_needed=[views[alias,"right_near"] for alias in ("current","historical")]
    photos=invoke(rpc,leaf,"NEAR_VIEW_GALLERY_BYTES",{"op":"reference_gallery","session_id":session,"image_refs":views_needed})
    ensure(photos["image_bytes"]>0,photos)
    cross=compare_args(session,views,multi["current"]["near_pixel"],multi["historical"]["near_pixel"],camera="right_near")
    planned=comparison(rpc,leaf,"CROSS_CAMERA_DISTINCT_NATIVE_TARGET",cross,scope=bound,transfer="supported")
    for alias,side in (("current","target"),("historical","reference")):
        ensure(planned[side]["triangle"]==multi[alias]["triangle"] and planned[side]["view_role"]=="right_near",planned)
    ensure(planned["target"]["triangle"]!=located["source_triangle"]
           and "assess" not in planned["next_actions"] and "locate" in planned["next_actions"],planned)
    foreign=invoke(rpc,leaf,"READABLE_OTHER_POINT_NOT_AUTHORIZED_ON_OLD_SCOPE",{
        "op":"assess_eye_damage","session_id":session,"scope_ref":bound["scope_ref"],"strength":"moderate",
        "relation_ref":planned["relation_ref"]},error=True)
    record_failure(foreign,"guided_reference_target_requires_returned_locate_and_new_bound_scope")
    moved_scope=route_scope(rpc,leaf,"REBIND_DISTINCT_NEAR_VIEW_NATIVE_POINT",planned,planned["target"]["triangle"])
    rebound=comparison(rpc,leaf,"CROSS_CAMERA_SUPPORTED_AFTER_NATIVE_REBIND",cross,scope=moved_scope,transfer="supported")
    ensure(rebound["next_actions"]["assess"]["arguments"]["scope_ref"]==moved_scope["scope_ref"],rebound)

    still_other=comparison(rpc,leaf,"SWAP_BACK_TO_ORIGINAL_NATIVE_POINT",baseline,scope=moved_scope,transfer="supported")
    ensure("assess" not in still_other["next_actions"],still_other)
    restored_scope=route_scope(rpc,leaf,"REBIND_ORIGINAL_NATIVE_POINT",still_other,located["source_triangle"])
    armed=comparison(rpc,leaf,"ORIGINAL_RELATION_BEFORE_REAL_SCENE_CHANGE",baseline,scope=restored_scope,
                     transfer="supported")
    compare_with_real_occluder(rpc,leaf,owner,baseline,restored_scope,relief["target"]["world"],
                               armed["next_actions"]["assess"])
    newly=comparison(rpc,leaf,"RESELECT_HISTORY_AFTER_FOREGROUND_REMOVED",baseline,scope=restored_scope,transfer="supported")
    ensure("locate" in newly["next_actions"] and "assess" not in newly["next_actions"],newly)
    restored_scope=route_scope(rpc,leaf,"REBOUND_AFTER_REAL_SCENE_CHANGE",newly,newly["target"]["triangle"])
    newly=comparison(rpc,leaf,"REBOUND_SCOPE_READY_FOR_ASSESSMENT",baseline,scope=restored_scope,transfer="supported")
    ensure(newly["next_actions"]["assess"]["arguments"]["relation_ref"]==newly["relation_ref"],newly)
    summary.update(legacy_literals_accepted=2,registered_read_only=True,
                   supported_cross_camera_alternate=planned["target"]["triangle"],legacy_anchor=located["source_triangle"],
                   route_before_preview=newly,detail_slope_has_points=True,reorder_accepted=pos["preserve"],
                   real_trial=replay_blender_trial(rpc,leaf,owner,subject,before,session,newly,restored_scope,baseline))


def windy(rpc,leaf,session,summary):
    views=prior.gallery(rpc,leaf,session)
    center=[917,839]
    normal=compare_args(session,views,center,center)
    horizontal=comparison(rpc,leaf,"WIND_READ_HORIZONTAL",normal,transfer="unknown")
    ensure(horizontal["target"]["triangle"]==50570 and horizontal["target"]["section"]["covered"]==15,horizontal)
    vertical=comparison(rpc,leaf,"WIND_READ_VERTICAL_WITH_INDIVIDUAL_STATIONS",
                        {**normal,"feature":"cheekward_slope","measurement_detail":"points"},transfer="unknown")
    ensure(vertical["target"]["section"]["covered"]<vertical["target"]["section"]["stations"]
           and any(row["reason"] for row in vertical["target"]["section"]["samples"]),vertical)
    wrong=comparison(rpc,leaf,"WIND_ACTUAL_WRONG_MATERIAL",
                     compare_args(session,views,[917,818],center),transfer="unknown")
    ensure(wrong["target"]["reason"]=="first_hit_not_registered_skin",wrong)
    old=invoke(rpc,leaf,"WIND_ORIGINAL_LONGITUDINAL_15_OF_57",
               {"op":"measure_same_side_surface","session_id":session})
    ensure(old["transfer_status"]=="unknown",old)
    refused=invoke(rpc,leaf,"WIND_PHYSICAL_WRITE_REQUEST_REFUSED",
                  {"op":"preview","session_id":session,"scope_ref":"invalid-wind","edit":"reconstruct_eye","strength":"moderate"},
                  error=True)
    ensure("write" in str(refused) or "read_only" in str(refused),refused)
    summary.update(horizontal=horizontal,vertical=vertical,original=old,wrong_material=wrong)


def candidate(rpc,leaf,session,case,sources,summary,owner,subject,before):
    if case=="artec":
        artec(rpc,leaf,session,sources,summary,owner,subject,before)
    else:
        windy(rpc,leaf,session,summary)
