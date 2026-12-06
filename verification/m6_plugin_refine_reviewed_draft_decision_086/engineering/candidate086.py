"""Run selected/reverted exact drafts and a private on-disk fault through real stdio."""
from pathlib import Path
from threading import Event, Thread
from time import perf_counter_ns
import traceback

import numpy as np

from prepare086 import BOOK,EXACT,ensure,host,pin,put,read
from check086 import seed
from check079 import invoke,follow
from candidate081 import held_wind,native_arrays,score_trial
from fixture066 import worker


def private_blend_files(leaf):
    return [pin(path) for path in sorted((leaf/"delivery").glob("*.blend"))]


def a_real_preview(rpc,leaf,owner,subject,before,ready):
    native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_BEFORE")
    ensure(host.base.probe(owner,leaf,"PREPARATION_ZERO_CHANGES",subject)==before,ready["status"])
    action=ready["next_actions"]["preview"]
    preview=follow(rpc,leaf,"TRIAL_VIA_EXACT_RETURNED_ACTION",action)
    ensure(preview["status"]=="previewed" and preview["surface_estimate"]["same_side_history"]
           ["guided_reference_relation_ref"]==action["arguments"]["relation_ref"],preview)
    score=score_trial(leaf,owner,subject)
    active=host.base.probe(owner,leaf,"ACTUAL_ACTIVE_DRAFT",subject)
    ensure(active["keys"]!=before["keys"] and active["evaluated"]!=before["evaluated"],active)
    return preview,score,active


def ensure_rejection(rpc,leaf,tag,argument):
    prior=private_blend_files(leaf)
    denied=invoke(rpc,leaf,tag,argument,expect_error=None)
    ensure(denied["status"] in ("error","rejected","unknown") and private_blend_files(leaf)==prior and
           not denied.get("host_mutation_started",False) and not denied.get("saved",False),denied)
    return denied


def exact_view(rpc,leaf,session,preview):
    ref=preview["preview_ref"]
    view=invoke(rpc,leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",{"op":"view_preview","session_id":session,
                "preview_ref":ref,"view_set":"decision"})
    body=read(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")
    ensure(view["status"]=="preview_view" and view["preview_ref"]==ref and body["image_count"]==8,view)
    by_role={row["role"]:row["sha256"] for row in view["images"]}
    links={row["role"]:pin(row["path"]) for row in view["originals_delivery"]["files"]}
    required=set(read(BOOK)["requested_picture_roles"])
    ensure(set(links)==required|{"target_angle_preview"} and len(set(by_role.values()))==6 and
           all(row["sha256"]==by_role[role] for role,row in links.items()),(links,by_role))
    detail=view["reviewed_draft"]
    history=detail["measured_effect"]["historic_point_remaining"]
    ensure(history["status"]=="measured" and history["native_triangle"]==73271 and
           abs(history["before_mm"]-.8868873)<.0001 and abs(history["remaining_mm"]-.6184450)<.0001,history)
    expected={"retain_and_verify":"retain","revert_and_verify":"revert"}
    for role,decision in expected.items():
        selected=detail["choices"][role]
        operation=selected["arguments"]
        ensure(selected["tool"]=="human_eye_local_refine" and operation["op"]=="decide_preview" and
               operation["session_id"]==session and operation["preview_ref"]==ref and
               operation["decision"]==decision and "decision_ref" in operation,selected)
    ensure(detail["choices"]["retain_and_verify"]["arguments"]["decision_ref"]==
           detail["choices"]["revert_and_verify"]["arguments"]["decision_ref"],detail)
    put(leaf/"REVIEWED_DRAFT_FIVE_ACTUAL_FILES.json",{"exact_view":pin(leaf/"SAME_DRAFT_NEUTRAL_ORIGINALS.json"),
        "files":links,"wire_roles":by_role})
    return view,detail,links


def actual_external_transform(rpc,leaf,owner,subject,choice,active):
    host.base.gui_qa(owner,"ACTUAL_EXTERNAL_TRANSFORM_AFTER_VIEW",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
bpy.app.driver_namespace['he086_private_previous_location']=obj.location.copy()
obj.location.z+=.0003
bpy.context.view_layer.update()
print(list(obj.location))
""",leaf)
    try:
        denied=ensure_rejection(rpc,leaf,"ACTUAL_DECISION_REFUSED_WITH_EXTERNAL_CHANGE",choice["arguments"])
        ensure("external_edit" in str(denied) or "visual_state_changed" in str(denied),denied)
        host.base.gui_qa(owner,"READ_OUTSIDE_MOVE_AFTER_REFUSAL",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
old=bpy.app.driver_namespace['he086_private_previous_location']
assert abs((obj.location-old).z-.0003)<1e-6
print(list(obj.location))
""",leaf)
    finally:
        host.base.gui_qa(owner,"RESTORE_PRIVATE_EXTERNAL_TRANSFORM",f"""import bpy
obj=bpy.context.scene.objects[{subject!r}]
obj.location=bpy.app.driver_namespace.pop('he086_private_previous_location')
bpy.context.view_layer.update()
print(list(obj.location))
""",leaf)
    ensure(host.base.probe(owner,leaf,"ACTIVE_KEYS_UNCHANGED_AFTER_EXTERNAL_CASE",subject)==active,
           "Ordinary rejection altered the active layer")
    return denied


def actual_save(rpc,leaf,session,owner,subject,before,active,preview,detail):
    action=detail["choices"]["retain_and_verify"]
    original=follow(rpc,leaf,"ACTUAL_RETAIN_AND_VERIFY",action)
    ensure(original["status"]=="verified" and original["operation_id"]==detail["operation_id"] and
           original["decision_stages"]["native_host_requests"]==1,original)
    saved=original["save_receipt"]
    output=Path(saved["path"])
    frozen=pin(output)
    snapshot=private_blend_files(leaf)
    modtime=output.stat().st_mtime_ns
    first_receipt=pin(leaf/"ACTUAL_RETAIN_AND_VERIFY.json")
    # Deliberately discard the caller-layer response and use the same request
    # for recovery. The underlying wire was intentionally not tampered with.
    del original
    restored=follow(rpc,leaf,"IDENTICAL_OPERATION_AFTER_LOST_REPLY",action)
    ensure(restored["status"]=="verified" and restored["operation_id"]==detail["operation_id"] and
           restored["decision_stages"]["native_host_requests"]==0 and restored["verification_cache_hit"] and
           private_blend_files(leaf)==snapshot and output.stat().st_mtime_ns==modtime and pin(output)==frozen,restored)
    recovered=invoke(rpc,leaf,"LEGACY_VERIFY_BY_SAME_OPERATION_ID",{"op":"verify_delivery","session_id":session,
                      "operation_id":detail["operation_id"]})
    ensure(recovered["status"]=="verified" and recovered["verification_cache_hit"] and
           not recovered["save_reapplied"] and recovered["save_receipt"]["saved_sha256"]==frozen["sha256"],recovered)
    process=recovered["verification"]["process"]
    verify=recovered["verification"]["readback"]
    ensure(process["process_reaped"] and process["pid"]==verify["pid"]!=owner.pid and
           all(verify["checks"].values()) and verify["evaluated_geometry_sha256"]==preview["evaluated_geometry_sha256"],verify)
    cold,cold_process=worker(leaf/"native_evaluation",output,"capture",object_name=subject,editable_key=saved["layer"])
    ensure(cold["pid"] not in (owner.pid,process["pid"]) and cold["native_point_sha"]==active["evaluated"] and
           cold["keys"]["disabled_native_sha"]==before["evaluated"] and cold["keys"]["toggle_restored_exact"],cold)
    return {"delivery":frozen,"original_compound":first_receipt,"single_file_after_replay":snapshot,
            "lost_reply_simulation":"Client ignored first actual reply. Same operation was sent again without a new draft or write.",
            "ordinary_replay":restored,"ordinary_followup":recovered,"independent_native":cold,
            "independent_native_process":cold_process,"live_native":active}


def actual_revert(rpc,leaf,session,owner,subject,before,active,preview,detail):
    action=detail["choices"]["revert_and_verify"]
    wrong={**action["arguments"],"preview_ref":"local-refine-preview:"+"1"*32}
    bad=ensure_rejection(rpc,leaf,"DECISION_REFERENCE_CANNOT_REVERT_OTHER_DRAFT",wrong)
    ensure(host.base.probe(owner,leaf,"ACTUAL_WRONG_REF_PRESERVED_DRAFT",subject)==active,bad)
    rolled=follow(rpc,leaf,"ACTUAL_REVERT_AND_VERIFY",action)
    state=rolled["current_state"]
    ensure(rolled["status"]=="reverted" and rolled["base_evaluated_geometry_exact"] and
           state["exact"] and state["trial_attempts_used"]==1 and not private_blend_files(leaf),rolled)
    duplicate=ensure_rejection(rpc,leaf,"DISCARDED_DRAFT_REFERENCE_CANNOT_BE_USED_AGAIN",action["arguments"])
    restored=native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_RESTORED")
    with np.load(restored,allow_pickle=False) as actual, np.load(leaf/"ACTUAL_NATIVE_BEFORE.npz",allow_pickle=False) as origin:
        ensure(all(np.array_equal(actual[key],origin[key]) for key in ("world_mm","faces")),rolled)
    ensure(host.base.probe(owner,leaf,"ACTUAL_SHAPE_KEY_AND_FACES_RESTORED",subject)==before,rolled)
    return {"revert":rolled,"wrong_preview":bad,"old_preview_refusal":duplicate,
            "exact_original_restored":True}


def actual_failed_reopen(rpc,leaf,detail,active):
    action=detail["choices"]["retain_and_verify"]
    op=detail["operation_id"]
    root=(leaf/"delivery").resolve(strict=True)
    output=root/("lift-"+op+".blend")
    stop,ready=Event(),Event()
    evidence={}
    quarantine=root/("preserved-original-"+op+".bin")

    def fault_after_commit():
        ready.set()
        try:
            while not stop.wait(.001):
                job=next((root/".delivery_verification").glob(op+"-*/REQUEST.json"),None)
                if job is None:
                    continue
                request=read(job)
                ensure(Path(request["path"]).resolve()==output and output.is_file() and
                       output.parent==quarantine.parent==root and not quarantine.exists(),request)
                tick=perf_counter_ns()
                original=pin(output)
                output.rename(quarantine)
                with quarantine.open("rb") as good, output.open("xb") as damaged:
                    damaged.write(good.read(128))
                evidence.update(at_ns=tick,request=pin(job),before=original,quarantined_original=pin(quarantine),
                                substituted_truncated_file=pin(output))
                return
        except Exception:
            evidence["error"]=traceback.format_exc()

    watcher=Thread(target=fault_after_commit,name="owned-086-reopen-fault",daemon=True)
    watcher.start()
    ensure(ready.wait(2.),"No isolated fault watcher")
    try:
        failed=follow(rpc,leaf,"ACTUAL_FAILED_INDEPENDENT_REOPEN",action,expect_error=None)
    finally:
        stop.set()
        watcher.join(3.)
        put(leaf/"ACTUAL_DISK_SUBSTITUTION_AFTER_OWNED_COMMIT.json",evidence)
    ensure(not watcher.is_alive() and "quarantined_original" in evidence and "error" not in evidence,evidence)
    ensure(failed["status"]=="verification_failed" and failed["save_receipt"]["saved_sha256"]==evidence["before"]["sha256"] and
           failed["disk_copy_published"] and not failed["verified"],failed)
    logs=list((root/".delivery_verification").glob(op+"-*/PROCESS.json"))
    ensure(len(logs)==1 and read(logs[0])["process_reaped"] and not read(logs[0])["forced"],logs)
    pin_before=pin(output)
    original_md=pin(output.with_suffix(".json"))
    duplicate=follow(rpc,leaf,"FAILED_REOPEN_SAME_OPERATION_NEVER_WRITES_AGAIN",action,expect_error=None)
    ensure(duplicate["status"]=="verification_failed" and duplicate["decision_stages"]["native_host_requests"]==0 and
           not duplicate["verified"] and pin(output)==pin_before and
           pin(output.with_suffix(".json"))==original_md and len(list((root/".delivery_verification").glob(op+"-*/PROCESS.json")))==1,
           duplicate)
    return {"actual_failed_independent_reopen":failed,"actual_child_result":pin(logs[0]),
            "same_operation_after_error":duplicate,"original_write_and_control_fault":evidence,"live_native":active}


def wind(rpc,leaf,session,sources):
    result=held_wind(rpc,leaf,session,sources)
    regional=result["two_regions"]
    ensure(regional["repair_direction"]["status"]=="unknown" and all(
           regional[role]["coverage"]["paired_same_material_location"]==0 for role in ("target","reference")),regional)
    shape=regional["shape_evidence"]
    ensure([row["source"] for row in shape["sections_in_source_order"]]==["current","historical"] and
           [row["section"]["covered"] for row in shape["sections_in_source_order"]]==[4,8] and
           shape["cross_draft_same_material"]["status"]=="unknown" and
           shape["cross_draft_same_material"]["repair_direction"] is None and
           not any(key in shape["cross_draft_same_material"] for key in ("point_evidence","trial")),shape)
    original_receipt=read(leaf/"WIND_REGIONAL_ORIGINALS.json")
    ensure([row["sha256"] for row in original_receipt["images"]]==
           [sources[role]["views"]["oblique"]["file"]["sha256"] for role in ("current","historical")],original_receipt)
    no=ensure_rejection(rpc,leaf,"READ_ONLY_WINDFILE_NO_DECISION_ACTION",{"op":"decide_preview","session_id":session,
        "preview_ref":"local-refine-preview:"+"0"*32,"decision_ref":"reviewed-draft:"+"0"*32,"decision":"retain"})
    return {**result,"read_only_explicit_decision_refused":no}


def exercise(rpc,leaf,session,owner,subject,before,sources,lane):
    if lane=="wind":
        return wind(rpc,leaf,session,sources)
    if lane=="save":
        region=invoke(rpc,leaf,"ARTEC_SAME_MATERIAL_DIRECTION_POSITIVE",read(EXACT)["requests"]["6"])
        shape=region["shape_evidence"]
        ensure(shape["cross_draft_same_material"]["status"]=="paired_samples_only" and
               any(row["paired_same_material_location"]>0
                   for row in shape["cross_draft_same_material"]["coverage"].values()) and
               any(row["transfer"]=="supported" and row["same_center_to_history_outward_mm"]>.021
                   for row in region["observation_to_trial"]["candidates"]),shape)
    _,ready=seed(rpc,leaf,session,sources)
    preview,score,active=a_real_preview(rpc,leaf,owner,subject,before,ready)
    if lane=="revert":
        for action in ("retain","revert"):
            ensure_rejection(rpc,leaf,"NO_"+action.upper()+"_BEFORE_REQUIRED_IMAGES",{"op":"decide_preview",
                "session_id":session,"preview_ref":preview["preview_ref"],"decision_ref":"reviewed-draft:"+"0"*64,
                "decision":action})
        ensure(host.base.probe(owner,leaf,"MISSING_VIEW_DRAFT_UNCHANGED",subject)==active,
               "Draft changed before image receipt")
    photo,detail,links=exact_view(rpc,leaf,session,preview)
    if lane=="save":
        ending=actual_save(rpc,leaf,session,owner,subject,before,active,preview,detail)
    elif lane=="external":
        choice=detail["choices"]["revert_and_verify"]
        external=actual_external_transform(rpc,leaf,owner,subject,choice,active)
        still=ensure_rejection(rpc,leaf,"POST_RESTORE_OLD_DECISION_REMAINS_STALE",choice["arguments"])
        ensure(host.base.probe(owner,leaf,"STILL_PRESERVED_ACTIVE_LAYER",subject)==active,
               "Old decision disturbed active native geometry")
        ending={"external_rejected":external,"post_restore_stale_rejected":still,"live_native":active}
    elif lane=="revert":
        original=Path(links["portrait_before"]["path"])
        recovery=original.with_name(original.name+".086-controlled-hidden")
        ensure(original.resolve().is_relative_to((leaf/"delivery").resolve()) and not recovery.exists(),original)
        original.rename(recovery)
        try:
            ensure_rejection(rpc,leaf,"ACTUAL_FULL_FACE_ORIGINAL_MISSING_AFTER_VIEW",detail["choices"]["retain_and_verify"]["arguments"])
            ensure(host.base.probe(owner,leaf,"MISSING_ONDISK_PORTRAIT_DRAFT_UNCHANGED",subject)==active,
                   "A missing local view file allowed a write")
        finally:
            recovery.rename(original)
        ending=actual_revert(rpc,leaf,session,owner,subject,before,active,preview,detail)
    else:
        ending=actual_failed_reopen(rpc,leaf,detail,active)
    ensure(all(pin(link["path"])==link for link in links.values()),"Decision made ordinary photo files unavailable")
    return {"preparation":ready,"preview":preview["preview_ref"],"score":score,
            "reviewed_draft":detail,"same_draft_originals":photo["originals_delivery"],**ending}
