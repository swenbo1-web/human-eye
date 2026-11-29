"""Inspect stock-saved Wind results and prepare a blinded comparison on shared cameras."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from time import perf_counter_ns
import traceback

import numpy as np

from wind_fixture import BLENDER, EXACT, FIXTURE, HERE, ORIGINAL, ROOT, pin, read, save

BASE_016=HERE.parents[1]/"m6_plugin_fengchi_native_refine_016/fixture"
BASE_R1=HERE.parents[1]/"m6_plugin_fengchi_native_refine_016_r1"
sys.path[:0]=[str(BASE_R1),str(BASE_016)]
from make016 import same_native
from review016 import rendered_group,stat
from presentation_r1 import same_deformation,exact_rgb

PRIVATE=ROOT/"presentation_private"
PUBLIC=ROOT/"review"
LOCK=PRIVATE/"RULES_AND_BASELINE.json"
ROLES=("portrait","front","target_angle","reference_angle")
PUBLIC_FIXTURE_SHA="13254721c43f3d4f737f6271b648da844ef3625bc5c0f6f1b1c47c125e074761"
SOURCE_SHA="0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"


def checked(ref):
    path=Path(ref["path"])
    if pin(path)!=ref:
        raise ValueError("Sealed artifact input changed")
    return path


def project(points,front):
    matrix=np.asarray(front["world_camera"])
    width,height=front["resolution"]
    step=front["scale"]/width
    origin=matrix[:3,3]
    right,up=matrix[:3,0],matrix[:3,1]
    return np.column_stack((width/2+((points-origin)@right)/step,height/2-((points-origin)@up)/step))


def freeze():
    PRIVATE.mkdir(parents=True,exist_ok=True)
    public=pin(FIXTURE/"PUBLIC.json")
    data=read(checked(public))
    assert public["sha256"]==PUBLIC_FIXTURE_SHA and data["current_blend"]["sha256"]==SOURCE_SHA
    native=FIXTURE/"generation_001/audit_reopened/RESULT.json"
    initial=read(native)
    assert initial["input"]==data["current_blend"]==pin(checked(data["current_blend"]))
    assert pin(ORIGINAL)["sha256"]==EXACT
    base=initial["survey"]
    with np.load(checked(base["native"]),allow_pickle=False) as doc:
        world=doc["vertices_world"]
        image=project(world,initial["frames"]["front"])
    eyes=initial["frames"]["front"]["eyes"]
    target=image-np.asarray(eyes["target"],dtype=np.float64)
    opposite=image-np.asarray(eyes["reference"],dtype=np.float64)
    front_side=world[:,0]>-.56
    scopes=dict(
        current_pilot_transition_geometry_only=(abs(target[:,0])<=72)&(target[:,1]>=28)&(target[:,1]<=97),
        target_neighborhood=(abs(target[:,0])<=104)&(target[:,1]>=-74)&(target[:,1]<=116)&front_side,
        target_opening_proxy=(((target-[0,12])/[63,25])**2).sum(axis=1)<=1,
        opposite_neighborhood=(abs(opposite[:,0])<=102)&(opposite[:,1]>=-70)&(opposite[:,1]<=113)&front_side,
        opposite_opening_proxy=(((opposite-[0,12])/[63,25])**2).sum(axis=1)<=1)
    scopes["target_opening_proxy"]&=front_side
    scopes["opposite_opening_proxy"]&=front_side
    scopes["outside_pilot_transition"]=~scopes["current_pilot_transition_geometry_only"]
    scopes["outside_target_neighborhood"]=~scopes["target_neighborhood"]
    with (PRIVATE/"SCOPE_MASKS.npz").open("xb") as f:
        np.savez_compressed(f,**scopes)
    return save(LOCK,dict(status="frozen_before_saved_output_review",public_fixture=public,
         exact_archive=pin(ORIGINAL),current_blend=data["current_blend"],guide=data["guide"],
         camera_view_config=data["view_config"],registered_object=base["object"],native_baseline=pin(native),
         scope_masks=pin(PRIVATE/"SCOPE_MASKS.npz"),counts={k:int(v.sum()) for k,v in scopes.items()},
         projected_proxy_note="Protected and writable-envelope measures complement independent appearance review. "
            "Masks overlap. Opening proxies describe existing vertices near each lid in the common front frame.",
         artifact_claim="Formal result.blend only. Keep native data and renderer scope independent of trial status."))


def capture(source,folder,*,operation="inspect",render=False):
    src=checked(source)
    if not src.is_relative_to(ROOT) or not folder.resolve().is_relative_to(PRIVATE):
        raise ValueError("Independent Blender must use an owned formal or derived file")
    folder.mkdir(parents=True,exist_ok=False)
    profile=folder/"profile"
    profile.mkdir()
    settings={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
    for name in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TEMP","TMP"):
        settings[name]=str(profile)
    request=save(folder/"JOB.json",dict(input=source,operation=operation,render=render,
                 registered_object=read(LOCK)["registered_object"]))
    exe=[str(BLENDER),"--factory-startup","--disable-autoexec","-b","-t","1",str(src),
         "--python-exit-code","23","--python",str(HERE/"wind_delivery_native.py"),"--",request["path"]]
    began=perf_counter_ns()
    with (folder/"PROCESS.log").open("xb") as stdout:
        p=subprocess.Popen(exe,cwd=folder,stdout=stdout,stderr=subprocess.STDOUT,env=settings,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            code=p.wait(timeout=150)
        except subprocess.TimeoutExpired:
            p.kill()
            code=p.wait(timeout=10)
    clock=save(folder/"PROCESS.json",dict(pid=p.pid,input=source,command=exe,job=request,exit_code=code,
              full_background_wall_ns=perf_counter_ns()-began,log=pin(folder/"PROCESS.log")))
    if code:
        raise ValueError(f"Independent factory Blender failed: {clock['path']}")
    value=read(folder/"RECEIPT.json")
    assert value["pid"]==p.pid and value["input"]==pin(src)==source
    return value,clock


def save_witnesses(turn):
    for row in turn["tools"]:
        tool=row["item"]
        if tool["tool"]!="execute_blender_code" or tool["status"]!="completed":
            continue
        args=tool.get("arguments")
        if not isinstance(args,dict):
            continue
        code=args.get("code","")
        reply=tool.get("result") or {}
        body=(reply.get("structuredContent") or {}).get("result")
        if ("bpy.ops.wm.save_as_mainfile" in code and isinstance(body,str)
                and "Code executed successfully" in body and 'Saved as "result.blend"' in body):
            yield dict(item=tool["id"],at_ns=row.get("closed_ns"),actual_text=body,code=code)


def observed_save(path,ledger):
    sources=[checked(row) for row in ledger.get("candidate_saves",[])]
    root=path.parent
    if not sources or not ledger.get("turn"):
        return None,None
    for file in sources:
        if not file.is_relative_to(root) or file not in (root/"native/result.blend",root/"work/result.blend"):
            raise ValueError("Observed save escaped the two real owned destinations")
    raw=read(checked(ledger["turn"]))
    final=raw.get("final")
    final_text=checked(final["artifact"]).read_text(encoding="utf-8") if final else ""
    proven={}
    for witness in save_witnesses(raw):
        confirmed=witness["actual_text"].replace("\\","/").casefold()
        evidence=witness["code"].replace("\\","/").replace("//","/")
        explicit=[p for p in sources if p.as_posix().casefold() in confirmed]
        if not explicit and len(sources)==1:
            candidate=sources[0]
            code_explicit=(candidate.as_posix().casefold() in evidence.casefold())
            local_standard=("bpy.path.abspath(" in witness["code"] and "//result.blend" in witness["code"]
                            and candidate.parent.name=="native" and ledger["owned_input"]["sha256"]==SOURCE_SHA)
            if code_explicit or local_standard:
                explicit=[candidate]
        for p in explicit:
            proven[p]=witness
    if not proven:
        return None,dict(status="file_names_without_matched_actual_save",raw_candidates=ledger["candidate_saves"])
    nominated=[p for p in proven if p.as_posix().casefold() in final_text.replace("\\","/").casefold()]
    dest=max(nominated or proven,key=lambda k:proven[k]["at_ns"] or 0)
    chosen=proven[dest]
    return pin(dest),dict(status="observed_stock_save",stock_tool_item={k:v for k,v in chosen.items() if k!="code"},
              canonical=(dest.parent.name=="native"),actual_turn=ledger["turn"],final_observed=bool(final),
              terminal_handoff=final,raw_alternatives=[pin(k) for k in sources])


def deltas(native_before,native_after,mask_path,calibration):
    immutable=("source_ids","loop_vertex_indices","poly_offsets","edges","polygon_materials")
    with (np.load(checked(native_before),allow_pickle=False) as before,
          np.load(checked(native_after),allow_pickle=False) as after,
          np.load(checked(mask_path),allow_pickle=False) as masks):
        stable={k:np.array_equal(before[k],after[k]) for k in immutable}
        if not all(stable.values()):
            return dict(status="native_row_identity_not_certified",stable=stable)
        displacement=after["vertices_world"]-before["vertices_world"]
        world=np.linalg.norm(displacement,axis=1)
        pixels=np.linalg.norm(project(after["vertices_world"],calibration)-project(before["vertices_world"],calibration),axis=1)
        va,vb=(row["corner_normals"].astype(np.float64) for row in (before,after))
        angles=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(va,vb),axis=1),np.sum(va*vb,axis=1)))
        altered_explicit=None
        if "packed_corner_normals" in before.files and "packed_corner_normals" in after.files:
            altered_explicit=np.any(before["packed_corner_normals"]!=after["packed_corner_normals"],axis=1)
        def summarize(use):
            loops=use[before["loop_vertex_indices"]]
            return dict(world_move=stat(world,use),projection_px=stat(pixels,use),normal_direction_deg=stat(angles,loops),
                 explicit_packed_normal_entries_changed=int(np.count_nonzero(altered_explicit[loops])) if altered_explicit is not None else None,
                 corner_delta_at_least_0_01_degree=int(np.count_nonzero(angles[loops]>=.01)))
        domains={k:summarize(masks[k]) for k in masks.files}
        return dict(status="native_vertex_and_polygon_corner_rows_aligned",stable=stable,
             global_delta=summarize(np.ones(len(world),dtype=bool)),projected_scopes=domains,
             derived_triangles_exact=np.array_equal(before["triangles"],after["triangles"]),
             same_base_object_transform=np.array_equal(before["matrix_world"],after["matrix_world"]),
             uv_unchanged={k:(k in after.files and np.array_equal(before[k],after[k])) for k in before.files if k.startswith("uv_")})


def portable(receipt):
    r=receipt["resources"]
    if r["linked_objects"]:
        return False
    if any(not (Path(x).resolve().is_relative_to(BLENDER.parent) and
               Path(x).name=="essentials_brushes-mesh_sculpt.blend") for x in r["external_libraries"]):
        return False
    return all(row["packed"] for row in r["images"] if row["source"] in ("FILE","MOVIE","SEQUENCE","TILED"))


def inspect(raw_slot,folder):
    lock=read(LOCK)
    before=read(checked(lock["native_baseline"]))
    identity=raw_slot.get("id") or raw_slot["slot"]
    if not raw_slot.get("receipt"):
        return dict(slot=identity,status="formal_not_run_or_no_arm_receipt")
    receipt=checked(raw_slot["receipt"])
    live=read(receipt)
    assert live["owned_input"]["sha256"]==lock["current_blend"]["sha256"]
    selected,custody=observed_save(receipt,live)
    record=dict(slot=identity,arm=raw_slot["arm"],actual_arm=raw_slot["receipt"],file_custody=custody)
    if selected is None:
        return dict(**record,status="no_source_bound_saved_file")
    measurement,proof=capture(selected,folder/"reopen")
    assert measurement["pid"]!=live["owned_blender_pid"]
    record.update(status="independently_reopened",actual_saved=selected,
                    exact_native_receipt=pin(folder/"reopen/RECEIPT.json"),process=proof,
                    standalone_images_and_scene=portable(measurement))
    if "survey" not in measurement:
        return dict(**record,native_row_alignment=None)
    initial=before["survey"]["native"]
    latest=measurement["survey"]
    scopes=lock["scope_masks"]
    view=before["frames"]["front"]
    record["base_native_delta"]=deltas(initial,latest["native"],scopes,view)
    record["explicit_custom_normals_present"]=latest["normals"]["custom"]
    record["source_scene_and_object_table_unchanged"]=before["survey"]["scene_objects"]==latest["scene_objects"]
    record["same_shader_image_references"]=before["survey"]["texture_nodes"]==latest["texture_nodes"]
    if shape:=measurement.get("saved_deformation"):
        record["actual_shape_keys"]=shape.get("keys")
        effective=shape["evaluated"]["native"]
        record["effective_native_delta"]=deltas(initial,effective,scopes,view)
    else:
        record["effective_native_delta"]=record["base_native_delta"]
    return record


def frame_adapter(before):
    return dict(studio_frames={role:{**frame,"crops":window(frame["eyes"])} for role,frame in before["frames"].items()})


def window(eyes):
    result={}
    for side,(x,y) in eyes.items():
        width,height=204,180
        left=max(0,min(720-width,round(x)-width//2))
        top=max(0,min(720-height,round(y+16)-height//2))
        result[side]=[left,top,left+width,top+height]
    return result


def final_matches(a,b):
    if "survey" not in a or "survey" not in b:
        return "survey" not in a and "survey" not in b and a["resources"]["resolved_meshes"]==b["resources"]["resolved_meshes"]
    base=same_native(a["survey"]["native"],b["survey"]["native"])
    packaged=[{i["name"]:i["packed"] for i in record["resources"]["images"] if i["packed"]} for record in (a,b)]
    return base and packaged[0]==packaged[1] and same_deformation(a,b)


def require_views(data,expected):
    actual=data["studio_frames"]
    assert set(actual)==set(expected)==set(ROLES)
    for kind,expected_pose in expected.items():
        assert {k:value for k,value in actual[kind].items() if k in expected_pose}==expected_pose


def render_review(formal,gen):
    if not gen.startswith("blind_") or not gen[6:].isdigit():
        raise ValueError("Select a fresh presentation generation")
    run=PRIVATE/gen
    run.mkdir(exist_ok=False)
    top=read(formal)
    assert len(top["slots"])==2 and pin(ORIGINAL)["sha256"]==EXACT
    frozen=read(LOCK)
    plan=read(checked(top["plan"]))
    assert set(s["asset"]["sha256"] for s in plan["slots"])=={SOURCE_SHA}
    assert read(checked(plan["engineering"]))["status"]=="pass" and read(checked(plan["entry"]))["status"]=="pass"
    baseline=read(checked(frozen["native_baseline"]))
    shared=read(checked(frozen["camera_view_config"]))
    rows=[]
    pictures=[]
    for cell in top["slots"]:
        key=cell["id"]
        folder=run/key
        folder.mkdir()
        try:
            retained=PRIVATE/"inspection_r1"/key/"AUDIT.json"
            if retained.is_file():
                audit=read(retained)
                assert audit["actual_arm"]==cell["receipt"] and audit["status"]=="independently_reopened"
                checked(audit["actual_saved"])
                checked(audit["exact_native_receipt"])
            else:
                audit=inspect(cell,folder)
            audit_pin=save(folder/"AUDIT.json",audit)
            if not audit.get("standalone_images_and_scene"):
                rows.append(dict(slot=key,artifact_status=audit["status"],private_audit=audit_pin))
                continue
            actual,proof=capture(audit["actual_saved"],folder/"registered_views",render=True)
            require_views(actual,shared)
            first=read(checked(audit["exact_native_receipt"]))
            assert final_matches(first,actual)
            package,prep=capture(audit["actual_saved"],folder/"uniform_open",operation="normalize_opening")
            reviewed,peer=capture(package["anonymous"],folder/"packaged_reopen",render=True)
            require_views(reviewed,shared)
            assert final_matches(actual,reviewed) and portable(reviewed) and exact_rgb(actual,reviewed)
            pics=dict(slot=key,private_audit=audit_pin,candidate=package["anonymous"],
                       raw_view=pin(folder/"registered_views/RECEIPT.json"),prep=prep,reopen=peer,
                       renderer=proof,view_receipt=reviewed,source_effect_pixels_exact=True)
            pictures.append(pics)
            rows.append(dict(slot=key,artifact_status="independent_qualified_for_art_review",private_audit=audit_pin))
        except Exception:
            rows.append(dict(slot=key,artifact_status="saved_processing_failure",failure=traceback.format_exc()))
    if not pictures:
        return save(run/"RESULT.json",dict(status="no_anonymous_outputs",formal=pin(formal),cells=rows))
    review=PUBLIC/gen
    review.mkdir(parents=True,exist_ok=False)
    secrets.SystemRandom().shuffle(pictures)
    labels=[str(i+1) for i in range(len(pictures))]
    assets=[]
    for number,item in zip(labels,pictures,strict=True):
        dest=review/(number+".blend")
        with checked(item["candidate"]).open("rb") as src,dest.open("xb") as out:
            shutil.copyfileobj(src,out)
        public_pin=pin(dest)
        assert public_pin["sha256"]==item["candidate"]["sha256"]
        reopened,open_process=capture(public_pin,run/"anonymous_open"/number)
        assert portable(reopened) and final_matches(item["view_receipt"],reopened)
        item.update(anonymous_label=number,standalone=public_pin,actual_final_reopen=open_process)
        assets.append(dict(label=number,file=public_pin))
    frames=rendered_group(review,labels,frame_adapter(baseline),pictures)
    for item in pictures:
        item.pop("view_receipt")
    hidden=save(run/"BLIND_MAP.json",dict(status="awaiting_user_art_judgment",formal=pin(formal),cases=rows,
         label_to_real_slot={r["anonymous_label"]:r["slot"] for r in pictures},files=pictures))
    open_=save(review/"OPEN.json",dict(images=frames,blends=assets,
          instruction="请将每份与修前比较。外观选改善、相当或更差，再选愿意保留或不愿保留。蓝框指同角色参考眼，橙框指修整目标；并排图内每行机位、比例和光照固定。"))
    return save(run/"RESULT.json",dict(status="blind_package_sealed",formal=pin(formal),public=open_,private_mapping=hidden))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    args=ap.add_subparsers(dest="stage",required=True)
    args.add_parser("freeze")
    form=args.add_parser("review")
    form.add_argument("--formal",type=Path,required=True)
    form.add_argument("--generation",default="blind_001")
    opt=ap.parse_args()
    print(freeze() if opt.stage=="freeze" else render_review(opt.formal.resolve(),opt.generation))
