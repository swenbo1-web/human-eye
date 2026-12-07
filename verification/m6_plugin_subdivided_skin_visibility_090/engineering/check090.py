"""Ordinary paired trial and exact no-motion checks for 090 private cases."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns
import traceback

import numpy as np

from prepare090 import A_PRODUCT, PAIRS, PROGRAM, ROOT, ensure, exact, pin, put, read
import ordinary089 as prior090
from check079 import follow, invoke
from candidate081 import native_arrays
from candidate086 import actual_revert, actual_save
from candidate088 import verify_review_images
from trial089 import exact_point, matcher, score

host=prior090.host
TOOL="human_eye_local_refine"


def configure(leaf,owner,source,runtime,entry):
    prior090.ROOT=ROOT
    return prior090.configure(leaf,owner,source,runtime,entry["gallery"],entry["case"],"B",
        entry.get("history_solver"),entry.get("continuity_from_builder",False),entry.get("observation"))


def snapshot_motion(initial,current,original_count=None):
    with np.load(initial,allow_pickle=False) as a,np.load(current,allow_pickle=False) as b:
        ensure(np.array_equal(a["faces"],b["faces"]),"Real motion changed native topology")
        transformed=np.linalg.norm(b["world_mm"]-a["world_mm"],axis=-1)
        count=len(transformed) if original_count is None else original_count
        return {"native_moved":int(np.count_nonzero(transformed)),
                "peak_mm":float(transformed.max(initial=0.)),"sum_mm":float(transformed.sum()),
                "extra_geometry_moved":int(np.count_nonzero(transformed[count:])),
                "diagnostic_exact_vertex_movement_mm":float(transformed[36316])}


def exact_pair(rpc,leaf,session,sources,seed,case):
    program=read(PROGRAM)
    if case in ("dev","holdout"):
        ensure(seed["gallery_current_source"]==sources["current"]["source"] and
               seed["historical_source"]==sources["historical"]["source"],"Frozen current or donor not opened")
    point=exact_point(session,sources,seed["front_pixel"])
    initial=invoke(rpc,leaf,"DECLARED_POINT_AND_INDEPENDENT_HISTORICAL_PIXEL",point,expect_error=None)
    evidence=initial.get("material_correspondence",{})
    if evidence.get("status")!="matched":
        return {"request":point,"result":initial,"can_assess":False}
    selected=matcher(initial)
    ensure(selected["current"]["triangle"]==program["same_original_material_triangle"] and
           np.allclose(selected["current"]["barycentric"],program["barycentric"],atol=.002,rtol=0)
           and selected["signed_outward_mm"]<-.021,selected)
    if not evidence["selected_reference_is_match"]:
        ensure(initial["transfer"]!="supported" and not initial.get("geometry_edit_authorized"),
               "Unselected mate cannot become implicit preparation")
        action=initial["next_actions"]["inspect_same_material_point"]
        ensure(action["arguments"]["target"]==point["target"],action)
        result=follow(rpc,leaf,"OPERATOR_EXPLICITLY_SELECTS_RETURNED_TRUE_MATE",action,expect_error=None)
        point=action["arguments"]
    else:
        result=initial
    proof=result.get("material_correspondence",{})
    if proof.get("status")!="matched" or not proof.get("selected_reference_is_match") or result.get("transfer")!="supported":
        return {"request":point,"result":result,"can_assess":False}
    ensure(matcher(result)["signed_outward_mm"]<-.021 and result["writes"]==0,result)
    return {"request":point,"result":result,"can_assess":True}


def observe(rpc,leaf,session,sources,case):
    plan=read(ROOT/"engineering_inputs/CASEBOOK.json")
    if case in ("wind","plane"):
        return prior090.regions(rpc,leaf,session,sources,case,"B",False)
    front={"x1":970,"y1":525,"x2":1035,"y2":600}
    request={"op":"compare_reference","session_id":session,
        "target":{"source":"current","view":"front","box":front},
        "reference":{"source":"historical","view":"front","box":front},
        "feature":"horizontal_relief","measurement_detail":"points","include_originals":True}
    tagged=invoke(rpc,leaf,"ACTUAL_GALLERY_AND_INITIAL_BOX",request,expect_error=None)
    if tagged.get("status")=="regional_reference_compared":
        ensure(tagged["writes"]==0 and not tagged["geometry_edit_authorized"],tagged)
        gallery=[record["sha256"] for record in tagged["originals"] if record["content_index"] is not None]
        ensure(gallery==[row["sha256"] for row in read(leaf/"ACTUAL_GALLERY_AND_INITIAL_BOX.json")["images"]],
               "No actual original PNG gallery came through")
    return {"initial_region":pin(leaf/"ACTUAL_GALLERY_AND_INITIAL_BOX.json")}


def reviewed_trial(rpc,leaf,owner,subject,before,session,sources,case,entry,kind):
    guard_case=case not in ("dev","holdout")
    expected_blocked=entry.get("expected_exact_vertex_blocked",False)
    program=read(PROGRAM)
    seed=program[case] if case in ("dev","holdout") else program["dev"]
    pair=exact_pair(rpc,leaf,session,sources,seed,case)
    root={"same_material_read":pin(leaf/"DECLARED_POINT_AND_INDEPENDENT_HISTORICAL_PIXEL.json"),
          "fresh_exact_reference_possible":pair["can_assess"]}
    if not pair["can_assess"]:
        ensure(host.base.probe(owner,leaf,"UNCHANGED_AFTER_MATERIAL_SOURCE_REFUSAL",subject)==before,
               "Material-source refusal moved a surface")
        return {**root,"qualification":"whole_request_refused_before_preparation","physical_writes":0,
                "legitimate_refusal_or_blocked_point":guard_case}
    request={**pair["request"],"op":"prepare_reference_trial","strength":program["private_operator_strength"]}
    reply=invoke(rpc,leaf,"GENUINE_MEDIUM_PREPARATION",request,expect_error=None)
    root["preparation"]=pin(leaf/"GENUINE_MEDIUM_PREPARATION.json")
    if reply.get("status")!="prepared":
        ensure(not reply.get("writes",0) and not reply.get("moved_vertex_count",0) and
               host.base.probe(owner,leaf,"UNCHANGED_AFTER_ORDINARY_MEDIUM_REFUSAL",subject)==before,reply)
        return {**root,"qualification":"preparation_refused","reason":reply.get("reason") or reply.get("error"),
                "trial_attempts_remaining":reply.get("trial_attempts_remaining"),
                "legitimate_refusal_or_blocked_point":guard_case,"physical_writes":0}
    ensure(reply["writes"]==reply["moved_vertex_count"]==0 and reply["trial_attempts_remaining"]==1,reply)
    initial=native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_BEFORE")
    ensure(host.base.probe(owner,leaf,"UNCHANGED_PRESERVED_UNTIL_EXPLICIT_PREVIEW",subject)==before,reply)
    preview=follow(rpc,leaf,"ORDINARY_MEDIUM_PREVIEW",reply["next_actions"]["preview"],expect_error=None)
    root["actual_preview"]=pin(leaf/"ORDINARY_MEDIUM_PREVIEW.json")
    if preview.get("status")!="previewed":
        ensure(host.base.probe(owner,leaf,"UNCHANGED_AFTER_PREVIEW_REFUSAL",subject)==before,preview)
        restored=native_arrays(leaf,owner,subject,"REFUSED_PREVIEW_RESTORED")
        ensure(snapshot_motion(initial,restored)["native_moved"]==0,preview)
        return {**root,"qualification":"explicit_preview_refused_with_geometry_held","preview_reason":
                preview.get("reason") or preview.get("error"),"legitimate_refusal_or_blocked_point":guard_case}
    active=host.base.probe(owner,leaf,"ACTUAL_ACTIVE_MEDIUM",subject)
    ref=preview["preview_ref"]
    written=native_arrays(leaf,owner,subject,"ACTUAL_NATIVE_PREVIEW")
    moves=snapshot_motion(initial,written,150002)
    preserved=(not moves["extra_geometry_moved"] and
               (not expected_blocked or moves["diagnostic_exact_vertex_movement_mm"]==0.))
    pictures=invoke(rpc,leaf,"SAME_DRAFT_NEUTRAL_ORIGINALS",{"op":"view_preview",
                     "session_id":session,"preview_ref":ref,"view_set":"decision"})
    photo=verify_review_images(leaf,pictures,ref)
    review=invoke(rpc,leaf,"ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION",
        {"op":"review","session_id":session,"preview_ref":ref},expect_error=None)
    observed=review.get("checks",{})
    stable=(observed.get("status")=="pass" and observed.get("contact_and_face_orientation",{}).get("status")=="pass")
    metrics=None if guard_case else score(leaf,sources,initial,written)
    passed_effect=bool(preserved and stable and metrics and metrics["axial_gain_exceeds_repeatability"] and metrics["folds"]["status"]=="passed")
    if kind=="save" and passed_effect:
        with np.load(initial,allow_pickle=False) as a,np.load(written,allow_pickle=False) as b:
            np.savez_compressed(leaf/"ACTUAL_NATIVE_PAIR.npz",faces=a["faces"],zero_mm=a["world_mm"],world_mm=b["world_mm"])
        closure=actual_save(rpc,leaf,session,owner,subject,before,active,preview,pictures["reviewed_draft"])
    else:
        closure=actual_revert(rpc,leaf,session,owner,subject,before,active,preview,pictures["reviewed_draft"])
    return {**root,"qualification":"effect_and_protection_passed" if passed_effect else
            "actual_revert_completed_with_effect_below_threshold_or_guard_only",
            "actual_ordinary_review":pin(leaf/"ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION.json"),
            "images":photo,"actual_524_measurement":metrics,"true_working_point_motions":moves,
            "meets_effect_and_protection_gate":passed_effect,"legitimate_refusal_or_blocked_point":guard_case and preserved,**closure}


def same_128_regression(rpc,leaf):
    from prepare090 import OLD

    old_reports=read(OLD/"engineering/h01/B_holdout/ACTUAL_128_MIDPOINT_CALLS.json")
    measured={}
    for name,items in old_reports.items():
        exact_rows=[]
        for i,old in enumerate(items):
            prior=read(exact(old["receipt"]))
            old_match=prior["value"]["material_correspondence"]
            request=prior["request"]
            ensure(old["query_pixel"]==request["target"]["pixel"]==request["reference"]["pixel"],
                   "Historical frozen 128-point labels changed")
            tag=f"HOLDOUT_{name.upper()}_{i:02}"
            returned=invoke(rpc,leaf,tag,request,expect_error=None)
            now=returned["material_correspondence"]
            same=all(now[key]==old_match[key] for key in ("status","current","historical","signed_outward_mm",
                "tangential_mm","distance_mm","selected_reference_is_match"))
            ensure(same and not returned.get("writes",0) and not returned.get("geometry_edit_authorized"),now)
            chosen=now["selected_reference_is_match"]
            if not chosen:
                ensure(returned["transfer"]!="supported" and
                    "prepare_with_confirmed_strength" not in returned.get("next_actions",{}),
                    "Arbitrary selected same pixel became a preparation before validation")
            exact_rows.append({"query_pixel":old["query_pixel"],"receipt":pin(leaf/(tag+".json")),
                "status":now["status"],"identical_089_geometry_evidence":same,
                "historical_same_pixel_was_true_material_match":chosen})
        measured[name]=exact_rows
    ensure(all(len(rows)==64 for rows in measured.values()),measured)
    put(leaf/"ACTUAL_128_MIDPOINT_CALLS.json",measured)
    return {"qualification":"previous_128_ordinary_material_points_preserved","actual_regression":pin(leaf/"ACTUAL_128_MIDPOINT_CALLS.json")}


def old_sharp_and_scope_guards(rpc,leaf,owner,subject,const,session,sources):
    from prepare090 import REUSE

    truth=read(REUSE)["true_distinct_73270_ordinary_request_and_refusal"]
    frozen=read(exact(truth["real_failed_assessment"]))
    ask=frozen["request"]
    ensure(ask["session_id"]==session and ask["strength"]=="moderate" and
           ask["target"]["image_ref"]==sources["current"]["views"]["front"]["image_ref"],ask)
    repeat=invoke(rpc,leaf,"EXACT_ARCHIVAL_73270_MEDIUM_PREPARATION",ask,expect_error=None)
    ensure(not repeat.get("writes",0) and not repeat.get("moved_vertex_count",0),repeat)
    protected=exact_point(session,sources,[420,470])
    face=invoke(rpc,leaf,"REAL_NORMAL_LOWER_LID_PROTECTED_POINT",protected,expect_error=None)
    ensure(face["target"]["triangle"]==120923 and not face.get("geometry_edit_authorized",False),face)
    reject=invoke(rpc,leaf,"REAL_PROTECTED_POINT_CANNOT_PREPARE",
                  {**protected,"op":"prepare_reference_trial","strength":"moderate"},expect_error=None)
    ensure(reject.get("status")!="prepared" and not reject.get("host_mutation_started",False),reject)
    bad=invoke(rpc,leaf,"REAL_MISMATCHED_SESSION_CANNOT_PREPARE",
        {**ask,"session_id":"m6-090-foreign-private-session"},expect_error=True)
    ensure("session" in bad.get("error","") and not bad.get("host_mutation_started",False),bad)
    host.base.gui_qa(owner,"ATTACH_TRUE_PRIVATE_EXTERNAL_TRANSFORM",f"""import bpy
o=bpy.context.scene.objects[{subject!r}]
bpy.app.driver_namespace['m6_090_old_location']=o.location.copy()
o.location.z+=.0003
bpy.context.view_layer.update()
print(list(o.location))
""",leaf)
    try:
        stale=invoke(rpc,leaf,"ACTUAL_CHANGED_GEOMETRY_EXPIRES_ORIGINAL",ask,expect_error=None)
        ensure(stale.get("status")!="prepared" and not stale.get("host_mutation_started",False) and
               "guided_reference" in str(stale),stale)
    finally:
        host.base.gui_qa(owner,"RESTORE_ONLY_OWNED_PRIVATE_EXTERNAL_TRANSFORM",f"""import bpy
o=bpy.context.scene.objects[{subject!r}]
o.location=bpy.app.driver_namespace.pop('m6_090_old_location')
bpy.context.view_layer.update()
print(list(o.location))
""",leaf)
    ensure(host.base.probe(owner,leaf,"NATIVE_EXACT_AFTER_ALL_READ_AND_REFUSAL_CONTROLS",subject)==const,
           "Restore altered actual geometry or layers")
    return {"qualification":"first_sharp_expectation_and_actual_scope_refusals",
            "first_73270_independently_preserved":{"original":truth["real_failed_assessment"],
            "current_readonly_preparation":pin(leaf/"EXACT_ARCHIVAL_73270_MEDIUM_PREPARATION.json"),
            "actual_status":repeat["status"],"new_preview_called":False},
            "protected":pin(leaf/"REAL_PROTECTED_POINT_CANNOT_PREPARE.json"),
            "stale_actual_geometry":pin(leaf/"ACTUAL_CHANGED_GEOMETRY_EXPIRES_ORIGINAL.json"),
            "wrong_session":pin(leaf/"REAL_MISMATCHED_SESSION_CANNOT_PREPARE.json")}


def exercise(generation,arm,case,entry,product,kind):
    started=perf_counter_ns()
    package=read(product)
    source=Path(package["path"])
    runtime=package["product"]["identity"]
    host.ROOT=prior090.prior.prior.retained.ROOT=ROOT
    host.set_source(source)
    ensure(host.older.verify_product(package["product"]["commit"])==package["product"],"Wrong exact product")
    sources=read(exact(entry["gallery"]))["cases"][entry["case"]]["sources"]
    original=sources["current"]["source"]
    leaf=ROOT/"engineering"/generation/(arm+"_"+case)
    leaf.mkdir(parents=True,exist_ok=False)
    record={"status":"started","arm":arm,"case":case,"genuine_original":original,"product":pin(product),
            "gallery":entry["gallery"],"mode":kind}
    owner=None
    try:
        launcher=host.base.load_owner()
        launcher.ASSET_SHAS={original["sha256"]:"M6 090 private "+case}
        owner=launcher.Owned(leaf/"native",original,launcher.prepare(),
                             {"cycle_id":ROOT.name,"status":"available","token":generation})
        subject=sources["current"]["object_name"]
        host.base.gui_qa(owner,"SCENE_ADMISSION",f"""import bpy
bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
obj=bpy.context.scene.objects[{subject!r}]
if obj.mode=='SCULPT' and bpy.context.view_layer.objects.active==obj:
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update()
print(obj.mode)
""",leaf)
        config,session=configure(leaf,owner,source,runtime,entry)
        before=host.base.probe(owner,leaf,"SOURCE_BEFORE",subject)
        record["host_ready_ns"]=perf_counter_ns()-started
        with host.r1.client(leaf/"stdio",config,runtime) as rpc:
            listing=rpc.rpc("tools/list",{})["tools"]
            put(leaf/"TOOLS.json",listing)
            operation=next(tool for tool in listing if tool["name"]==TOOL)["inputSchema"]["properties"]["op"]["enum"]
            ensure(len(listing)==7 and "compare_reference" in operation,"Production catalogue changed")
            record["client_ready_ns"]=perf_counter_ns()-started
            record["ordinary"]=observe(rpc,leaf,session,sources,case)
            outcome={}
            if kind=="same128":
                outcome=same_128_regression(rpc,leaf)
                record["trial"]=outcome
            elif kind=="guard":
                outcome=old_sharp_and_scope_guards(rpc,leaf,owner,subject,before,session,sources)
                record["trial"]=outcome
            elif kind!="readonly":
                outcome=reviewed_trial(rpc,leaf,owner,subject,before,session,sources,case,entry,kind)
                record["trial"]=outcome
            after=host.base.probe(owner,leaf,"SOURCE_AFTER",subject)
            ensure(after==outcome.get("live_native",before),"Unauthorized persistent native movement")
        record["status"]="completed"
    except Exception:
        record.update(status="failed",error=traceback.format_exc())
    finally:
        if owner is not None:
            record["closed"]=host.r1.closed_owner(owner)
        record["wall_ns"]=perf_counter_ns()-started
        record["source_unchanged"]=pin(original["path"])==original
        put(leaf/"RESULT.json",record)
    print(leaf,record["status"],record.get("trial",{}).get("qualification"),record["wall_ns"]/1e9,flush=True)
    return record["status"]=="completed"


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("generation")
    p.add_argument("--pairs",type=Path,default=PAIRS)
    p.add_argument("--arm",choices=("A","B"),default="A")
    p.add_argument("--case",action="append",required=True)
    p.add_argument("--product",type=Path,default=A_PRODUCT)
    p.add_argument("--mode",choices=("readonly","revert","save","same128","guard"),default="revert")
    args=p.parse_args()
    entries=read(args.pairs)["pairs"]
    okay=[exercise(args.generation,args.arm,case,entries[case],args.product,args.mode) for case in args.case]
    raise SystemExit(0 if all(okay) else 1)
