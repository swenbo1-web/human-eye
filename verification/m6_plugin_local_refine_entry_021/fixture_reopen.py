"""Run independent Blender reopen proof and make fixed-camera before/after boards."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import os
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw

from fixture_register import HERE, ROOT, BLENDER, pin, read, save

FIXTURE=ROOT/"fixture"


def capture(source, folder, key_name=None):
    source=Path(source).resolve(strict=True)
    if not source.is_relative_to(ROOT):
        raise ValueError("Independent reopen requires this batch's isolated source")
    folder.mkdir(parents=True,exist_ok=False)
    initial=pin(source)
    request=folder/"REQUEST.json"
    job=save(request,{"input":initial,"render":True,"exercise_key":key_name})
    profile=folder/"profile"
    profile.mkdir()
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_", "BLENDERMCP_","PYTHON"))}
    for k in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TEMP","TMP"):
        env[k]=str(profile)
    command=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","-t","2",initial["path"],
             "--python-exit-code","21","--python",str(HERE/"fixture_native.py"),"--",str(request)]
    started=perf_counter_ns()
    log=folder/"BLENDER.log"
    with log.open("xb") as f:
        child=subprocess.Popen(command,cwd=folder,env=env,stdout=f,stderr=subprocess.STDOUT,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            rc=child.wait(timeout=180)
        except subprocess.TimeoutExpired:
            child.kill()
            rc=child.wait(timeout=10)
    unchanged=(pin(source)==initial)
    process=save(folder/"PROCESS.json",{"pid":child.pid,"duration_ns":perf_counter_ns()-started,"exit_code":rc,
           "request":job,"argv":command,"inspector":pin(HERE/"fixture_native.py"),"source_unchanged":unchanged,"log":pin(log),"blender":pin(BLENDER)})
    native=folder/"NATIVE_REOPEN.json"
    if rc or not native.exists():
        raise ValueError(f"Independent Blender inspection failed, see {log}")
    actual=read(native)
    if actual["pid"]!=child.pid or actual["input"]!=initial or not unchanged:
        raise ValueError("Private source or captured reopen changed")
    return actual,process


def angles(a,b):
    a,b=(np.asarray(x,dtype=np.float64) for x in (a,b))
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),np.einsum("ij,ij->i",a,b)))


def prove_before(folder):
    actual,process=capture(FIXTURE/"before.blend",folder)
    evidence=read(FIXTURE/"REGISTRATION_EVIDENCE.json")
    scope=read(FIXTURE/"REGISTRATION.json")
    with np.load(evidence["evidence_of_coverage"]["arrays"]["path"],allow_pickle=False) as historic, np.load(
                 actual["mesh_input_arrays"]["path"],allow_pickle=False) as current:
        equal=(set(historic.files)==set(current.files)
               and all(np.array_equal(historic[k],current[k]) for k in historic.files))
    if not equal or actual["saved_source_object"]!=scope["object_name"] or actual["registered_frame"]!=scope["frame"] or (
            actual["meters_per_scene_unit"]!=scope["units_m"] or actual["key_blocks"]):
        raise ValueError("Frozen fixture is not the same actually rendered posed source")
    return save(folder/"BEFORE_QUALIFIED.json",{"status":"pass","actual_source":pin(folder/"NATIVE_REOPEN.json"),
                "process":process,"historical_arrays_exact":equal,"qualified_registration":pin(FIXTURE/"REGISTRATION.json")})


def compare_images(before, after, review_folder):
    facts={}
    names={"portrait":"Full face","target_angle":"Oblique detail","front":"Front detail"}
    for view in ("front","target_angle","portrait"):
        l,r=(item["views"][view] for item in (before,after))
        stable_keys=("world_camera","scale","resolution","target_crop","style")
        if any(l[key]!=r[key] for key in stable_keys):
            raise ValueError("Independent comparison camera or render settings changed")
        image=[]
        for entry in (l,r):
            with Image.open(entry["image"]["path"]) as raw:
                full=raw.convert("RGB")
                if view!="portrait":
                    full=full.crop(tuple(entry["target_crop"]))
                image.append(full)
        full=(view=="portrait")
        board=Image.new("RGB",(image[0].width*2,image[0].height + 36),(242,242,242))
        labels=ImageDraw.Draw(board)
        for i,im in enumerate(image):
            labels.text((i*im.width + 8,10),("Before","Saved candidate")[i]+ "  /  "+names[view],fill=(24,24,24))
            board.paste(im,(i*im.width,36))
        out=review_folder/f"{view}_comparison.png"
        with out.open("xb") as f:
            board.save(f,format="PNG")
        changed=(np.asarray(image[0])!=np.asarray(image[1])).any(axis=2)
        facts[view]={"comparison":pin(out),"before":l["image"],"after":r["image"],"crop_used":not full,
                     "paired_changed_rgb_pixels":int(changed.sum()),"paired_pixel_count":int(changed.size)}
    return facts


def source_digest(*arrays):
    """Independently serialize the negotiated dtype, shape and values for product parity."""
    out=hashlib.sha256()
    for array in arrays:
        out.update(str((array.dtype.str,array.shape)).encode("ascii"))
        out.update(array.tobytes(order="C"))
    return out.hexdigest()


def compare(before_folder, delivery, selected, owner_pid):
    source=selected["path"]
    before=read(before_folder/"NATIVE_REOPEN.json")
    gate=read(before_folder/"BEFORE_QUALIFIED.json")
    if gate["status"]!="pass" or gate["actual_source"]!=pin(before_folder/"NATIVE_REOPEN.json"):
        raise ValueError("Independent baseline was not qualified")
    scope=read(FIXTURE/"REGISTRATION.json")
    after,reopen_process=capture(source,delivery,selected["layer"])
    checks={"independent_process":after["pid"] not in {before["pid"],owner_pid},
            "same_source_object":after["saved_source_object"]==before["saved_source_object"],
            "same_unit_and_frame":(after["registered_frame"],after["meters_per_scene_unit"])==(scope["frame"],scope["units_m"]),
            "named_editable_shape_layer":bool(len(after["key_blocks"])==2
                                         and after["key_blocks"][0]["name"]=="Basis"
                                         and after["key_blocks"][1]["relative_to"]=="Basis"
                                         and after["key_blocks"][1]["value"]>0
                                         and after["key_blocks"][1]["vertex_group"]==""),
            "native_commit_saved_copy_identity":selected["status"]=="saved" and selected["saved_sha256"]==after["input"]["sha256"]
                    and selected["bytes"]==after["input"]["bytes"],
            "unrelated_unsaved_scene_note_preserved": "he_021_unsaved_note" not in before["scene_custom_properties"]
                    and after["scene_custom_properties"].get("he_021_unsaved_note")=="retain-unrelated-work",
            "selected_named_layer":len(after["key_blocks"])==2 and after["key_blocks"][1]["name"]==selected["layer"]}

    exercise=after["independent_editable_key_check"]
    checks["editable_value_zero_restores_original_and_reenable_restores_candidate"]=bool(
        exercise and exercise["zero_weight_geometry_sha256"]==before["evaluated_geometry_sha256"]
        and exercise["restored_geometry_exact"] and exercise["key"]==selected["layer"])
    checks["all_unrelated_object_state_preserved"]=after["scene_objects"]==before["scene_objects"]
    before_labels,after_labels=before["mesh_functional_state"],after["mesh_functional_state"]
    checks["functional_scene_labels_other_than_refine_layer_preserved"]={
        k:v for k,v in before_labels.items() if k!="shape_keys"}=={k:v for k,v in after_labels.items() if k!="shape_keys"}

    with np.load(before["mesh_input_arrays"]["path"],allow_pickle=False) as base, np.load(
                 after["mesh_input_arrays"]["path"],allow_pickle=False) as native, np.load(
                 after["key_coordinates"]["path"],allow_pickle=False) as key_arrays:
        order=("points","base","native_triangles","triangle_loops","native_polygons",
               "evaluated_corner_normals","authored_corner_normals","matrix_world")
        from_before=source_digest(*(base[k] for k in order))
        from_delivery=source_digest(*(native[k] for k in order))
        checks["matches_reviewed_candidate_digest"]=from_delivery==selected["evaluated_geometry_sha256"]
        checks["matches_review_bound_baseline_digest"]=from_before==selected["base_geometry_sha256"]
        stable={k:bool(np.array_equal(base[k],native[k])) for k in base.files
                if k not in {"points","evaluated_corner_normals"}}
        checks["authored_mesh_and_corner_ids_exact"]=all(stable.values())
        d=(native["points"].astype(np.float64)-base["points"]) @ base["matrix_world"][:3,:3].T
        d *= scope["units_m"]
        displacement=np.linalg.norm(d,axis=1)
        moved=displacement>0
        checks["nonzero_directionally_outward_on_actual_evaluation"]=bool(moved.any() and np.all(
            d[moved] @ np.asarray(scope["view_direction_outward"])>0))
        key_coords=key_arrays["key_coordinates"]
        checks["matches_reviewed_named_key_digest"]=len(key_coords)==2 and source_digest(key_coords[1])==selected[
            "shape_key_coordinate_sha256"]
        if len(key_coords)==2:
            checks["writable_layer_reproduces_actual_persisted_deformation"]=bool(np.array_equal(
                key_coords[0],base["base"]) and np.array_equal(key_coords[1],native["points"]))
        loops=base["triangle_loops"]
        source=np.full(len(base["evaluated_corner_normals"]),-1,dtype=np.int64)
        source[loops.ravel()]=base["native_triangles"].ravel()
        normals=angles(base["evaluated_corner_normals"],native["evaluated_corner_normals"])
        delta_normal=np.any(base["evaluated_corner_normals"]!=native["evaluated_corner_normals"],axis=1)
        cases={**scope["hard_regions"],"allowed_transition":scope["transition_vertices"]}
        editable=set(scope["transition_vertices"])
        cases["outside_allowed_transition"]=[v for v in range(len(d)) if v not in editable]
        region_checks={}
        for name,region in cases.items():
            ids=np.asarray(region)
            corner_ids=(source>=0)&np.isin(source,ids)
            region_checks[name]={"vertex_count":len(region),"changed_evaluated_positions":int(moved[ids].sum()),
                                 "max_displacement_mm":float(displacement[ids].max(initial=0)*1e3),
                                 "changed_evaluated_corners":int(delta_normal[corner_ids].sum()),
                                 "max_evaluated_corner_angle_delta_degrees":float(normals[corner_ids].max(initial=0))}
        still=np.zeros(len(source),dtype=bool)
        still[source>=0]=~moved[source[source>=0]]
        checks["hard_and_unbound_positions_exact"]=all(region_checks[k]["changed_evaluated_positions"]==0
                       for k in ("lower_lid","contralateral_eye","outside_allowed_transition"))
        surface={"stable_native_arrays":stable,"moved_vertices":int(moved.sum()),
                 "touched_triangle_count":int(moved[base["native_triangles"]].any(axis=1).sum()),
                 "max_displacement_mm":float(displacement.max()*1e3),
                 "protected_scope":region_checks,"changed_normals_on_stationary_source_vertices":int(
                     np.unique(source[still&delta_normal]).size),
                 "max_angle_on_stationary_source_vertices":float(normals[still&delta_normal].max(initial=0))}
    left,right=(item["base_survey"]["native"]["path"] for item in (before,after))
    with np.load(left,allow_pickle=False) as l, np.load(right,allow_pickle=False) as r:
        source_appearance={name:bool(np.array_equal(l[name],r[name])) for name in l.files if name in r.files}
    checks["base_uv_and_native_appearance_arrays_preserved"]=(bool(source_appearance) and all(source_appearance.values()))
    try:
        images=compare_images(before,after,delivery)
    except (ValueError, OSError) as e:
        images={"error":str(e)}
    checks["same_camera_views"]=not bool(images.get("error"))
    confirmed=[passed for passed in checks.values() if passed is not None]
    proof={"status":"pass" if all(confirmed) else "fail","checks":checks,"evaluated_surface":surface,
           "editable_key_in_memory_recheck":exercise, "native_and_uv_arrays":source_appearance,"rendered_comparison":images,
           "changed_scene_objects_on_saved_copy": [
               row for row in after["scene_objects"] if row not in before["scene_objects"]],
           "before":pin(before_folder/"NATIVE_REOPEN.json"),"reopened":pin(delivery/"NATIVE_REOPEN.json"),
           "actual_saved_blend":after["input"],"reopen_process":reopen_process}
    return save(delivery/"INDEPENDENT_DELIVERY.json",proof)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("before","delivery"))
    p.add_argument("--label",type=str,required=True)
    p.add_argument("--receipt",type=Path,help="Exact selected native commit result JSON body")
    p.add_argument("--before",type=Path,default=FIXTURE/"before_002")
    p.add_argument("--owner-pid",type=int)
    args=p.parse_args()
    if not args.label.isascii() or not args.label.replace("_","").isalnum():
        raise ValueError("Independent label must be a short local filename")
    target=FIXTURE/args.label
    if args.stage=="before":
        print(prove_before(target))
    else:
        if args.receipt is None or args.owner_pid is None:
            p.error("--receipt and --owner-pid are required for an independent delivery proof")
        print(compare(args.before,target,read(args.receipt),args.owner_pid))
