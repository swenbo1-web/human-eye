"""Verify explicit matched-point trial and public engineering controls."""
import numpy as np

from ordinary089 import PRESERVE, ROOT, TOOL, ensure, host, invoke, pin, read, put
from check079 import follow
from candidate081 import native_arrays
from candidate086 import actual_revert, actual_save
from candidate088 import verify_review_images
from score078 import above_fraction, artec_data, boundary_angles


def exact_point(session, sources, current, old=None, *, current_view="front", history_view="front"):
    return {"session_id":session,"op":"compare_reference","feature":"horizontal_relief","preserve":list(PRESERVE),
        "target":{"image_ref":sources["current"]["views"][current_view]["image_ref"],"pixel":list(current)},
        "reference":{"image_ref":sources["historical"]["views"][history_view]["image_ref"],
                     "pixel":list(current if old is None else old)}}


def regional_row(leaf,label="CHANGED"):
    return read(leaf/("ORDINARY_"+label+".json"))["value"]


def explicit(rpc,leaf,session):
    changed=regional_row(leaf)
    candidate=changed["next_actions"].get("inspect_changed_target_material_point")
    ensure(candidate and candidate.get("compare_these_points_if_selected"),changed.get("next_actions"))
    action=candidate["compare_these_points_if_selected"]
    args=action["arguments"]
    ensure(args["session_id"]==session and args["feature"]=="horizontal_relief" and
           args["preserve"]==list(PRESERVE),args)
    first=follow(rpc,leaf,"ACTUAL_TARGET_POINT",action)
    proof=matcher(first)
    if not proof["selected_reference_is_match"]:
        action=first["next_actions"]["inspect_same_material_point"]
        ensure(action["arguments"]["target"]==args["target"],action)
        selected=follow(rpc,leaf,"ACTUAL_USER_ADOPTS_MATERIAL_MATE",action)
    else:
        selected=first
    ensure(matcher(selected)["selected_reference_is_match"] and selected["transfer"]=="supported",selected)
    signed=matcher(selected)["signed_outward_mm"]
    ensure(signed<-.021 and not selected["geometry_edit_authorized"],selected)
    return action["arguments"],selected


def matcher(body):
    match=body["material_correspondence"]
    ensure(match["status"]=="matched" and match["native_endpoint_error_mm"]<=.008 and
           match["paired_visibility"]=="two_registered_first_layers_each" and
           all(side in match for side in ("current","historical")),match)
    return match


def score(leaf,sources,base_path,trial_path):
    """Independently reuse the unchanged 524 face mask. Decompose actual error into axial/tangent/3D."""
    fixed,settings,original_current,historical,faces,earned,original_damage,hard,patch=artec_data()
    with np.load(base_path,allow_pickle=False) as a, np.load(trial_path,allow_pickle=False) as b:
        base_mesh,trial_mesh=a["world_mm"],b["world_mm"]
        ensure(np.array_equal(a["faces"],faces) and np.array_equal(b["faces"],faces),
               "Real trial changed ordered topology")
    with np.load(sources["current"]["native"]["path"],allow_pickle=False) as archived:
        ensure(np.array_equal(base_mesh,archived["world"]*1000.) and np.array_equal(faces,archived["triangles"]),
               "Real live geometry differs from regenerated current baseline")
    world_delta=trial_mesh-base_mesh
    moved=np.any(world_delta!=0.,axis=1)
    known_protected={kind:int(np.count_nonzero(moved&mask)) for kind,mask in hard.items()}
    unsupported=int(np.count_nonzero(moved&~earned))
    original_clean=int(np.count_nonzero(moved&~original_damage&earned))
    ensure(all(count==0 for count in known_protected.values()) and unsupported==original_clean==0,
           (known_protected,unsupported,original_clean))
    applied=world_delta@np.asarray(settings["direction"])
    tangential=world_delta-applied[:,None]*np.asarray(settings["direction"])
    ensure(np.max(np.linalg.norm(tangential,axis=1))<1e-7, "Original outward trial gained an unauthorized lateral edit")
    reference_faces=faces[patch]
    q,r,s=historical[reference_faces].transpose(1,0,2)
    areas=np.linalg.norm(np.cross(r-q,s-q),axis=1)*.5
    axis=np.asarray(settings["direction"])
    limit=fixed["metric"]["repeat_mm"]

    def rms(rows):
        integral=(np.square(rows.sum(axis=1)).sum(axis=1)+np.square(rows).sum(axis=(1,2)))/12.
        return float(np.sqrt(np.average(integral,weights=areas)))

    def metrics(world):
        residual=(world-historical)[reference_faces]
        axial=residual@axis
        tangent=residual-axial[:,:,None]*axis
        return {"axial_rms_mm":rms(axial[:,:,None]),"tangent_rms_mm":rms(tangent),"total_rms_mm":rms(residual),
                "axial_inward_excess_mm2":sum(area*above_fraction(-d-limit) for area,d in zip(areas,axial)),
                "axial_outward_excess_mm2":sum(area*above_fraction(d-limit) for area,d in zip(areas,axial))}
    before,after=metrics(base_mesh),metrics(trial_mesh)
    displacement=np.linalg.norm(world_delta,axis=1)
    score={"before":before,"after":after,"axial_gain_mm":before["axial_rms_mm"]-after["axial_rms_mm"],
           "current_residual_tangent_unchanged":np.array_equal(
               (base_mesh-historical)[:,0],(trial_mesh-historical)[:,0]),
           "frozen_unmarked_faces":int(patch.sum()), "normal_licensed_moved":original_clean, "unlicensed_moved":unsupported,
           "hard_protected_moved":known_protected,"moved":int(np.count_nonzero(moved)),
           "total_mm":float(displacement.sum()),"peak_mm":float(displacement.max()),
           "folds":boundary_angles(base_mesh,trial_mesh,faces,moved,fixed["metric"]["fold_increase_max_deg"]),
           "axial_gain_exceeds_repeatability":before["axial_rms_mm"]-after["axial_rms_mm"]>limit}
    put(leaf/"ACTUAL_FIXED_524_FACE_SCORE.json",score)
    return score


def denied(rpc,leaf,name,args,reason=None):
    reply=invoke(rpc,leaf,name,args,expect_error=None)
    ensure(not reply.get("writes",0) and not reply.get("host_mutation_started") and
           reply.get("status") not in ("prepared","previewed","saved","verified") and
           (not reason or reason in str(reply)),reply)
    return reply


def base_controls(rpc,leaf,owner,subject,before,session,sources):
    selection=regional_row(leaf)["next_actions"]["inspect_changed_target_material_point"]["compare_these_points_if_selected"]
    pick=selection["arguments"]
    point=invoke(rpc,leaf,"POINT_BEFORE_REAL_FOREGROUND",pick)
    proof=matcher(point)
    original=proof["current"]
    normal=np.asarray(sources["current"]["views"][original["view_role"]]["world_camera"])[:3,2]
    at=(np.asarray(original["world"])+.005*normal).tolist()
    name="M6 089 private 0.35 mm foreground"
    host.base.gui_qa(owner,"PRIVATE_NEAR_OCCLUDER",f"""import bpy
prior=bpy.context.view_layer.objects.active
bpy.app.driver_namespace['m6089_active']=prior
bpy.ops.mesh.primitive_cube_add(size=.00035,location={at!r})
bpy.context.object.name={name!r}
bpy.context.view_layer.update()
print(bpy.context.object.name,tuple(bpy.context.object.location))
""",leaf)
    try:
        clipped=invoke(rpc,leaf,"OCCLUDED_TRUE_CURRENT_POINT_UNKNOWN",pick)
        ensure(clipped.get("material_correspondence",{}).get("status")=="unknown" and
               clipped["target"]["reason"]=="other_object_is_first_in_view" and
               not clipped.get("geometry_edit_authorized"),clipped)
        rejected=denied(rpc,leaf,"ACTUAL_OCCLUDED_PAIR_CANNOT_PREPARE",
                       {**pick,"op":"prepare_reference_trial","strength":"moderate"})
    finally:
        host.base.gui_qa(owner,"REMOVE_ONLY_OWNED_FOREGROUND",f"""import bpy
bpy.data.objects.remove(bpy.data.objects[{name!r}],do_unlink=True)
bpy.context.view_layer.objects.active=bpy.app.driver_namespace.pop('m6089_active')
bpy.context.view_layer.update()
print('restored')
""",leaf)
    protected=exact_point(session,sources,[420,470])
    value=invoke(rpc,leaf,"TRUE_PROTECTED_MATERIAL_LOCATION",protected)
    face=value["target"]["triangle"]
    _,_,_,_,faces,allowed,_,hard,_=artec_data()
    vertices=faces[face]
    ensure(face==120923 and not allowed[vertices].any() and any(mask[vertices].all() for mask in hard.values()),value)
    keep=denied(rpc,leaf,"PROTECTED_SOURCE_CANNOT_PREPARE",{**protected,"op":"prepare_reference_trial","strength":"moderate"})
    stale=denied(rpc,leaf,"WRONG_OLD_IMAGE_REFERENCE",{**pick,"reference":{**pick["reference"],"image_ref":"reference-image:"+"0"*64}})
    ensure(stale.get("error") in ("guided_reference_unknown_or_expired_image",
          "guided_reference_read_exact_original_images_first"),stale)
    host.base.gui_qa(owner,"ACTUAL_EXTERNAL_OBJECT_TRANSFORM",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
bpy.app.driver_namespace['m6089_site']=obj.location.copy()
obj.location.z+=.0003
bpy.context.view_layer.update()
print(list(obj.location))
""",leaf)
    try:
        refused=denied(rpc,leaf,"STALE_REGISTERED_SOURCE_AFTER_REAL_TRANSFORM",pick,
                 "guided_reference")
        ensure(refused.get("status")!="reference_compared" or refused.get("transfer")!="supported",refused)
    finally:
        host.base.gui_qa(owner,"RESTORE_PRIVATE_WORLD_TRANSFORM",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
obj.location=bpy.app.driver_namespace.pop('m6089_site')
bpy.context.view_layer.update()
print(list(obj.location))
""",leaf)
    ensure(host.base.probe(owner,leaf,"CONTROLS_LEFT_NATIVE_BASE_EXACT",subject)==before,
           "A reviewed refusal changed inputs")
    return {"foreground":clipped,"blocked_preview":rejected,"protected":keep,"unknown_image":stale,
            "external_edit":refused,"no_native_change":True,"source_region_initial":pin(leaf/"ORDINARY_CHANGED.json")}


def holdout_midpoints(rpc,leaf,session,sources):
    frozen=read(ROOT/"engineering_inputs/CASEBOOK.json")["planning_source_probe"]["public_front_boxes"]
    rows={}
    for label,box in frozen.items():
        hits=[]
        for index in range(64):
            i,j=divmod(index,8)
            pixel=[box["x1"]+(j+.5)*(box["x2"]-box["x1"])/8,
                   box["y1"]+(i+.5)*(box["y2"]-box["y1"])/8]
            request=exact_point(session,sources,pixel)
            name=f"HOLDOUT_{label.upper()}_{index:02}"
            result=invoke(rpc,leaf,name,request,expect_error=None)
            proof=result.get("material_correspondence",{})
            ensure(not result.get("geometry_edit_authorized") and not result.get("writes",0),result)
            hits.append({"query_pixel":pixel,"receipt":pin(leaf/(name+".json")),"status":proof.get("status"),
                         "reason":proof.get("reason") or result.get("reason") or result.get("error")})
        rows[label]=hits
    put(leaf/"ACTUAL_128_MIDPOINT_CALLS.json",rows)
    return {"detached_holdout":pin(leaf/"ACTUAL_128_MIDPOINT_CALLS.json")}



def legacy_explicit(rpc,leaf,session,sources):
    fixed=read(ROOT/"engineering_inputs/LEGACY_FIXED_73260.json")
    ensure(fixed["gallery_current_source"]==sources["current"]["source"] and
           fixed["historical_source"]==sources["historical"]["source"],
           "Changed inputs for preregistered legacy material point")
    point=exact_point(session,sources,fixed["current_lateral_projection_px"])
    observed=invoke(rpc,leaf,"PREREGISTERED_73260_CURRENT_MATERIAL_CONTROL",point)
    measured=matcher(observed)
    ensure(measured["current"]["triangle"]==73260 and
           max(abs(a-b) for a,b in zip(measured["current"]["barycentric"],fixed["original_barycentric"]))<.002,
           measured["current"])
    mate=observed
    if not measured["selected_reference_is_match"]:
        action=observed["next_actions"]["inspect_same_material_point"]
        ensure(action["arguments"]["target"]==point["target"],action)
        mate=follow(rpc,leaf,"ACTUAL_LEGACY_POINT_TAKES_B_RETURNED_MATE",action)
        point=action["arguments"]
    ensure(matcher(mate)["selected_reference_is_match"] and mate["transfer"]=="supported",mate)
    return point,mate


def more(rpc,leaf,owner,subject,before,session,sources,lane,entry,trial,controls,legacy):
    if controls and lane=="holdout":
        return holdout_midpoints(rpc,leaf,session,sources)
    if controls and not trial:
        return base_controls(rpc,leaf,owner,subject,before,session,sources)
    args, selected=legacy_explicit(rpc,leaf,session,sources) if legacy else explicit(rpc,leaf,session)
    ready=invoke(rpc,leaf,"AUTHENTIC_REGISTERED_POINT_PREPARATION",
                 {**args,"op":"prepare_reference_trial","strength":"moderate"})
    ensure(ready["status"]=="prepared" and ready["writes"]==0 and ready["moved_vertex_count"]==0 and
           ready["selection"]["strength"]=="moderate",ready)
    ensure(host.base.probe(owner,leaf,"NATIVE_BEFORE_EXPLICIT_PREVIEW",subject)==before,
           "Preparation moved native points or changed keys")
    initial=native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_BEFORE")
    preview=follow(rpc,leaf,"ACTUAL_MATCHED_MATERIAL_MODERATE_TRIAL",ready["next_actions"]["preview"])
    ensure(preview["status"]=="previewed",preview)
    active=host.base.probe(owner,leaf,"ACTUAL_ACTIVE_DRAFT",subject)
    ref=preview["preview_ref"]
    solved=native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_PREVIEW")
    measured=score(leaf,sources,initial,solved)
    view=invoke(rpc,leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",
                {"op":"view_preview","session_id":session,"preview_ref":ref,"view_set":"decision"})
    originals=verify_review_images(leaf,view,ref)
    review=invoke(rpc,leaf,"ACTUAL_REVIEW_CONTACT_ORIENTATION_AND_PROTECTION",
                  {"op":"review","session_id":session,"preview_ref":ref})
    qualified=(review["checks"]["status"]=="pass" and
               review["checks"]["contact_and_face_orientation"]["status"]=="pass" and
               measured["folds"]["status"]=="passed" and measured["axial_gain_exceeds_repeatability"])
    if trial=="save" and qualified:
        with np.load(initial,allow_pickle=False) as a,np.load(solved,allow_pickle=False) as b:
            np.savez_compressed(leaf/"ACTUAL_NATIVE_PAIR.npz",faces=a["faces"],zero_mm=a["world_mm"],world_mm=b["world_mm"])
        disposition=actual_save(rpc,leaf,session,owner,subject,before,active,preview,view["reviewed_draft"])
    else:
        disposition=actual_revert(rpc,leaf,session,owner,subject,before,active,preview,view["reviewed_draft"])
    return {"score_gate_passed":qualified,"matched":matcher(selected),"ordinary_prepare":pin(leaf/"AUTHENTIC_REGISTERED_POINT_PREPARATION.json"),
            "actual_view":pin(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json"),"images":originals,"score":measured,
            "protected":pin(leaf/"ACTUAL_REVIEW_CONTACT_ORIENTATION_AND_PROTECTION.json"),**disposition}
