"""Check chosen observations against live native sources and protected previews."""
import json

import numpy as np

from prepare085 import BOOK,EXACT,ROOT,ensure,host,pin,put,read
from check085 import invoke,select_exact
from check082 import load_originals
from candidate081 import fail,held_wind,preview_finish,prepare_args
from check084 import pick
from score078 import artec_data


def observation(body):
    value=body["observation_to_trial"]
    ensure(value["writes"]==0 and not value["geometry_edit_authorized"],value)
    return value


def candidates(body):
    return [row for row in observation(body)["candidates"] if "next_request" in row]


def declined(body,reason=None):
    info=observation(body)
    ensure(info["state"]=="observe_or_retain" and not candidates(body),info)
    if reason is not None:
        ensure(reason in str(info),info)
    return info


def request(row, strength="moderate"):
    action=row["next_request"]
    ensure(action["tool"]=="human_eye_local_refine" and strength in action["choose_strength"],action)
    args=action["arguments"]
    ensure(set(args)=={"op","session_id","observation_ref"} and args["op"]=="prepare_reference_trial",args)
    return {**args,"strength":strength}


def historical_alternate(leaf):
    receipts=ROOT.parent/"M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084"/"consumer/formal_001/artec_A/service_wire/21244"
    original=receipts/"IN.jsonl"
    with original.open(encoding="utf-8-sig") as stream:
        frame=next(row for line in stream if (row:=json.loads(line)).get("id")==8)
    args=frame["params"]["arguments"]
    ensure(args["target"]["pixel"]==[1012.5,570.] and args["reference"]["pixel"]==[1012.5000233298265,570.000007564934],args)
    put(leaf/"ACTUAL_084_DISTINCT_UNMODIFIED_SELECTION.json",{"wire":pin(original),"request_id":8,"arguments":args})
    return args


def denied_without_choice(rpc,leaf,tag,body,template):
    ensure(not candidates(body),body)
    args={**template,"observation_ref":"observation-trial:"+"0"*32}
    return fail(rpc,leaf,tag,args,"guided_reference_observation_unknown_or_expired")


def covered_alternate(rpc,leaf,owner,subject,sources,first,positive,short,explicit):
    camera=np.asarray(sources["current"]["views"]["front"]["world_camera"],dtype=float)
    point=next(row for row in first["target"]["witnesses"] if row["triangle"]==positive["target_triangle"]
               and row["pixel"]==positive["selection"]["target"]["pixel"])
    occluder=(np.asarray(point["world"],dtype=float)+.005*camera[:3,2]).tolist()
    host.base.gui_qa(owner,"ACTUAL_SELECTED_POINT_OCCLUDER",f"""import bpy
bpy.ops.mesh.primitive_cube_add(size=.00028,location={occluder!r})
obj=bpy.context.object
obj.name='M6 085 scoped target occlusion'
bpy.context.view_layer.update()
print(obj.name,list(obj.location),list(obj.dimensions))
""",leaf)
    try:
        stale=fail(rpc,leaf,"REJECT_SHORT_REF_AFTER_ACTUAL_FOREGROUND",short,"guided_reference_observation_scene_changed")
        check=invoke(rpc,leaf,"LIVE_READ_WITH_ACTUAL_FOREGROUND",explicit)
        ensure(check["target"]["reason"]=="other_object_is_first_in_view" and check["transfer"]=="unknown",check)
        declined(check,"other_object_is_first_in_view")
    finally:
        host.base.gui_qa(owner,"REMOVE_ONLY_OWN_FOREGROUND","""import bpy
bpy.data.objects.remove(bpy.data.objects['M6 085 scoped target occlusion'],do_unlink=True)
bpy.context.view_layer.update()
print('removed only scoped cube')
""",leaf)
    return stale


def moved_source(rpc,leaf,owner,subject,short,explicit,before):
    host.base.gui_qa(owner,"ACTUAL_PRIVATE_SCENE_TRANSFORM",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
bpy.app.driver_namespace['he085_prior_location']=obj.location.copy()
obj.location.z+=.0003
bpy.context.view_layer.update()
print('actual moved native transform',list(obj.location))
""",leaf)
    try:
        blocked=fail(rpc,leaf,"REFUSED_OLD_CHOICE_ON_ACTUALLY_TRANSFORMED_MESH",short,
                     "guided_reference_observation_scene_changed")
        fail(rpc,leaf,"OLD_GALLERY_PHOTO_REFUSED_ON_TRANSFORMED_MESH",explicit,
             "guided_reference_original_image_expired_after_geometry_change")
        host.base.gui_qa(owner,"READ_TRANSFORM_AFTER_REFUSALS",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
previous=bpy.app.driver_namespace['he085_prior_location']
assert abs((obj.location-previous).z-.0003)<1e-6
print(list(obj.location))
""",leaf)
    finally:
        host.base.gui_qa(owner,"RESTORE_EXACT_NATIVE_PRIVATE_TRANSFORM",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
obj.location=bpy.app.driver_namespace.pop('he085_prior_location')
bpy.context.view_layer.update()
print(list(obj.location))
""",leaf)
    ensure(host.base.probe(owner,leaf,"RETURNED_EXACT_AFTER_ACTUAL_STALE_CONTROLS",subject)==before,
           "Stale controls changed the source")
    return blocked


def physical_protection(rpc,leaf,target_old):
    selected={**target_old,"target":{**target_old["target"],"pixel":[420,470]}}
    readback=invoke(rpc,leaf,"ACTUAL_OLD_PROTECTED_SOURCE_POINT",selected)
    actual=readback["target"]["triangle"]
    _,_,_,_,faces,allowed,_,hard,_=artec_data()
    roots=faces[actual]
    ensure(actual==120923 and not allowed[roots].any() and any(mask[roots].all() for mask in hard.values()),readback)
    no=declined(readback,"selected_target_is_protected_or_outside_original_license")
    put(leaf/"ACTUAL_PROTECTED_FACE_INDEPENDENT_DOMAIN.json",
        {"triangle":actual,"verts":roots.tolist(),"membership":{name:mask[roots].tolist() for name,mask in hard.items()}})
    return no


def authored_negative(rpc,leaf,session,sources,owner,subject,before,lane):
    load_originals(rpc,leaf,session,sources,("front",))
    args=pick(session,sources,[1002.5,570.],[1002.5,570.],"cheekward_slope")
    next_read=invoke(rpc,leaf,"READ_VALID_AUTHORED_SOURCE_NOT_A_CENTER_TARGET",args)
    evidence=next_read["cheekward_center"]
    ensure(evidence["center_to_history_mm"]==0. and evidence["paired_stations"]==8 and
           (evidence["far_to_history_mm"]>.19 if lane=="far_only" else evidence["far_to_history_mm"]==0.) and
           next_read["writes"]==0,evidence)
    no=declined(next_read,"cheekward_center_within_repeatability")
    rejected=fail(rpc,leaf,"ACTUAL_EXPLICIT_NO_TRIAL_FOR_NORMAL_CENTER",
                prepare_args({k:v for k,v in args.items() if k!="measurement_detail"}),
                "cheekward_center_within_repeatability")
    ensure(host.base.probe(owner,leaf,"AFTER_NO_CENTER_TRIAL",subject)==before,"Normal source changed")
    return {"measured":evidence,"no_short_observation":no,"no_explicit_preparation":rejected}


def exercise(rpc,leaf,session,owner,subject,before,sources,lane):
    if lane=="wind":
        result=held_wind(rpc,leaf,session,sources)
        declined(result["two_regions"],"ordered_native_surface_differs_no_material_map")
        declined(result["point_review"])
        return result
    if lane in ("far_only","normal"):
        return authored_negative(rpc,leaf,session,sources,owner,subject,before,lane)
    archive=read(EXACT)
    first,second=select_exact(rpc,leaf,session)
    primary=next(row for row in candidates(first)
                 if row["selection"]=={k:archive["same_explicit_trial_argument"][k]
                                       for k in ("target","reference","feature","preserve")})
    short=request(primary)
    ensure(primary["target_triangle"]==primary["reference_triangle"]==73271 and
           abs(primary["gap_mm"]-read(BOOK)["engineering_only"]["wire_difference_mm"])<.00001 and
           primary["same_center_to_history_outward_mm"]>.88,primary)
    second_no=declined(second)
    alternate_args=historical_alternate(leaf)
    alternate=invoke(rpc,leaf,"SECOND_VERIFIED_BUT_DISTINCT_MATERIAL_CHOICE",alternate_args)
    switched=next(row for row in candidates(alternate) if row["target_triangle"]==73358 and row["reference_triangle"]==73358)
    alternate_short=request(switched)
    ensure(short["observation_ref"]!=alternate_short["observation_ref"],alternate)
    ensure(host.base.probe(owner,leaf,"UNCHANGED_CURRENT_AFTER_TWO_BOXES_AND_ALTERNATE",subject)==before,
           "Observation changed skin or shape keys")
    if lane=="preservation":
        ready=invoke(rpc,leaf,"ACTUAL_EXPLICITLY_RESELECTED_73358_PREPARATION",alternate_short)
        ensure(ready["status"]=="prepared" and ready["selected_observation_ref"]==alternate_short["observation_ref"] and
               ready["selection"]["target"]["triangle"]==73358 and ready["writes"]==0 and
               ready["trial_attempts_remaining"]==1 and not any((leaf/"delivery").glob("*.blend")),ready)
        ensure(host.base.probe(owner,leaf,"NO_DRAFT_AFTER_SECOND_SELECTION_PREP",subject)==before,
               "An explicitly selected preflight silently created a draft")
        return {"distinct_candidate_73271":primary,"distinct_candidate_73358":switched,"prepared_second_without_trial":ready}
    controls={}
    controls["missing_strength"]=fail(rpc,leaf,"NO_DEFAULT_STRENGTH",{k:v for k,v in short.items() if k!="strength"},
                                      "requires_explicit_authorized_strength")
    controls["offered_strength_only"]=fail(rpc,leaf,"UNAUTHORIZED_STRENGTH",{**short,"strength":"light"},
                                           "requires_explicit_authorized_strength")
    controls["conflicting_args"]=fail(rpc,leaf,"NO_MIXED_SHORT_AND_INLINE_SELECTION",{**short,"target":alternate_args["target"]},
                                      "observation_use_only_one_selected_reference")
    controls["cross_session"]=fail(rpc,leaf,"UNRELATED_SESSION_CANNOT_REUSE_SELECTION",{**short,"session_id":"isolated-other-session"},"session")
    controls["unknown"]=denied_without_choice(rpc,leaf,"UNKNOWN_TOKEN_DOES_NOT_SELECT_LAST_CANDIDATE",second,short)
    controls["occluded"]=covered_alternate(rpc,leaf,owner,subject,sources,first,primary,short,archive["requests"]["10"])
    controls["source_changed"]=moved_source(rpc,leaf,owner,subject,short,archive["requests"]["10"],before)
    controls["protected"]=physical_protection(rpc,leaf,archive["requests"]["10"])
    ensure(host.base.probe(owner,leaf,"ACTUAL_READ_NEGATIVES_PRESERVED_PRISTINE",subject)==before,
           "Denied control changed pristine state")
    ready=invoke(rpc,leaf,"EXPLICIT_SELECTED_OBSERVATION_SHORT_PREPARATION",short)
    actual=archive["same_explicit_trial_argument"]
    ensure(ready["status"]=="prepared" and ready["selected_observation_ref"]==short["observation_ref"] and
           ready["selection"]["strength"]==short["strength"] and ready["selection"]["preserve"]==actual["preserve"] and
           ready["writes"]==ready["moved_vertex_count"]==0 and ready["trial_attempts_remaining"]==1 and
           all(ready["selection"][role]["triangle"]==73271 and ready["selection"][role]["pixel"]==actual[role]["pixel"]
               for role in ("target","reference")),ready)
    outcome=preview_finish(rpc,leaf,session,owner,subject,before,actual,ready,False)
    return {"primary":primary,"no_opposite_healthy_candidate":second_no,
            "latest_distinct_nondefault_choice":switched,"selected_original_first":short,"controls":controls,**outcome}
