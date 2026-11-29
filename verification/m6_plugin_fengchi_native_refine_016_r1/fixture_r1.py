"""Freeze the approved fixture and verify standalone saved Blender files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter_ns
import traceback

import numpy as np

HERE=Path(__file__).resolve().parent
OLD_SRC=HERE.parent/"m6_plugin_fengchi_native_refine_016/fixture"
sys.path.insert(0,str(OLD_SRC))
from make016 import BLENDER, STUDIO_ROLES, checked, pin, read, same_native, save
from review016 import compare, equal, stat

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1").resolve()
OLD_ROOT=ROOT.with_name("M6-PLUGIN-FENGCHI-NATIVE-REFINE-016")
FIXTURE=ROOT/"fixtures"
LOCK=FIXTURE/"FROZEN.json"
CONTRACT="89017770e9a0ea1e027d967ee82dbf0a6dd080f4"
PUBLIC_SHA="04bd41c20717ef44c02c93db72b0bf1e5358a256a88272f0744fd015085398d8"
BLEND_SHA="1fade9f54649d65e4554cfc8a7e8ab109d4692ec19e5a6bfa01d27578d7b7a67"
NEUTRAL_SHA="b4da9fb27c6274c64db412c253d4e938967c6e34cd7e88d20a727efad84b9119"
PORTABLE_RE=re.compile(r"//textures/[0-9]{2}\.(?:png|jpg)",re.IGNORECASE)


def freeze():
    prior=OLD_ROOT/"fixtures"
    public_pin=pin(prior/"PUBLIC_003.json")
    assert public_pin["sha256"]==PUBLIC_SHA
    public=read(checked(public_pin))
    asset=public["current_blend"]
    assert checked(asset)==prior/"input_003/current.blend" and asset["sha256"]==BLEND_SHA
    neutral=pin(prior/"private/NEUTRAL_003.json")
    assert neutral["sha256"]==NEUTRAL_SHA
    result=read(checked(neutral))
    assert result["alternate_public"]==public_pin
    assert all(result[k] for k in ("all_native_arrays_bit_exact",
      "original_used_packed_texture_bytes_and_links_unchanged","shader_nodes_links_input_defaults_and_uv_selectors_equal"))
    assert all(result["all_workbench_rgb_exact"].values()) and all(result["all_material_studio_rgb_exact"].values())
    assert pin(checked(public["view_config"]))==public["view_config"]
    checked(public["guide"])
    view=read(checked(public["view_config"]))
    assert pin(OLD_SRC.parent/"render_common.py")==view["material_render_source"]
    original=pin(prior/"private/reopened_003/RECEIPT.json")
    plate=pin(prior/"private/studio_reopened_003/RECEIPT.json")
    native=read(checked(original))
    assert native["input"]==asset==read(checked(plate))["input"]
    assert native["survey"]["native"]==result["independent_reopened_native"]
    assert raw_portability(native["survey"])["status"]=="pass"
    FIXTURE.mkdir(parents=True,exist_ok=True)
    return save(LOCK,dict(status="frozen_before_R1",contract=CONTRACT,public_003=public_pin,current_blend=asset,
         guide=public["guide"],prompt=public["prompt"],raw_neutrality=neutral,original_native=original,
         original_material_views=plate,view_config=public["view_config"],material_renderer=view["material_render_source"],
         proven_protection_scope=result["protected_domain"],
         authorized_formal_slots=["s02","s03","s04"],old_s01_consumed=True))


def inputs():
    frozen=read(LOCK)
    assert frozen["contract"]==CONTRACT and frozen["public_003"]["sha256"]==PUBLIC_SHA
    for field in ("public_003","current_blend","guide","raw_neutrality","original_native","original_material_views",
                  "view_config","material_renderer"):
        checked(frozen[field])
    checked(frozen["proven_protection_scope"]["data"])
    return frozen


def capture(source,output,*,operation="survey",**options):
    file=checked(source)
    leaf=output.resolve()
    if not file.is_relative_to(ROOT) or not leaf.is_relative_to(ROOT):
        raise ValueError("A standalone check may only read a new R1-owned workpiece")
    output.mkdir(parents=True,exist_ok=False)
    job=save(output/"JOB.json",dict(input=source,operation=operation,allow_changed_topology=True,**options))
    command=[str(BLENDER),"--factory-startup","--disable-autoexec","-b","-t","1",str(file),
             "--python-exit-code","23","--python",str(HERE/"native_review.py"),"--","--job",job["path"]]
    began=perf_counter_ns()
    with (output/"PROCESS.log").open("xb") as log:
        p=subprocess.Popen(command,cwd=output,stdout=log,stderr=subprocess.STDOUT,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        failed=None
        try:
            code=p.wait(timeout=150)
        except subprocess.TimeoutExpired:
            failed="background_deadline"
            p.kill()
            code=p.wait(timeout=10)
    summary=save(output/"PROCESS.json",dict(input=source,job=job,command=command,pid=p.pid,returncode=code,
                 fault=failed,log=pin(output/"PROCESS.log"),full_wall_ns=perf_counter_ns()-began))
    if failed or code or pin(file)!=source:
        raise ValueError(f"Independent background read failed at {output}")
    actual=read(output/"RECEIPT.json")
    if actual["input"]!=source or actual["pid"]!=p.pid:
        raise ValueError("Readback PID or source pin mismatch")
    return actual,summary


def raw_portability(survey):
    files=[]
    for img in survey["images"]:
        if img["source"]!="FILE":
            continue
        body=img["file"].replace("\\","/")
        hints=[v.replace("\\","/") for v in img["packed_file_hints"]]
        files.append(dict(name=img["name"],relative=body,relative_packed_hints=hints,
                      packed_sha256=img["packed"],self_contained=bool(img["packed"])))
    path_clean=all(PORTABLE_RE.fullmatch(f["relative"]) and f["relative_packed_hints"]==[f["relative"]] for f in files)
    portable=len(files)==4 and all(f["self_contained"] for f in files) and path_clean and not survey["libraries"]
    return dict(status="pass" if portable else "fail",all_four_packed_and_relative=portable,actual=files,
        linked_blender_libraries=survey["libraries"],mesh=survey["mesh"],materials=survey["materials"],uv=survey["uv_layers"])


def preflight_arm(raw_path,output):
    frozen=inputs()
    base=read(checked(frozen["original_native"]))["survey"]
    base_portability=raw_portability(base)
    receipt=read(raw_path)
    arm=receipt["arm"]
    assert arm in ("A","B")
    row=dict(arm=arm,ordinary_source=pin(raw_path),fixture=pin(LOCK))
    if not (saved:=(receipt.get("status_gate") or {}).get("saved")):
        output.mkdir(parents=True,exist_ok=False)
        row.update(status="no_verified_disposable_save")
    else:
        try:
            assert receipt["status"]=="pass" and not receipt["model_submissions"]
            assert checked(saved).is_relative_to(raw_path.parent)
            actual,proc=capture(saved,output)
            assert actual["pid"]!=receipt["owned_blender_pid"]
            state=actual["survey"]
            portability=raw_portability(state)
            arrays,complete=validate_preflight_state(base,state,base_portability,portability)
            row.update(status="pass" if complete else "fail",native_arrays_exact=arrays,
               portable=portability,process=proc,readback=pin(output/"RECEIPT.json"),opened=saved,
               live_pid=receipt["owned_blender_pid"],independent_pid=actual["pid"])
        except Exception:
            output.mkdir(parents=True,exist_ok=True)
            row.update(status="fail",error=traceback.format_exc())
    print(arm,row["status"],flush=True)
    return save(output/"RESULT.json",row)


def preflight(root,output):
    output.mkdir(parents=True,exist_ok=False)
    result=[preflight_arm(root/arm/"RESULT.json",output/arm) for arm in "AB"]
    return combine_preflight(root/"RESULT.json",result,output/"RESULT.json")


def combine_preflight(seed,refs,output):
    rows=[read(checked(p)) for p in refs]
    src=read(seed)
    expected=src.get("arms") or {}
    if isinstance(expected,dict):
        assert all(row["ordinary_source"]==expected[row["arm"]] for row in rows)
    assert [r["arm"] for r in rows]==list("AB")
    assert all(r["fixture"]==pin(LOCK) for r in rows)
    status="pass" if src["status"]=="pass" and all(row["status"]=="pass" for row in rows) else "fail"
    return save(output,dict(status=status,contract=CONTRACT,ordinary_seed=pin(seed),input_frozen=pin(LOCK),arms=refs,models=0))


def validate_preflight_state(base,state,baseline,confirmed):
    arrays=same_native(base["native"],state["native"])
    outcome=arrays and baseline==confirmed and confirmed["status"]=="pass"
    outcome &= base["texture_nodes"]==state["texture_nodes"] and base["scene_objects"]==state["scene_objects"]
    return arrays,bool(outcome)


def globally_compare(baseline,after,metric):
    if not metric["same_native_topology"]:
        return None
    with (np.load(checked(baseline["survey"]["native"]),allow_pickle=False) as a,
          np.load(checked(after["survey"]["native"]),allow_pickle=False) as b):
        changed_vertices=int(np.count_nonzero(np.any(a["vertices_local"]!=b["vertices_local"],axis=1)))
        ca,cb=(x["corner_normals"].astype(np.float64) for x in (a,b))
        changed=np.any(ca!=cb,axis=1)
        changed_normals=int(np.count_nonzero(changed))
        valid=changed & (np.linalg.norm(ca,axis=1)>0) & (np.linalg.norm(cb,axis=1)>0)
        d1,d2=ca[valid],cb[valid]
        finite_angles=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(d1,d2),axis=1),np.sum(d1*d2,axis=1)))
        packed=None
        if "packed_corner_normals" in b.files:
            packed=int(np.count_nonzero(np.any(a["packed_corner_normals"]!=b["packed_corner_normals"],axis=1)))
        return dict(local_vertices_changed=changed_vertices,decoded_corners_changed=changed_normals,
                    explicit_packed_corner_entries_changed=packed,
                    changed_corner_angles=dict(measured=len(finite_angles),
                         max=float(np.max(finite_angles)) if len(finite_angles) else None,
                         median=float(np.median(finite_angles)) if len(finite_angles) else None,
                         p95=float(np.quantile(finite_angles,.95)) if len(finite_angles) else None,
                         counts_at_least_degrees={str(limit):int(np.count_nonzero(finite_angles>=limit))
                                                 for limit in (.01,.1,1.,5.,15.)}),
                    same_object_matrix=equal(a["matrix_world"],b["matrix_world"]))


def actual_delivery(attempt,record):
    if canonical:=record.get("delivery"):
        assert checked(canonical)==attempt.parent/"native/result.blend"
        return canonical,dict(kind="expected_native_path",disclosed_delivery_clock=record.get("delivery_observed_ns"))
    alternate=attempt.parent/"work/result.blend"
    if not alternate.is_file() or not record.get("turn"):
        return None,None
    pin_turn=record["turn"]
    turn=read(checked(pin_turn))
    actual=[]
    for row in turn["tools"]:
        tool=row["item"]
        if tool["tool"]!="execute_blender_code" or tool["status"]!="completed":
            continue
        arguments=tool.get("arguments")
        if not isinstance(arguments,dict) or "bpy.ops.wm.save_as_mainfile" not in arguments.get("code",""):
            continue
        reply=tool.get("result") or {}
        resolved=(reply.get("structuredContent") or {}).get("result")
        if not isinstance(resolved,str):
            continue
        match=str(alternate).replace("\\","/").casefold() in resolved.replace("\\","/").casefold()
        if match and "Code executed successfully:" in resolved and 'Saved as "result.blend"' in resolved:
            actual.append(dict(item_id=tool["id"],watch_clock_ns=row.get("closed_ns"),recorded_success_text=resolved))
    if not actual:
        return None,dict(kind="unbound_work_file")
    return pin(alternate),dict(kind="observed_stock_save_alternate_work_path",
        canonical_expected_file_missing=True,stock_save_tool_item=actual[-1],
        stream=record.get("streams"),turn=pin_turn,turn_terminal_status=turn.get("status"))


def measure_effective(original,delivered,scope):
    deformed=delivered["saved_deformation"]
    effective=deformed["evaluated"]["native"]
    display={**delivered,"survey":{**delivered["survey"],"native":effective}}
    result=compare(original,display,effective,scope)
    global_edit=globally_compare(original,display,result)
    return dict(saved_keys=deformed.get("keys"),real_evaluated_source=deformed["evaluated"],
                actual_evaluated_geometry_audit=result,actual_evaluated_global_delta=global_edit,
                stable_vertex_corner_scope=stable_effective_rows(original,delivered,scope))


def stable_effective_rows(original,delivered,scope):
    data=delivered.get("saved_deformation") or {}
    if not data.get("keys") or delivered["survey"]["modifiers"]:
        return None
    original_native=checked(original["survey"]["native"])
    effective=checked(data["evaluated"]["native"])
    keys=("source_ids","loop_vertex_indices","poly_offsets","edges","triangle_polygon_ids")
    splitter=np.asarray(original["frames"]["front"]["world_to_image_affine_2_by_3"])
    with (np.load(original_native,allow_pickle=False) as a, np.load(effective,allow_pickle=False) as b,
          np.load(checked(scope["data"]),allow_pickle=False) as mask):
        kept={key:equal(a[key],b[key]) for key in keys}
        if not all(kept.values()):
            return dict(status="unaligned",persistent_rows=kept)
        point=b["vertices_world"]-a["vertices_world"]
        distance=np.linalg.norm(point,axis=1)
        pixels=np.linalg.norm(point@splitter.T,axis=1)
        earlier,newer=(m["corner_normals"].astype(np.float64) for m in (a,b))
        turn=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(earlier,newer),axis=1),np.sum(earlier*newer,axis=1)))
        packed=(np.any(a["packed_corner_normals"]!=b["packed_corner_normals"],axis=1)
                if "packed_corner_normals" in b.files else None)
        regions={name:mask[name] for name in mask.files if name!="projected_initial_xy"}
        regions["outside_target_eye"]=~regions["near_target_eye"]
        regions["all_source_vertices"]=np.ones(len(distance),dtype=bool)
        domain={}
        for name,selected in regions.items():
            corners=selected[a["loop_vertex_indices"]]
            domain[name]=dict(world_distance=stat(distance,selected),front_projection_px=stat(pixels,selected),
                  decoded_corner_angle_degrees=stat(turn,corners),
                  decoded_angles_above_0_01_degrees=int(np.count_nonzero(turn[corners]>=.01)),
                  explicit_corner_encoding_changed=int(np.count_nonzero(packed[corners])) if packed is not None else None)
        tessellation=int(np.count_nonzero(np.any(a["triangles"]!=b["triangles"],axis=1)))
    return dict(status="measured_by_retained_shape_key_vertex_and_polygon_loop_rows",persistent_rows=kept,
                retessellated_triangle_rows=tessellation,domains=domain,
                explanation="Evaluated coordinates follow retained vertex and native polygon loop identities. Derived loop-triangle rows can split differently.")


def reconcile_saved(path,output):
    frozen=inputs()
    item=read(path)
    initial=read(checked(frozen["original_native"]))
    after=read(checked(item["readback"]))
    return save(output,dict(native_review=pin(path),shape=after.get("saved_deformation"),
           independent_effective_vertex_corner_metrics=stable_effective_rows(initial,after,frozen["proven_protection_scope"])))


def inspect_slot(path,output):
    frozen=inputs()
    slot=read(path)
    identity=slot["id"]
    assert identity in frozen["authorized_formal_slots"] and output.name==identity
    output.mkdir(parents=True,exist_ok=False)
    summary=dict(slot=identity,run_slot=pin(path),arm=slot["arm"],verdict_scope="native replay only")
    attempt=slot.get("receipt")
    if not attempt:
        return save(output/"RESULT.json",dict(status="no_observed_attempt",**summary))
    attempt_path=checked(attempt)
    observed=read(attempt_path)
    artifact,custody=actual_delivery(attempt_path,observed)
    if not artifact:
        return save(output/"RESULT.json",dict(status="no_saved_result",attempt=attempt,file_custody=custody,**summary))
    try:
        assert observed["current_blend"]==frozen["current_blend"]
        assert observed["owned_input"]["sha256"]==frozen["current_blend"]["sha256"]
        assert checked(artifact).is_relative_to(attempt_path.parent)
        capture_root=output/"native"
        delivered,process=capture(artifact,capture_root,allow_unaligned_scene=True)
        assert delivered["input"]==artifact and delivered["pid"]!=observed["owned_blender_pid"]
        before=read(checked(frozen["original_native"]))
        summary.update(status="independently_reopened",attempt=attempt,delivery=artifact,process=process,file_custody=custody,
                       readback=pin(capture_root/"RECEIPT.json"))
        if "survey" in delivered:
            result=compare(before,delivered,delivered["survey"]["native"],frozen["proven_protection_scope"])
            summary.update(geometry_audit=result,global_native_delta=globally_compare(before,delivered,result),
                           portable=raw_portability(delivered["survey"]))
            if delivered.get("saved_deformation"):
                summary["saved_deformation"]=measure_effective(before,delivered,frozen["proven_protection_scope"])
        else:
            summary.update(geometry_audit=dict(status="unaligned_scene"),global_native_delta=None)
    except Exception:
        summary.update(status="independent_reopen_failed",attempt=attempt,delivery=artifact,error=traceback.format_exc())
    return save(output/"RESULT.json",summary)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="stage",required=True)
    sub.add_parser("freeze")
    for name in ("preflight","preflight_arm","inspect","reconcile_saved"):
        certain=sub.add_parser(name)
        certain.add_argument("--source",type=Path,required=True)
        certain.add_argument("--out",type=Path,required=True)
    opt=cli.parse_args()
    if opt.stage=="freeze":
        print(freeze())
    elif opt.stage=="preflight":
        print(preflight(opt.source.resolve(),opt.out.resolve()))
    elif opt.stage=="preflight_arm":
        print(preflight_arm(opt.source.resolve(),opt.out.resolve()))
    elif opt.stage=="reconcile_saved":
        print(reconcile_saved(opt.source.resolve(),opt.out.resolve()))
    else:
        print(inspect_slot(opt.source.resolve(),opt.out.resolve()))
