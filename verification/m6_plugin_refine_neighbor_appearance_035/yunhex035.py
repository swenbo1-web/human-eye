"""Freeze and qualify original-resolution appearance controls from the accepted 019 Yunhex archive."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_last_stroke_review_031"))
from reopened_views031 import BLENDER, checked, launch, need, pin, read, write


RUN = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-NEIGHBOR-APPEARANCE-035")
OUT = RUN/"yunhex_001"
SOURCE = RUN.with_name("M6-PLUGIN-EYE-FIRST-REPLY-019")/"fixtures/yunhex/run_003"
PRIOR_TOOLS = HERE.parent/"m6_plugin_eye_first_reply_019/fixtures/yunhex"
ARRAY_TOOLS = HERE.parent/"m6_plugin_eye_cause_018/fixtures/yanyite/native_yanyite.py"
CONTRACT = "beec38305:docs/M6_PLUGIN_REFINE_NEIGHBOR_APPEARANCE_035_TASK.md"
STATES = {"normal":"normal","normal_only":"normal_only","lighting_only":"light_only","occluded":"occlusion"}
VIEWS = {"front":"Camera 01","oblique":"Camera 02"}
SURFACE_KEYS=("local","world","triangles","triangle_loops","polygon_ids","loops","matrix_world","uv_0",
              "edges","polys","world_triangle_normals")


def array_source(record):
    with np.load(checked(record),allow_pickle=False) as source:
        return dict(source)


def facts(row):
    authored = read(checked(row["save"]))
    reopened = read(checked(row["read"]))
    tables = reopened["facts"]
    need(authored["pid"]!=reopened["pid"] and authored["facts"]["saved"]==tables["reopened"]==reopened["source"],
         "019 actual source write and independent reopen do not share immutable bytes")
    checked(tables["reopened"])
    checked(tables["native"])
    process = Path(row["read"]["path"]).with_name("PROCESS.json")
    actual = read(process)
    need(actual["pid"]==reopened["pid"] and actual["returncode"]==0,"Archived 019 readback did not finish successfully")
    request_path=Path(row["save"]["path"]).with_name("REQUEST.json")
    request=read(request_path)
    return {"saved_blend":tables["reopened"],"native_arrays":tables["native"],
            "save_receipt":row["save"],"independent_read_receipt":row["read"],"independent_process":pin(process),
            "independent_pid":reopened["pid"],"author_pid":authored["pid"],"state_author_request":pin(request_path),
            "lights":tables["lights"],"textures":tables["textures"],"object_names":tables["object_names"],
            "condition_flags":{f:request[f] for f in ("normal_on","light_on","geometry_on","occluded","prune_hidden")},
            "material_names":tables["material_names"],"views":tables["views"],
            "declared_still_read_only_in_035":True}


def freeze(output):
    recipe = read(SOURCE/"FREEZE.json")
    approved = read(SOURCE/"TRUTH.json")
    need(recipe["slots"]==approved["slots"],"019 frozen slot order differs from readback")
    truth_links={row["key"]: row for row in approved["saved_and_readback"]}
    role_ids={role: ident for ident,role in recipe["slots"]}
    inputs={role:facts(truth_links[role_ids[old]]) for role,old in STATES.items()}
    reference=facts(truth_links["reference"])
    base=array_source(inputs["normal"]["native_arrays"])
    origref=array_source(reference["native_arrays"])
    need(all(np.array_equal(base[k],origref[k]) for k in SURFACE_KEYS)
         and reference["lights"]==inputs["normal"]["lights"] and reference["textures"]==inputs["normal"]["textures"],
         "Normal control lost same accepted Yunhex geometry, packed shader inputs or pose")
    equivalents={}
    for role, row in inputs.items():
        alternate=array_source(row["native_arrays"])
        matches={key:np.array_equal(base[key],alternate[key]) for key in SURFACE_KEYS}
        equivalents[role]=matches
        flags=row["condition_flags"]
        need(flags["normal_on"]==(role=="normal_only") and flags["light_on"]==(role=="lighting_only")
              and flags["occluded"]==(role=="occluded") and flags["prune_hidden"]==(role=="occluded")
              and not flags["geometry_on"],"019 retained role does not match its original actual writer")
        if role != "occluded":
            need(all(matches.values()) and row["textures"]==inputs["normal"]["textures"],
                 "A nominally same-surface appearance state has stale geometry, pose, topology or material inputs")
    dose=array_source(inputs["normal_only"]["native_arrays"])
    changed=np.any(dose["custom_encoded_corner"]!=base["custom_encoded_corner"],axis=1)
    need(changed.any(),"Controlled authored normals did not differ")
    other=array_source(inputs["lighting_only"]["native_arrays"])
    need(np.array_equal(other["custom_encoded_corner"],base["custom_encoded_corner"])
              and np.array_equal(other["evaluated_shading_corner"],base["evaluated_shading_corner"]),
         "Lighting-only changed the underlying authored shading field")
    a=base["world_shading_corner"][changed]
    b=dose["world_shading_corner"][changed]
    angles=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),np.einsum("ij,ij->i",a,b)))
    normal_lamps=inputs["normal"]["lights"]
    light_lamps=inputs["lighting_only"]["lights"]
    need(normal_lamps==inputs["normal_only"]["lights"]==inputs["occluded"]["lights"]
         and set(normal_lamps)==set(light_lamps)
         and [name for name in normal_lamps if normal_lamps[name]!=light_lamps[name]]==["Light 03"]
         and normal_lamps["Light 03"]["world"]==light_lamps["Light 03"]["world"],
         "One authored light energy may change, without changing position or direction")
    windows={}
    for view,camera_name in VIEWS.items():
        row=reference["views"][view]
        center=row["center"]
        x,y=center
        box=approved["lighting_followup_detail"][view]["xyxy_half_open"]
        need(box==[x-12,y-7,x+13,y+8],"The older lighting follow-up does not pin a 25x15 native cheek window")
        sparse=[sample for sample in row["hits"] if sample["pixel"]==center]
        need(len(sparse)==1 and sparse[0]["first_object"]=="Subject","Old accepted center lost independent cheek source")
        for item in inputs.values():
            view_data=item["views"][view]
            need(view_data["camera"]==row["camera"] and view_data["center"]==center
                          and view_data["pixels"]==row["pixels"],"Old camera, dimensions or anchor pixels differ")
            checked(view_data["image"])
        anchor=sparse[0]
        windows[view]={"camera_name":camera_name,"camera":row["camera"],"rect_xyxy_half_open":box,
                       "native_pixels":(box[2]-box[0])*(box[3]-box[1]),
                       "source_subject":"Subject","anchor_triangle":anchor["triangle"],"anchor_polygon":anchor["polygon"],
                       "anchor_source_corners":anchor["corners"],"anchor_pixel":center,
                       "approved_window_rule":"Retained 019 cheek lighting observation window, not selected from 035 colors."}
    normal_lamp=normal_lamps["Light 03"]["energy"]
    changed_lamp=light_lamps["Light 03"]["energy"]
    for entry in inputs.values():
        entry["views"]={view:{field:body[field] for field in ("camera","center","hits","image")}
                        for view,body in entry["views"].items()}
    output.mkdir(parents=True,exist_ok=False)
    write(output/"FROZEN.json",{"contract":CONTRACT,"019_freeze":pin(SOURCE/"FREEZE.json"),
          "019_truth":pin(SOURCE/"TRUTH.json"),"normal_matches_approved_native":True,
          "approved_original_same_pose_reference":reference["saved_blend"],
          "approved_native_reference":reference["native_arrays"],
          "original_native_recipe":pin(checked(recipe["native_script"])),"native_array_extractor":pin(ARRAY_TOOLS),
          "states":inputs,"prior_same_coordinate_and_topology_checks":equivalents,"windows":windows,
          "doses":{"normal_original_nominal_max_degrees":62.,"authored_corners_changed":int(changed.sum()),
                   "authored_corners_total":int(len(changed)),"same_coordinate_count":int(len(base["world"])),
                   "actual_shading_angle_degrees_in_changed_rows":{"max":float(angles.max()),
                      "median":float(np.median(angles))},"light_spot_energy_baseline":normal_lamp,
                   "light_spot_energy_control":changed_lamp,"light_relative_energy":changed_lamp/normal_lamp,
                   "occlusion": "Original public pruned skin under real separate Layer foreground. No substitution of its source IDs."},
          "channel_measure":"per-pixel maximum absolute change over native 8-bit RGB",
          "thresholds_rgb8":[1,2,4,8],"reminder_rule":"A full 3 by 3 at >=4 and above both true repeat-noise floors within same-face paired evidence",
          "subpixels_xy":[[.5,.5],[.05,.05],[.95,.05],[.05,.95],[.95,.95]],"layer_depth_agreement_m":2e-6,
          "colors_decoded_to_freeze":0,"writes_or_model_calls":0})


def capture_states(plan,output):
    frozen=read(plan)
    output.mkdir(parents=True,exist_ok=False)
    receipts={}
    for role,state in frozen["states"].items():
        where=output/role
        started=perf_counter_ns()
        try:
            job={"case":role,"delivery":state["saved_blend"],"worker":pin(HERE/"yunhex035_native.py"),
                 "expected":state,"freeze":pin(plan),"windows":frozen["windows"],"subpixels":frozen["subpixels_xy"],
                 "depth_eps_m":frozen["layer_depth_agreement_m"],"extractor":frozen["native_array_extractor"]}
            native,process=launch(job,role,where,BLENDER.resolve(strict=True),90.)
            need(native["pid"] not in (state["independent_pid"],state["author_pid"]), "True repeat uses prior PID")
            receipts[role]={"status":"captured","native":pin(where/"REOPEN.json"),"process":process}
        except Exception:
            receipts[role]={"status":"failed","failure":traceback.format_exc(),
                   "process":pin(where/"PROCESS.json") if (where/"PROCESS.json").is_file() else None}
        receipts[role]["total_ns"]=perf_counter_ns()-started
    write(output/"RESULT.json",{"status":"captured" if all(x["status"]=="captured" for x in receipts.values()) else "partial",
            "freeze":pin(plan),"states":receipts,"models":0,"blend_saves":0})


def compare_repeat(source,repeated):
    from PIL import Image
    a,b=checked(source),checked(repeated)
    start=perf_counter_ns()
    with Image.open(a) as left, Image.open(b) as right:
        x=np.asarray(left.convert("RGB"),dtype=np.uint8)
        y=np.asarray(right.convert("RGB"),dtype=np.uint8)
        mode_pair=(left.mode,right.mode)
    decoded_at=perf_counter_ns()
    need(x.shape==y.shape==(648,648,3),"Native 019 images do not share original 648 square RGB layout")
    z=np.abs(x.astype(np.int16)-y.astype(np.int16)).max(axis=2)
    return {"archived_png":source,"new_native_repeat_png":repeated,
            "byte_exact":source["sha256"]==repeated["sha256"],"decoded_rgb_exact":not z.any(),
            "native_pixels_changed":int(np.count_nonzero(z)),"rgb8_max_delta":int(z.max()),
            "mode_pair":mode_pair,"decode_ns":decoded_at-start,"delta_calculation_ns":perf_counter_ns()-decoded_at}


def build_controls(plan,capture,output):
    begun=perf_counter_ns()
    frozen=read(plan)
    observed=read(capture/"RESULT.json")
    output.mkdir(parents=True,exist_ok=False)
    inputs=frozen["states"]
    reports={}
    for name,state in observed["states"].items():
        if state["status"]!="captured":
            reports[name]=state
            continue
        actual=read(checked(state["native"]))
        need(actual["geometry_identity"]["all_arrays_exact"] and actual["same_input_on_disk"]
              and actual["frozen_inputs"]==observed["freeze"],"Native receipt identity drift")
        reports[name]={"status":"captured","same_native":actual["geometry_identity"],"views":{
             view:{**record,
                   "repeat":compare_repeat(inputs[name]["views"][view]["image"],record["rendered_png"])}
             for view,record in actual["views"].items()}}
    controls={"same_state":"normal","normal_only":"normal_only","lighting_only":"lighting_only","occluded":"occluded"}
    base=array_source(inputs["normal"]["native_arrays"])
    groups=output/"metadata.npz"
    with groups.open("xb") as stream:
        np.savez_compressed(stream,triangles=base["triangles"],moved=np.zeros(len(base["world"]),dtype=bool),
                           writable=np.zeros(len(base["world"]),dtype=bool),protected=np.zeros(len(base["world"]),dtype=bool))
    rows=[]
    for condition,other in controls.items():
        entry={"condition":condition,"before":"normal","after":other,"status":"missing_source","views":{}}
        if reports["normal"]["status"]=="captured" and reports[other]["status"]=="captured":
            folder=output/condition
            folder.mkdir()
            entry["status"]="capture_ready"
            for view in VIEWS:
                a=reports["normal"]["views"][view]
                b=reports[other]["views"][view]
                with np.load(checked(a["witness"]),allow_pickle=False) as x, np.load(checked(b["witness"]),allow_pickle=False) as y:
                    need(np.array_equal(x["xy"],y["xy"]) and (len(x["xy"]),x["hits"].shape[1])==(375,5),
                         "Independent actual ray denominators differ")
                    p=folder/(view+".npz")
                    with p.open("xb") as stream:
                        np.savez_compressed(stream,xy=x["xy"],before_hits=x["hits"],after_hits=y["hits"],
                            before_owners=x["owners"],after_owners=y["owners"],
                            before_polygons=x["polygons"],after_polygons=y["polygons"],
                            before_depth_m=x["scene_depth_m"],after_depth_m=y["scene_depth_m"])
                    entry["views"][view]={"correspondence":pin(p),"before_png":a["repeat"]["archived_png"],
                       "after_png":b["repeat"]["archived_png"],"before_repeat_png":a["rendered_png"],
                       "after_repeat_png":b["rendered_png"],"before_owner_counts":a["owners"],
                       "after_owner_counts":b["owners"],"registered_pixels":len(x["xy"]),
                       "physics_scope":"Zero Yunhex geometry edits and zero writable mesh/point IDs in this held-out display control."}
        rows.append(entry)
    write(output/"INDEX.json",{"status":"ready_for_read_only_scoring","capture":pin(capture/"RESULT.json"),
             "frozen":pin(plan),"states":reports,"input_arrays":pin(groups),"controls":rows,
             "postprocess_total_ns":perf_counter_ns()-begun,"zero_model_or_blend_writes":True})


def ancillary_differences(a,b):
    import struct

    def chunks(path):
        encoded=checked(path).read_bytes()
        result=[]
        cursor=8
        while cursor<len(encoded):
            length,kind=struct.unpack_from(">I4s",encoded,cursor)
            end=cursor+12+length
            need(end<=len(encoded),"Malformed actual original PNG")
            result.append((kind.decode("ascii"),encoded[cursor+8:cursor+8+length]))
            cursor=end
        return result

    amin,bmin=chunks(a),chunks(b)
    return [key for key in dict(amin+bmin)
            if [b for n,b in amin if n==key] != [b for n,b in bmin if n==key]]


def score_controls(plan,source,output):
    from appearance035 import score_view

    sampled=perf_counter_ns()
    recipe=read(plan)
    source_file=source/"INDEX.json"
    assembled=read(source_file)
    masks=array_source(assembled["input_arrays"])
    output.mkdir(parents=True,exist_ok=False)
    records={}
    for state,entry in assembled["states"].items():
        if entry["status"]!="captured":
            records[state]={"status":entry["status"]}
            continue
        records[state]={}
        for view,state_view in entry["views"].items():
            repeat=state_view["repeat"]
            records[state][view]={**repeat,"differing_png_chunk_types":
                ancillary_differences(repeat["archived_png"],repeat["new_native_repeat_png"])}
    cases={}
    for control in assembled["controls"]:
        condition=control["condition"]
        if control["status"]!="capture_ready":
            cases[condition]={"status":control["status"]}
            continue
        cases[condition]={}
        for view,entry in control["views"].items():
            window=recipe["windows"][view]
            x0,y0,x1,y1=window["rect_xyxy_half_open"]
            width,height=window["camera"]["resolution"]
            roi=np.zeros((height,width),dtype=bool)
            roi[y0:y1,x0:x1]=True
            given={key:checked(entry[key]) for key in ("before_png","after_png","before_repeat_png","after_repeat_png")}
            result=score_view(given.pop("before_png"),given.pop("after_png"),checked(entry["correspondence"]),
                              **masks,roi_mask=roi,condition=condition,**given)
            where=output/(condition+"_"+view+".json")
            write(where,{**result,"actual_ray_pair":entry,"frozen_roi":window})
            cases[condition][view]={"status":result["status"],"raw_score":pin(where),
                "reads":result["scope_and_coverage"],"local_rule":result["local_rule"],"costs":result["work"]}
    write(output/"RESULT.json",{"status":"scored","controls":pin(source_file),"precolor_freeze":pin(plan),
        "same_state_archive_replays":records,"case_results":cases,"separate_blender_required":False,
        "read_only":True,"model_sessions":0,"native_blend_writes":0,
        "postprocess_wall_ns":perf_counter_ns()-sampled})


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("freeze","capture","controls","score"))
    p.add_argument("--root",type=Path,default=OUT)
    p.add_argument("--capture-name",default="capture_001")
    p.add_argument("--controls-name",default="controls")
    p.add_argument("--score-name",default="score_001")
    a=p.parse_args()
    root=a.root.resolve()
    need(root.is_relative_to(RUN.resolve()),"Yunhex derived evidence must stay in this private 035 run")
    if a.mode=="freeze":
        freeze(root)
    elif a.mode=="capture":
        capture_states(root/"FROZEN.json",root/a.capture_name)
    elif a.mode=="controls":
        build_controls(root/"FROZEN.json",root/a.capture_name,root/a.controls_name)
    else:
        score_controls(root/"FROZEN.json",root/a.controls_name,root/a.score_name)
