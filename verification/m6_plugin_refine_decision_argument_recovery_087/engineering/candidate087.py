"""Recover a real confirmed retain request without applying it until asked."""
import json

from pathlib import Path

from prepare087 import BOOK,ROOT,SEEDS,ensure,host,pin,put,read
from check079 import invoke
from check082 import load_originals
from candidate081 import prepare
from candidate086 import a_real_preview,actual_revert,actual_save
from candidate086 import private_blend_files,wind as stock_wind


def main_view(rpc,leaf,session,preview,seed):
    current=preview["preview_ref"]
    value=invoke(rpc,leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",{"op":"view_preview","session_id":session,
                 "preview_ref":current,"view_set":"decision"})
    envelope=read(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")
    compact=value["reviewed_draft"]
    face=preview["surface_estimate"]["same_side_history"]
    ensure(value["status"]=="preview_view" and envelope["image_count"]==8 and compact["preview_ref"]==current,value)
    ensure({row["role"]:row["sha256"] for row in compact["pictures"]}==seed["old_4png_hashes"],compact)
    photos={row["role"]:pin(row["path"]) for row in value["originals_delivery"]["files"]}
    ensure(set(seed["old_4png_hashes"])|{"target_angle_preview"}==photos.keys() and
           all(photos[role]["sha256"]==digest for role,digest in seed["old_4png_hashes"].items()),photos)
    ensure(compact["measured_effect"]["historic_point_remaining"]["native_triangle"]==seed["native_selection"]["target"]["triangle"],compact)
    return compact,photos


def runtime_request(seed,compact,session):
    chosen=compact["choices"]["retain_and_verify"]
    normal=chosen["arguments"]
    dynamic={"preview_ref":normal["preview_ref"],"decision_ref":normal["decision_ref"],"session_id":session}
    broken={**seed["old_error"],**dynamic}
    ensure(normal=={**seed["old_good"],**dynamic} and normal=={k:v for k,v in broken.items() if k!="delivery"},broken)
    return broken,chosen


def zero_execution(receipt):
    ensure(receipt["status"]=="error" and receipt.get("executed") is False and
           receipt.get("automatic_retry") is False and not receipt.get("host_mutation_started",False) and
           not receipt.get("connector_state_write_attempted",False),receipt)


def check_error(rpc,leaf,broken,issued,arm):
    rejected=invoke(rpc,leaf,"EXACT_OLD_WRONG_RETAIN",broken,expect_error=True)
    zero_execution(rejected)
    ensure(rejected["error"]=="local_refine_reviewed_decision_requires_explicit_current_choice",rejected)
    if arm=="A":
        ensure("decision_argument_recovery" not in rejected and not rejected.get("next_actions"),rejected)
        return rejected,issued
    guidance=rejected["decision_argument_recovery"]
    ensure(guidance["status"]=="same_draft_request_available" and guidance["next_request"]==issued and
           guidance["native_read_requests"]==1 and rejected["writes"]==0,rejected)
    ensure(guidance["unexpected_field"]=="delivery" and guidance["preserved_choice"]=="retain" and
           guidance["reason"]=="delivery_is_only_for_commit" and guidance["native_read_wall_ns"]>0,rejected)
    return rejected,guidance["next_request"]



def slot_state(owner,leaf,tag):
    output=host.base.gui_qa(owner,tag,"""import bpy,json
state=bpy.app.driver_namespace["_human_eye_local_refine_v1"]
scope=state["scope"]
record={"used":scope.get("bounded_trial_attempts"),"active":scope["active"],"scope":scope["ref"],
        "native_commits":list(state["commits"])}
print("QA087="+json.dumps(record,sort_keys=True))
""",leaf)
    return json.loads(next(line[6:] for line in output.splitlines() if line.startswith("QA087=")))


def outputs(leaf):
    return [pin(path) for path in sorted((leaf/"delivery").rglob("*")) if path.is_file()]


def denied(rpc,leaf,tag,args,reason,reads=0):
    snap=outputs(leaf)
    body=invoke(rpc,leaf,tag,args,expect_error=True)
    zero_execution(body)
    recovery=body["decision_argument_recovery"]
    ensure(body["writes"]==0 and recovery["status"]=="unavailable" and recovery["reason"]==reason and
           recovery["native_read_requests"]==reads and "next_request" not in recovery and not body.get("next_actions") and
           outputs(leaf)==snap,body)
    return body


def refused_inputs(rpc,leaf,broken,other,photos):
    controls={}
    cases=(
        ("NO EXPLICIT CHOICE",{k:v for k,v in broken.items() if k!="decision"},"explicit_retain_or_revert_required"),
        ("REVERT WITH SAVE FIELD",{**broken,"decision":"revert"},"save_delivery_field_conflicts_with_revert"),
        ("WRONG SESSION",{**broken,"session_id":"other-independent-scope"},"decision_requires_its_original_session"),
        ("WRONG DELIVERY",{**broken,"delivery":"unexpected-value"},"use_only_the_arguments_of_the_selected_operation"),
        ("OTHER EXTRA FIELD",{**broken,"measurement_detail":"points"},"use_only_the_arguments_of_the_selected_operation"),
        ("NONSTRING DECISION REFERENCE",{**broken,"decision_ref":5},"exact_current_draft_and_decision_references_required"),
    )
    for label,request,reason in cases:
        controls[label]=denied(rpc,leaf,label.replace(" ","_"),request,reason)
    if other is not None:
        receipt=read(other)
        real=receipt["value"]["reviewed_draft"]["choices"]["retain_and_verify"]["arguments"]
        ensure(real["preview_ref"]!=broken["preview_ref"] and real["decision_ref"]!=broken["decision_ref"],real)
        mixed={**broken,"decision_ref":real["decision_ref"]}
        differing={**broken,"preview_ref":real["preview_ref"]}
        controls["REAL OTHER DRAFT REFERENCE"]=denied(rpc,leaf,"REAL_MIXED_DRAFT_DECISION_REF",mixed,
                   "reviewed_draft_changed_or_not_published")
        controls["REAL OTHER PREVIEW REFERENCE"]=denied(rpc,leaf,"REAL_MIXED_DRAFT_PREVIEW_REF",differing,
                   "reviewed_draft_changed_or_not_published")
        put(leaf/"ACTUAL_OTHER_DRAFT.json",{"own_wrong_request":broken,"read_real_other_view":pin(other),
                                             "separate_issued_action":real})
    original=Path(photos["portrait_before"]["path"])
    hidden=original.with_name(original.name+".087-visibility-control")
    ensure(original.resolve().is_relative_to((leaf/"delivery").resolve()) and not hidden.exists(),original)
    original.rename(hidden)
    try:
        controls["MISSING ACTUAL REQUIRED PNG"]=denied(rpc,leaf,"REAL_MISSING_PORTRAIT_BEFORE",broken,
                    "required_review_originals_missing_or_changed")
    finally:
        hidden.rename(original)
    ensure(pin(original)==photos["portrait_before"],original)
    return controls


def changed_disk(rpc,leaf,broken):
    working=Path(read(leaf/"ARMED_EFFECTIVE.json")["local_refine"]["input_blend"])
    ensure(working.resolve().is_relative_to((leaf/"native").resolve()),working)
    original=pin(working)
    with working.open("ab") as stream:
        stream.write(b"\x01")
    changed=pin(working)
    try:
        result=denied(rpc,leaf,"ACTUAL_PINNED_INPUT_BYTES_CHANGED",broken,"live_scene_or_reviewed_appearance_unverified",1)
    finally:
        with working.open("r+b") as stream:
            stream.truncate(original["bytes"])
    ensure(pin(working)==original,working)
    put(leaf/"ACTUAL_OWNED_INPUT_DIGEST_CONTROL.json",{"before":original,"changed":changed,"restored":pin(working)})
    return result


def changed_scene(rpc,leaf,owner,subject,active,broken):
    host.base.gui_qa(owner,"ACTUAL_EXTERNAL_MOVE_AFTER_SAME_DRAFT_VIEW",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
bpy.app.driver_namespace['he087_private_previous_location']=obj.location.copy()
obj.location.z+=.0003
bpy.context.view_layer.update()
print(list(obj.location))
""",leaf)
    try:
        refused=denied(rpc,leaf,"ACTUAL_NO_RECOVERY_AFTER_GEOMETRY_CHANGED",broken,
                       "live_scene_or_reviewed_appearance_unverified",1)
        host.base.gui_qa(owner,"ACTUAL_OUTSIDE_MOVE_PRESERVED",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
old=bpy.app.driver_namespace['he087_private_previous_location']
assert abs((obj.location-old).z-.0003)<1e-6
print(list(obj.location))
""",leaf)
    finally:
        host.base.gui_qa(owner,"RESTORE_EXACT_QA_SCENE_MOVE_WITHOUT_REUSING_STALE_DRAFT",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
obj.location=bpy.app.driver_namespace.pop('he087_private_previous_location')
bpy.context.view_layer.update()
print(list(obj.location))
""",leaf)
    ensure(host.base.probe(owner,leaf,"DIRTY_DRAFT_NOT_MOVED_OR_SAVED_BY_REJECTION",subject)==active,refused)
    return refused


def exercise(rpc,leaf,session,owner,subject,before,sources,arm,lane,other):
    if lane=="wind":
        result=stock_wind(rpc,leaf,session,sources)
        wrong={**read(SEEDS)["73271"]["old_error"],"session_id":session}
        result["read_only_recovery_refused"]=denied(rpc,leaf,"WIND_READONLY_WRONG_SAVE",wrong,
                    "reviewed_decision_not_available_in_this_scope")
        return result
    number=lane if lane in {"73271","73260"} else "73271"
    seed=read(SEEDS)[number]
    load_originals(rpc,leaf,session,sources,("front",))
    ready=prepare(rpc,leaf,"ACTUAL_FROZEN_PREPARATION",seed["explicit_prepare"])
    ensure(all(ready["selection"][role]==seed["native_selection"][role] for role in ("target","reference")),ready)
    preview,score,active=a_real_preview(rpc,leaf,owner,subject,before,ready)
    compact,photos=main_view(rpc,leaf,session,preview,seed)
    broken,issued=runtime_request(seed,compact,session)
    attempts=slot_state(owner,leaf,"NATIVE_ATTEMPTS_ACTIVE_AND_COMMITS_BEFORE_ERROR")
    existing=outputs(leaf)
    ensure(attempts["used"]==1 and not attempts["native_commits"] and attempts["active"]==preview["preview_ref"],attempts)
    wrong,approved=check_error(rpc,leaf,broken,issued,arm)
    unchanged=host.base.probe(owner,leaf,"NATIVE_AFTER_ACTUAL_ERROR_SAME_DRAFT",subject)
    after=slot_state(owner,leaf,"NATIVE_ATTEMPTS_ACTIVE_AND_COMMITS_AFTER_ERROR")
    ensure(unchanged==active and outputs(leaf)==existing and after==attempts,"Wrong request touched native draft or disk")
    stable={"active_geometry_unchanged":True,"actual_pictures":photos,"delivery_manifest":existing,
            "attempts_and_operation_identity":after,"exact_reissue":approved,
            "no_image_blocks":read(leaf/"EXACT_OLD_WRONG_RETAIN.json")["image_count"]==0}
    put(leaf/"UNMODIFIED_DRAFT_AND_ORIGINALS.json",stable)
    initial={"trial":preview["preview_ref"],"score":score,"reviewed_draft":compact,
            "no_write_wrong_retain":wrong,"seed":seed,"pictures":photos,"preserved":stable}
    if lane=="external":
        return {**initial,"real_scene_changed":changed_scene(rpc,leaf,owner,subject,active,broken),"live_native":active}
    if lane=="safety":
        controls=refused_inputs(rpc,leaf,broken,other,photos)
        controls["REAL DISK SOURCE STALE"]=changed_disk(rpc,leaf,broken)
        ensure(host.base.probe(owner,leaf,"AFTER_ARGUMENT_AND_PHOTO_NEGATIVES",subject)==active and
               slot_state(owner,leaf,"NATIVE_AFTER_NEGATIVE_CONTROLS_BEFORE_ACTUAL_REVERT")==attempts,
               "Refusals changed the current shape or quota")
        reverted=actual_revert(rpc,leaf,session,owner,subject,before,active,preview,compact)
        old=denied(rpc,leaf,"MALFORMED_RETAIN_ON_ACTUALLY_REVERTED_DRAFT",broken,"reviewed_draft_changed_or_not_published")
        return {**initial,"negative_controls":controls,"actual_rollback":reverted,"stale_after_rollback":old}
    compact={**compact,"choices":{**compact["choices"],"retain_and_verify":approved}}
    saved=actual_save(rpc,leaf,session,owner,subject,before,active,preview,compact)
    if arm=="B":
        saved["already_saved_malformed_request"]=denied(rpc,leaf,"OLD_SAVE_TICKET_AFTER_ACTUAL_VERIFIED_WRITE",broken,
            "reviewed_draft_changed_or_not_published")
    return {**initial,**saved}
