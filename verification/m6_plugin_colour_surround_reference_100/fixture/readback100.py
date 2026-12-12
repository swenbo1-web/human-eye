"""Independently pin, cold-open and re-score the actual ordinary colour draft."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from time import perf_counter
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from freeze100 import exact, read, pin, rgb, save, ROOT, ART
from score100 import region
from compare100 import exact_stats
from run100 import BLENDER


def stamp(row):
    return pin(exact({key:row[key] for key in ("path","bytes","sha256")}))


def ordinary(slot):
    done=read(slot/"RESULT.json")
    case=done["case"]
    box=done["actual_box"]
    selection=read(exact(done["assessment"]))["value"]
    forecast=selection.get("surround_reference")
    review=read(exact(done["view"]))["value"]
    preview=read(exact(done["preview"]))["value"]
    ref=review["preview_ref"]
    assert preview["preview_ref"]==ref
    if "delivery" in done:
        assert done["ordinary_verified"]
        active=stamp(done["delivery"])
        description="ordinary_saved_file"
    else:
        assert done["native_unchanged"] and done["status"]=="trial_reverted"
        binding=read(exact(done.get("active_clone") or done["active_QA_readback"]))
        assert binding["preview_ref"]==ref and binding["kind"]=="qa_only_reviewed_live_preview"
        active=stamp(binding["copy"])
        description="engineering_active_clone_before_confirmed_revert"
        before=read(slot/"NATIVE_BEFORE.json")["response"]
        after=next(p for p in (slot/"AFTER_ACTUAL_REVERT.json",slot/"NATIVE_AFTER_REVERT.json") if p.is_file())
        assert before==read(after)["response"]
    return {"case":case,"box":box,"active_or_saved_file":active,"ordinary_role":description,
            "assessment":selection,"forecast":forecast,"review_photos":review["originals_delivery"]["files"],
            "ordinary_result":pin(slot/"RESULT.json"),"preview_ref":ref}


def job_at(slot,prepared):
    scope=prepared["case"]
    origin=ROOT/"fixture/release_001/PUBLIC.json" if scope!="holdout" else ART/"holdout_001_corrected/PUBLIC.json"
    entry=read(origin)["cases"][scope]
    assert slot.is_relative_to(ROOT/"consumer") or read(slot/"RESULT.json")["asset"]["sha256"]==entry["blend"]["sha256"]
    view=next(label for label,row in entry["views"].items()
              if row["file"]["sha256"]==prepared["assessment"]["selection"]["photo_sha256"])
    allowed=("object_name","blend","native","frame","units_m","material_slot","writable_faces","protected_faces",
             "uv_map","views")
    public={key:entry[key] for key in allowed}
    public["colour_source"]={"current":entry["colour_source"]["current"],
        "reference":{"image":entry["colour_source"]["reference"]["image"]}}
    assert Path(prepared["active_or_saved_file"]["path"]).resolve(strict=True).is_relative_to(slot)
    return {"case":scope,"ordinary_role":prepared["ordinary_role"],"scope":public,"box":prepared["box"],
            "selected_view":view,"active_or_saved_file":prepared["active_or_saved_file"]}


def execute(slot,folder,prepared):
    job=job_at(slot,prepared)
    folder.mkdir()
    request=folder/"JOB.json"
    save(request,job)
    with tempfile.TemporaryDirectory(dir=folder,prefix="cold_profile_") as profile:
        env={**os.environ,**{k:profile for k in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES",
                                                "BLENDER_USER_EXTENSIONS","TEMP","TMP")}}
        args=[str(BLENDER),"--background","--factory-startup","--disable-autoexec","--threads","2",
              "--python-exit-code","7","--python",str(HERE/"cold100.py"),"--",str(request),str(folder/"OUTPUT")]
        start=perf_counter()
        with (folder/"COLD.log").open("xb") as stdout:
            child=subprocess.Popen(args,env=env,stdout=stdout,stderr=subprocess.STDOUT)
            try:
                code=child.wait(240)
            except subprocess.TimeoutExpired:
                child.kill()
                code=child.wait(15)
        wall=perf_counter()-start
    process={"owned_renderer_pid":child.pid,"argv":args,"wall_s":wall,"exit_code":code,
             "background_profile_removed":not Path(profile).exists(),"reaped":child.poll() is not None}
    save(folder/"PROCESS.json",process)
    assert not code and process["reaped"] and process["background_profile_removed"],process


def evidence(files,role,slot):
    source,=[item for item in files if item["role"]==role]
    picture=stamp(source)
    assert Path(picture["path"]).resolve().is_relative_to(slot/"delivery")
    image=rgb(Path(picture["path"]))
    assert image.shape==(1440,1440,3)
    return image,picture


def masks(shape,box,selected):
    all_pixels=np.ones(shape,dtype=bool)
    if not selected:
        return {"whole":all_pixels}
    inside=np.zeros(shape,dtype=bool)
    inside[box["y1"]:box["y2"],box["x1"]:box["x2"]]=True
    return {"whole":all_pixels,"inside_box":inside,"outside_box":~inside}


def assess(slot,folder,prepared):
    started=perf_counter()
    native=read(folder/"OUTPUT/NATIVE.json")
    job=read(exact(native["readback_job"]))
    assert job==job_at(slot,prepared)
    box=job["box"]
    forecast=prepared["forecast"]
    material=native["physical_restoration"]
    footprint=prepared["assessment"]["footprint"]
    proposed={tuple(row["texel_top_left"]):row["native_faces"] for row in footprint["proposed"]}
    actual={(x,1023-y) for x,y in material["actually_restored_every_authorized_owner"]}
    assert actual==set(proposed)
    assert set(material["per_slot_actual_delivery"][0]["actual_native_assignments"])==set(
        face for owners in proposed.values() for face in owners)
    assert material["primary_texture_changed_pixels"]==footprint["atlas_differing_texels"]
    assert len(material["remaining_texels_with_native_owners"])==footprint["unchanged_atlas_difference_texels"]
    assert material["proven_boundary_violation_count"]==0
    if forecast:
        assert forecast["status"]=="measured" and forecast["selected_photo_box"]==box
        assert forecast["selected_photo_role"]==job["selected_view"]
        assert forecast["material"]["proposed_texels"]==len(actual)
        assert forecast["material"]["verified_outside_selection_texel_writes_in_candidate"]==0
    scored={}
    for role in ("front","oblique"):
        cold={name:rgb(exact(native["original_photographs"][phase][role]["file"]))
              for name,phase in (("source","off"),("candidate","on"),("registered_reference","registered_reference"))}
        captures={}
        proposal_files={}
        if forecast:
            wire=forecast["views"][role]
            for name,pixels in cold.items():
                view,picture=evidence(forecast["originals_delivery"]["files"],role+"_"+name,slot)
                assert np.array_equal(pixels,view) and wire["rgb_sha256"][name]==sha256(view.tobytes()).hexdigest()
                proposal_files[name]=picture
        for frame,reference in (("before","source"),("preview","candidate")):
            entry=("target_angle" if role=="oblique" else role)+"_"+frame
            view,picture=evidence(prepared["review_photos"],entry,slot)
            assert np.array_equal(view,cold[reference])
            captures[frame]=picture
        if prepared["case"]!="shared":
            healthy=read(ROOT/"fixture/release_001/PUBLIC.json")["cases"]["healthy"]["views"][role]["file"]
            assert np.array_equal(rgb(exact(healthy)),cold["registered_reference"])
        area_rows={}
        for name,mask in masks(cold["source"].shape[:2],box,role==job["selected_view"]).items():
            stats,witness=region(cold["source"],cold["candidate"],cold["registered_reference"],mask)
            if forecast:
                exact_stats(stats,wire["regions"][name])
            area_rows[name]={"readback":stats,"examples":witness}
        if forecast and wire["witness"]:
            seen=wire["witness"]
            x,y=seen["xy_top_left"]
            for label,px in cold.items():
                assert px[y,x].tolist()==seen[label+"_rgb8"]
            assert seen["region"]==("outside_box" if job["selected_view"]==role else "whole")
            assert masks(cold["source"].shape[:2],box,role==job["selected_view"])[seen["region"]][y,x]
            d=[abs(c-r)-abs(b-r) for c,b,r in zip(seen["candidate_rgb8"],seen["source_rgb8"],
                                                   seen["registered_reference_rgb8"],strict=True)]
            assert d==seen["reference_error_delta_rgb8"]
        scored[role]={"all_views_decoded_and_matched":True,"cold_recomputed_deviations":area_rows,
           "registered_reference_equals_separately_hidden_healthy":True if prepared["case"]!="shared" else None,
           "actual_trial":captures,"actual_prediction":proposal_files}
    outside={}
    for mode in ("zero_bounces","base_only"):
        role=job["selected_view"]
        pre,post=(rgb(exact(native["original_photographs"][mode+"_"+p][role]["file"])) for p in ("off","on"))
        mask=masks(pre.shape[:2],box,True)["outside_box"]
        outside[mode]=int((np.any(pre!=post,axis=-1)&mask).sum())
    response={"actual_ordinary_result":prepared["ordinary_result"],"ordinary_role":prepared["ordinary_role"],
        "active_or_saved_file":prepared["active_or_saved_file"],"preview_ref":prepared["preview_ref"],
        "cold_geometry_and_pixel_proof":pin(folder/"OUTPUT/NATIVE.json"),"renderer_lifecycle":pin(folder/"PROCESS.json"),
        "case":prepared["case"],"forecast_present":bool(forecast),"native_changed":len(actual),
        "unchanged":footprint["unchanged_atlas_difference_texels"],"all_actual_owners_inside":True,
        "shared":native["other_user_uv_and_render"],"zero_bounce_and_base_only_outside":outside,
        "camera_readback":scored,"same_state_and_active_layer_pixels_exact":native["on_off_on_pixels_exact"],
        "native_reopen_and_render_wall_s":read(folder/"PROCESS.json")["wall_s"],"independent_image_score_wall_s":perf_counter()-started}
    dest=folder/"COLD_CHECK.json"
    save(dest,response)
    selected=scored[job["selected_view"]]["cold_recomputed_deviations"]["outside_box"]["readback"]
    print(pin(dest),selected,outside,response["native_reopen_and_render_wall_s"],response["native_changed"],flush=True)


if __name__=="__main__":
    cli=ArgumentParser()
    cli.add_argument("slot")
    cli.add_argument("output")
    cli.add_argument("--score-only",action="store_true")
    args=cli.parse_args()
    slot=(ROOT/"engineering"/args.slot).resolve(strict=True)
    folder=(ROOT/"fixture"/args.output).resolve()
    assert slot.is_relative_to(ROOT/"engineering") and folder.parent==ROOT/"fixture"
    prepared=ordinary(slot)
    if not args.score_only:
        execute(slot,folder,prepared)
    assess(slot,folder,prepared)
