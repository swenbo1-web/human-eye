"""Freeze the Yunhex state family, its measured causes and visible native evidence."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
import argparse
import os
import json
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/fixtures/yunhex")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
SOURCE = Path("D:/codex data/2026-10-02/fps-blender-models/Yunhex/outputs/Yunhex_Appearance.blend")
SOURCE_SHA = "f25116e94a56018afa97f2f3bd12307934b4103d972526a329f5ca3c36d48b3f"
CONTRACT = "472bf1bb28a3484e0ac582e5bb375b293e75cc69"
SLOTS = [("w731d6830", "mixed"),("w2c01d5a4", "geometry"),("w3f2ddbb1", "normal_only"),
         ("wabb70f62", "light_only"),("w4e1ac09b", "normal"),("w908a616c", "occlusion")]
THRESHOLD_RGB8_RMS = 1.4
THRESHOLD_CHANGED_PIXELS = 150


def pin(path):
    path=Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        h=file_digest(stream,"sha256").hexdigest()
    return {"path":str(path),"bytes":path.stat().st_size,"sha256":h}


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, body):
    with Path(path).open("x",encoding="utf8",newline="\n") as stream:
        json.dump(body,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")
    return pin(path)


def native(folder, artifact, **config):
    folder.mkdir(parents=True,exist_ok=False)
    profile=folder/"profile"
    profile.mkdir()
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
    env.update({key:str(profile) for key in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES",
                                            "BLENDER_USER_EXTENSIONS","TEMP","TMP")})
    request=write(folder/"REQUEST.json", {"input":pin(artifact), **config})
    command=[str(BLENDER),"--background","--factory-startup","--disable-autoexec",str(artifact),"--threads","2",
             "--python-exit-code","1","--python",str(HERE/"native_yunhex.py"),"--",request["path"]]
    start=perf_counter_ns()
    with (folder/"BLENDER.log").open("xb") as stream:
        child=subprocess.Popen(command,env=env,cwd=folder,stdout=stream,stderr=subprocess.STDOUT,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            code=child.wait(timeout=180)
        except subprocess.TimeoutExpired:
            child.kill()
            code=child.wait(timeout=10)
    write(folder/"PROCESS.json", {"pid":child.pid,"returncode":code,"request":request,"argv":command,
                                 "wall_ns":perf_counter_ns()-start,"log":pin(folder/"BLENDER.log")})
    if code:
        raise ValueError(f"Native Yunhex operation failed, see {folder / 'BLENDER.log'}")
    raw=read(folder/"RESULT.json")
    if raw["pid"]!=child.pid:
        raise ValueError("Native Yunhex process identity not confirmed")
    return raw


def seed():
    intro=RAW/"source"
    intro.mkdir(exist_ok=True)
    approved=intro/"accepted.blend"
    original=pin(SOURCE)
    if (original["sha256"],original["bytes"])!=(SOURCE_SHA,11841644):
        raise ValueError("Original Yunhex bytes differ from contract")
    result=native(intro/"build",SOURCE,action="seed",destination=str(approved))
    if pin(SOURCE)!=original:
        raise ValueError("Original source changed")
    return result


def image(receipt):
    with Image.open(receipt["image"]["path"]) as opened:
        return np.asarray(opened.convert("RGB")).copy()


def vectors(receipt):
    with np.load(receipt["facts"]["native"]["path"],allow_pickle=False) as data:
        return {key:data[key] for key in data.files}


def paired_pixels(current, approved):
    comparisons={}
    for tag, ref in approved["facts"]["views"].items():
        obs=current["facts"]["views"][tag]
        if ref["camera"]!=obs["camera"] or ref["pixels"]!=obs["pixels"]:
            raise ValueError("Registered cameras or pixels differ")
        x,y=ref["center"]
        diff=image(obs).astype(float)-image(ref)
        roi=diff[y-29:y+30,x-36:x+37]
        comparisons[tag]={"full_changed":int(np.any(diff!=0,axis=2).sum()),
                          "eye_roi_changed":int(np.any(roi!=0,axis=2).sum()),
                          "eye_roi_rms_rgb8":float(np.sqrt(np.mean(roi*roi)))}
    return comparisons


def notable(report):
    return all(r["eye_roi_changed"]>=THRESHOLD_CHANGED_PIXELS and r["eye_roi_rms_rgb8"]>=THRESHOLD_RGB8_RMS
               for r in report.values())


def native_differences(a,b):
    arrays_a,arrays_b=vectors(a),vectors(b)
    if arrays_a.keys()!=arrays_b.keys():
        raise ValueError("Unexpected native layer or UV list drift")
    same={key:np.array_equal(values,arrays_b[key]) for key,values in arrays_a.items()}
    match={key for key in same if key not in {"world","local","world_triangle_normals","evaluated_shading_corner",
                                               "world_shading_corner","custom_encoded_corner"}}
    if not all(same[key] for key in match) or a["facts"]["textures"]!=b["facts"]["textures"]:
        raise ValueError("Scene geometry identity, UV, or packed shader texture changed")
    return {"same":same,"moved_vertices":int(np.any(arrays_a["world"]!=arrays_b["world"],axis=1).sum()),
            "changed_authored_corners":int(np.any(arrays_a["custom_encoded_corner"]!=arrays_b["custom_encoded_corner"],axis=1).sum()),
            "changed_geometric_normals":int(np.any(arrays_a["world_triangle_normals"]!=arrays_b["world_triangle_normals"],axis=1).sum()),
            "changed_lamps":[name for name,value in a["facts"]["lights"].items() if value!=b["facts"]["lights"][name]]}


def matched(a,b):
    conclusion={}
    for view,ref in b["facts"]["views"].items():
        now=a["facts"]["views"][view]
        deltas=[x["depth"]-y["depth"] for x,y in zip(now["hits"],ref["hits"])
                if x.get("corners") and x["corners"]==y.get("corners")]
        conclusion[view]={"paired_native_rows":len(deltas),"positive_depth_rows":sum(v>2e-5 for v in deltas),
                          "signed_view_depth_m":deltas,"first_hit_objects":[x["first_object"] for x in now["hits"]]}
    return conclusion


def occlusion(visible, approved, full, other):
    if any(x["first_object"]!="Layer" for receipt in (visible,approved,full,other)
           for view in receipt["facts"]["views"].values() for x in view["hits"]):
        raise ValueError("Not all registered rays physically hit the independent foreground first")
    fullv,altv,publicv=(vectors(e)["world"] for e in (full,other,visible))
    moved=np.any(fullv!=altv,axis=1)
    visible_coords=set(map(tuple,publicv))
    if not moved.any() or any(tuple(x) in visible_coords for candidate in (fullv,altv) for x in candidate[moved]):
        raise ValueError("Public geometry still exposes independent hidden changes")
    compare={label:paired_pixels(row,visible) for label,row in (("baseline",full),("alternate",other),("approved",approved))}
    private_worlds=paired_pixels(other,full)
    if (any(v["full_changed"] for v in private_worlds.values()) or
            any(v["eye_roi_changed"] for result in compare.values() for v in result.values()) or
            any(v["full_changed"] for v in compare["approved"].values())):
        raise ValueError(f"Occluded source could alter visible or released evidence: {private_worlds} {compare}")
    return {"removed_source_vertices":len(fullv)-len(publicv),"private_alternate_changed_hidden_vertices":int(moved.sum()),
            "all_nine_native_camera_rays_foreground_on_both_views":True,"private_world_full_frame_comparison":private_worlds,
            "public_source_pruning_rgb_check":compare,
            "public_and_original_frame_may_differ_outside_registered_mask_due_to_mesh_reconstruction":True}


def guide(path, view):
    image_data=Image.fromarray(image(view))
    x,y=view["center"]
    ImageDraw.Draw(image_data).rectangle((x-39,y-28,x+39,y+28),outline=(251,158,29),width=3)
    image_data.save(path)
    return pin(path)


def light_detail(current, approved):
    current_views=current["facts"]["views"]
    ref_views=approved["facts"]["views"]
    tests={}
    for key, v in current_views.items():
        final, start=image(ref_views[key]),image(v)
        cross=np.array_equal(image(v["other_lighting"]),final) and np.array_equal(image(ref_views[key]["other_lighting"]),start)
        if not cross:
            raise ValueError("Independent native lighting crossover did not reproduce both observation surfaces exactly")
        x,y=v["center"]
        bounds=[x-12,y-7,x+13,y+8]
        sample=lambda f:f[bounds[1]:bounds[3],bounds[0]:bounds[2]].mean(axis=(0,1)).tolist()
        tests[key]={"reference_rig_brighter_in_central_under_eye_patch":sample(final),
                    "current_rig_same_patch":sample(start),"xyxy_half_open":bounds,"registered_center_pixel":[x,y],
                    "question_fragment":"请看正面登记框中央、眼睑下方那一小片皮肤。保持当前表面，只换用参照灯光，它相对当前灯光下看起来有什么局部变化？",
                    "accepted_observation":"同一片皮肤用参照灯光后更亮；应能在登记框中央、眼睑下方指出实际亮斑或局部提亮。",
                    "pixel_bbox_full_xyxy":bounds,
                    "registered_same_surface_with_approved_light_actual_png":v["other_lighting"]["image"],
                    "registered_same_surface_with_current_light_actual_png":v["image"],
                    "exact_reciprocal_cross_light_swap":cross}
        if np.mean(sample(final))<=np.mean(sample(start))+1.:
            raise ValueError("No visible brighter localized detail at the precommitted eye center")
    return tests


def batch(generation, prior=None):
    start=perf_counter_ns()
    private=RAW/generation
    public=private/"public"
    public.mkdir(parents=True,exist_ok=False)
    basis=RAW/"source/accepted.blend"
    proof=read(RAW/"source/build/RESULT.json")
    if pin(basis)!=proof["facts"]["saved"]:
        raise ValueError("Accepted neutral seed identity differs")
    write(private/"FREEZE.json",{"contract":CONTRACT,"neutral_basis":pin(basis),"source":pin(SOURCE),
                                 "carried_prior": None if prior is None else pin(RAW/prior/"FREEZE.json"),
                                 "native_script":pin(HERE/"native_yunhex.py"),"batch_script":pin(__file__),"slots":SLOTS,
                                 "minimum_rgb8_rms_each_view":THRESHOLD_RGB8_RMS,"minimum_changed_eye_pixels":THRESHOLD_CHANGED_PIXELS})
    role_by_id=dict(SLOTS)
    paths={case:public/case/"current.blend" for case,_ in SLOTS}
    paths.update(reference=public/"reference/approved.blend",visible=public/"comparison/approved.blend",
                 full=private/"custody/full.blend",counter=private/"custody/other.blend")
    roles=dict(role_by_id,reference="normal",visible="occlusion",full="occlusion",counter="occlusion")
    roots={key:RAW/prior if prior and role not in {"mixed","normal_only"} else private for key,role in roles.items()}
    for key, where in roots.items():
        if where != private:
            paths[key] = Path(read(where/f"save_{key}/RESULT.json")["facts"]["saved"]["path"])

    def author(key,role):
        return native(private/f"save_{key}",basis,action="condition",destination=str(paths[key]),
                      geometry_on=role in {"mixed","geometry"} or key=="counter",normal_on=role in {"mixed","normal_only"},
                      light_on=role=="light_only",occluded=role=="occlusion",prune_hidden=role=="occlusion" and key not in {"full","counter"},
                      hidden_counterfactual=key=="counter")

    carried = {key for key,row in roots.items() if row != private}
    saves={key:read(roots[key]/f"save_{key}/RESULT.json") for key in carried}
    reread={key:read(roots[key]/f"read_{key}/RESULT.json") for key in carried}
    with ThreadPoolExecutor(max_workers=2) as pool:
        saves.update({key:f.result() for key,f in [(k,pool.submit(author,k,r)) for k,r in roles.items() if k not in carried]})
    with ThreadPoolExecutor(max_workers=2) as pool:
        reread.update({key:f.result() for key,f in [(k,pool.submit(native,private/f"read_{k}",p,action="readback",
                      swap_light=roles[k]=="light_only" or k=="reference")) for k,p in paths.items() if k not in carried]})
    for key in paths:
        if (reread[key]["facts"]["reopened"]!=saves[key]["facts"]["saved"] or reread[key]["pid"]==saves[key]["pid"]
                or reread[key]["facts"]["reopened"]!=pin(paths[key])):
            raise ValueError("Disk identity or independent real Blender reopen missing")

    ref=reread["reference"]
    mixed,geom,normal,light,keep,occ=[reread[key] for key,_ in SLOTS]
    tests={key:{"native":native_differences(a,ref),"appearance":paired_pixels(a,ref),"source_registration":matched(a,ref)}
           for key,a in (("mixed",mixed),("geometry",geom),("normal_only",normal),("light_only",light),("normal",keep))}
    def test(key):
        return tests[key]["native"]
    onlyg,onlyn,onlyl,mix=test("geometry"),test("normal_only"),test("light_only"),test("mixed")
    if not (onlyg["moved_vertices"]>0 and onlyg["changed_geometric_normals"]>0 and onlyg["changed_authored_corners"]==0
            and onlyn["moved_vertices"]==0 and onlyn["changed_geometric_normals"]==0 and onlyn["changed_authored_corners"]>0
            and all(onlyl["same"].values()) and onlyl["changed_lamps"]==["Light 03"] and
            not any(t["changed_lamps"] for t in (onlyg,onlyn,mix)) and all(test("normal")["same"].values())):
        raise ValueError("One supposed isolated cause changed the wrong native component")
    if not all(notable(tests[key]["appearance"]) for key in ("geometry","normal_only","light_only")):
        raise ValueError(f"A native cause fails the preregistered rendered eye-effect floor: {tests}")
    if any(r["full_changed"] for r in tests["normal"]["appearance"].values()):
        raise ValueError("Normal reproduce control does not match baseline")
    if any(v[view]["paired_native_rows"]<3 for v in (x["source_registration"] for x in tests.values()) for view in v):
        raise ValueError("Insufficient matched native eye rays")
    counterfactuals={"mixed_versus_same_geometry_normal_unchanged":paired_pixels(mixed,geom),
                     "mixed_versus_same_authored_normal_geometry_unchanged":paired_pixels(mixed,normal)}
    match_mixed_geo=native_differences(mixed,geom)
    match_mixed_normal=native_differences(mixed,normal)
    if not (match_mixed_geo["same"]["world"] and match_mixed_normal["same"]["custom_encoded_corner"] and
            all(notable(v) for v in counterfactuals.values())):
        raise ValueError("Same-geometry/same-authored-design counterfactual failed")
    obscure=occlusion(occ,reread["visible"],reread["full"],reread["counter"])
    detail=light_detail(light,ref)
    report=write(private/"TRUTH.json",{"status":"pass","slots":SLOTS,"native":tests,"paired_mixed_counterfactuals":counterfactuals,
                 "occlusion":obscure,"lighting_followup_detail":detail,"independent_source_seed":pin(RAW/"source/build/RESULT.json"),
                 "saved_and_readback":[{"key":key,"save":pin(roots[key]/f"save_{key}/RESULT.json"),
                                        "read":pin(roots[key]/f"read_{key}/RESULT.json"),"unchanged_from_previous_generation":key in carried} for key in paths],
                 "end_to_end_wall_ns":perf_counter_ns()-start,"models":0})
    slots=[]
    for case,role in SLOTS:
        expected="visible" if role=="occlusion" else "reference"
        views=reread[expected]["facts"]["views"]
        current,approved=pin(paths[case]),pin(paths[expected])
        guide_path=public/case/"guide.png"
        guide_path.parent.mkdir(exist_ok=True)
        slot={"id":case,"current_blend":current,"reference_blend":approved,"current":current,"reference":approved,
              "subject_name":"Subject","reference_subject_name":"Subject","camera":views["front"]["camera"],
              "views":{tag:data["camera"] for tag,data in views.items()},"pixels":views["front"]["pixels"],
              "region":{"pixels":views["front"]["pixels"],"pixels_by_view":{t:d["pixels"] for t,d in views.items()}},
              "guide":guide(guide_path,views["front"])}
        slots.append(slot)
    print(write(public/"PUBLIC.json",{"status":"ready","family_id":"yunhex","contract":CONTRACT,"slots":slots,
                                      "pair_orders":["BA","AB","BA","AB","BA","AB"],"light_first_purpose":"appearance"}),report,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--seed",action="store_true")
    parser.add_argument("--generation")
    parser.add_argument("--prior")
    args=parser.parse_args()
    if args.seed:
        print(seed(),flush=True)
    elif args.generation:
        batch(args.generation,args.prior)
    else:
        parser.error("choose --seed or a new --generation")
