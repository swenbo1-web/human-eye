"""Create, independently qualify and seal the five Yanyite causes."""

import argparse
import json
from hashlib import sha256
import os
from pathlib import Path
import secrets
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw

HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/yanyite").resolve()
PRIVATE=ROOT/"private"
PUBLIC=ROOT/"public"
SOURCE=Path("D:/HumanEye/runs/M6-PLUGIN-REFERENCE-CONTOUR-011/fixtures/gen_002/published/ccfbf/current.blend")
SOURCE_SHA="91fa69bc6dc05fabae842c221f98d0803c2fbefad5d7d9ae69408a10033b2b05"
BLENDER=Path("D:/Tools/blender5.2/blender.exe")
CONTRACT="31c4804f833c107f0be186e3e7f9d11771e93cc9"


def pin(path):
    f=Path(path).resolve(strict=True)
    return dict(path=str(f),bytes=f.stat().st_size,sha256=sha256(f.read_bytes()).hexdigest())


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path,value):
    with Path(path).open("x",encoding="utf8",newline="\n") as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")
    return pin(path)


def worker(directory,source,action,spec,**options):
    directory.mkdir(parents=True,exist_ok=False)
    local=directory/"profile"
    local.mkdir()
    context={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
    for k in ("BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES","TEMP","TMP"):
        context[k]=str(local)
    initial=pin(source)
    request=save(directory/"REQUEST.json",dict(**spec,**options,input=initial,action=action))
    exe=[str(BLENDER),"--factory-startup","--disable-autoexec","-b","-t","2",initial["path"],
         "--python-exit-code","23","--python",str(HERE/"native_yanyite.py"),"--",request["path"]]
    started=perf_counter_ns()
    with (directory/"PROCESS.log").open("xb") as log:
        p=subprocess.Popen(exe,stdout=log,stderr=subprocess.STDOUT,cwd=directory,env=context,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            code=p.wait(timeout=150)
        except subprocess.TimeoutExpired:
            p.kill()
            code=p.wait(timeout=10)
    proof=save(directory/"PROCESS.json",dict(pid=p.pid,input=initial,exit_code=code,command=exe,
                 duration_ns=perf_counter_ns()-started,log=pin(directory/"PROCESS.log"),request=request))
    if code:
        raise RuntimeError(f"Independent Blender failed, see {proof['path']}")
    receipt=read(directory/"RESULT.json")
    assert receipt["pid"]==p.pid and receipt["source"]==pin(source)==initial
    return receipt,proof


def arrangement(initial):
    return {role:{k:side["setup"][k] for k in ("matrix_world","ortho_scale","resolution","name")}
            for role,side in initial["views"].items()}


def image(ref):
    with Image.open(ref["path"]) as f:
        return np.asarray(f.convert("RGB"))


def save_image_before(arr,where):
    with Path(where).open("xb") as f:
        Image.fromarray(arr).save(f,"PNG")
    with Image.open(where) as f:
        assert not f.info and np.array_equal(np.asarray(f),arr)
    return pin(where)


def completed_worker(directory, expected):
    path=directory/"PROCESS.json"
    if not path.is_file():
        return None
    process=read(path)
    if process["exit_code"]!=0:
        return None
    receipt=read(directory/"RESULT.json")
    assert process["input"]==receipt["source"]==pin(expected)
    assert process["pid"]==receipt["pid"]
    return receipt,pin(path)


def resume_worker(directory,source,action,spec,**options):
    for attempt in range(1,9):
        trial=directory if attempt==1 else directory.with_name(f"{directory.name}_recovery_{attempt-1:03}")
        if trial.exists():
            previous=completed_worker(trial,source)
            if previous:
                return previous
        else:
            return worker(trial,source,action,spec,**options)
    raise RuntimeError(f"Consuming only recorded completed outputs: no recoverable worker at {directory}")


def capture_suite(spec):
    assets={}
    records={}
    records_hash={}
    runs=[]
    masters={"geometry":(True,False,False),"normals":(False,True,False),
             "light":(False,False,True),"normal":(False,False,False),"mixed":(True,True,False),
             "reference":(False,False,False)}
    for role,toggles in masters.items():
        id_=spec["ids"][role]
        flags=dict(zip(("geometry_on","normals_on","light_on"),toggles,strict=True))
        dest=PUBLIC/id_/"current.blend" if role!="reference" else PUBLIC/"reference"/"reference.blend"
        build,p=resume_worker(PRIVATE/f"build_{id_}",SOURCE,"prepare",spec,destination=str(dest),**flags)
        readback,run=resume_worker(PRIVATE/f"read_{id_}",dest,"reopen",spec,repeat_reference=role=="reference")
        assert readback["source"]==build["facts"]["saved"] and readback["pid"]!=build["pid"]
        assets[role]=pin(dest)
        records[role]=readback["facts"]
        records_hash[role]=pin(Path(run["path"]).parent/"RESULT.json")
        runs.extend([p,run])
    assert len({read(run["path"])["pid"] for run in runs})==12
    return assets,records,records_hash,runs


def read_arrays(record):
    stamp=record["native"]
    assert pin(stamp["path"])==stamp
    with np.load(stamp["path"],allow_pickle=False) as n:
        return dict(n)


def angle(a,b):
    aa,bb=np.asarray(a),np.asarray(b)
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(aa,bb),axis=-1),np.sum(aa*bb,axis=-1)))


def visible_reference(current,base,camera):
    observed=[]
    for x,y in zip(base["views"][camera]["rays"],current["views"][camera]["rays"],strict=True):
        assert x["pixel"]==y["pixel"]
        if ("point_world" not in x or "point_world" not in y):
            continue
        observed.append(dict(pixel=x["pixel"],base_triangle=x["triangle"],current_triangle=y["triangle"],
             base_polygon=x["polygon"],current_polygon=y["polygon"],same_original_polygon=x["polygon"]==y["polygon"],
             reference_point=x["point_world"],current_point=y["point_world"],
             x_recession=float(x["point_world"][0]-y["point_world"][0]),
             geometric_angle=float(angle(x["geometry_normal"],y["geometry_normal"])),
             shading_angle=float(angle(x["shading_normal"],y["shading_normal"]))))
    return observed


def compare_pixels(earlier,later,rect):
    x0,y0,x1,y1=rect
    a,b=(x[y0:y1,x0:x1].astype(np.int16) for x in (earlier,later))
    change=b-a
    return dict(mean_absolute_rgb=float(np.abs(change).mean()),mean_rgb_signed=float(change.mean()),
                max_absolute_rgb=int(np.abs(change).max()),
                contrast_pixels_4=int((np.abs(change).max(axis=-1)>=4).sum()),
                contrast_pixels_10=int((np.abs(change).max(axis=-1)>=10).sum()))


def qualify(spec,records):
    reference=records["reference"]
    images={role:image(item["views"]["front"]["image"]) for role,item in records.items()}
    ref=images["reference"]
    sample=reference["views"]["front"]["center"]
    r=spec["analysis_half_window"]
    roi=[sample[0]-r,sample[1]-r,sample[0]+r,sample[1]+r]
    result={}
    match=read_arrays(reference)
    same=lambda a,b,key:np.array_equal(a[key],b[key])
    for role,values in records.items():
        saved=read_arrays(values)
        assert arrangement(values)==arrangement(reference)
        assert values["metadata"]==reference["metadata"]
        assert same(match,saved,"loops") and same(match,saved,"polys") and same(match,saved,"matrix_world")
        extra={}
        base_eye=visible_reference(values,reference,"front")
        extra["recessed_first_surface_samples"]=sum(p["x_recession"]>=spec["minimum_depth_world"] for p in base_eye)
        extra["shading_angle_above_cutoff_samples"]=sum(p["shading_angle"]>=spec["minimum_normal_angle_degrees"] for p in base_eye)
        same_positions=same(match,saved,"local")
        same_geom=all(same(match,saved,key) for key in ("triangles","world_triangle_normals","polygon_ids"))
        same_explicit=same(match,saved,"custom_encoded_corner")
        same_evaluated=same(match,saved,"evaluated_shading_corner")
        same_light=values["lights"]==reference["lights"]
        direct=np.linalg.norm(match["world"]-saved["world"],axis=1)
        if role in ("light","normal","reference","normals"):
            assert same_positions and same_geom
        if role in ("geometry","normal","reference","light"):
            assert same_explicit
        if role in ("normal","reference","light"):
            assert same_evaluated
        if role in ("geometry","normals","normal","reference","mixed"):
            assert same_light
        metrics=compare_pixels(ref,images[role],roi)
        flags=dict(above_surface_coverage=len(base_eye)>=spec["minimum_native_samples"],
                   actual_render_diff=(metrics["contrast_pixels_4"]>=spec["minimum_contrast_pixels"])
                   if role not in ("normal","reference") else metrics["max_absolute_rgb"]==0)
        if role in ("geometry","mixed"):
            flags["geometric_effect"]=not same_positions and extra["recessed_first_surface_samples"]>=spec["minimum_effect_samples"]
        if role in ("normals","mixed"):
            flags["explicit_shade_effect"]=not same_explicit and extra["shading_angle_above_cutoff_samples"]>=spec["minimum_effect_samples"]
        if role=="light":
            flags["actual_current_light_changed"]=not same_light
        result[role]=dict(status="pass" if all(flags.values()) else "fail",current_geometry_unchanged=same_positions,
              geometry_triangle_normals_unchanged=same_geom,
              abstract_custom_corner_stream_unchanged=same_explicit,
              current_decoded_shading_unchanged=same_evaluated,actual_lights_unchanged=same_light,
              affected_native_vertices=int((direct>0).sum()),max_depth_world=float(direct.max()),
              rgb=metrics,independently_reopened_first_hits=base_eye,
              oblique_first_hits=visible_reference(values,reference,"oblique"),flags=flags,**extra)
    mix=read_arrays(records["mixed"])
    g=read_arrays(records["geometry"])
    cross_geometry=compare_pixels(images["normals"],images["mixed"],roi)
    cross_normals=compare_pixels(images["geometry"],images["mixed"],roi)
    assert same(mix,g,"local") and same(mix,g,"world_triangle_normals")
    assert not same(mix,g,"custom_encoded_corner") and not same(mix,g,"evaluated_shading_corner")
    mixed=dict(two_effects=all(c["contrast_pixels_4"]>=spec["minimum_mixed_separate_pixels"]
                              for c in (cross_geometry,cross_normals)),
              adding_geometry_to_same_normal_design=cross_geometry,
              adding_custom_shading_with_same_geometry=cross_normals)
    return result,mixed,roi


def publish(spec,assets,data,truth_pin):
    ref=data["reference"]
    before=image(ref["views"]["front"]["image"])
    image_ready=save_image_before(before,PUBLIC/"reference"/"front.png")
    guide=Image.fromarray(before)
    drawing=ImageDraw.Draw(guide)
    x,y=ref["views"]["front"]["center"]
    drawing.rounded_rectangle((x-48,y-41,x+48,y+43),radius=10,outline=(247,176,45),width=3)
    with (PUBLIC/"guide.png").open("xb") as f:
        guide.save(f,"PNG")
    guide_pin=pin(PUBLIC/"guide.png")
    cameras=arrangement(ref)
    front=cameras["front"]
    slots=[]
    for role in ("geometry","normals","light","normal","mixed"):
        current=assets[role]
        subject=dict(id=spec["ids"][role],current=current,reference=assets["reference"],
              current_blend=current,reference_blend=assets["reference"],
              subject_name=data[role]["subject"],reference_subject_name=ref["subject"],
              camera=front,views=cameras,pixels=ref["views"]["front"]["pixels"],
              region={"pixels":ref["views"]["front"]["pixels"],"label":"marked under-eye patch"},
              guide=guide_pin,reference_image=image_ready)
        slots.append(subject)
    return save(PUBLIC/"PUBLIC.json",dict(status="ready",family_id="yanyite",fixture_family="yanyite",
                 slots=sorted(slots,key=lambda x:x["id"]),common_settings=dict(
                    renderer="BLENDER_EEVEE",evaluated_native_geometry_required=True,
                    subject_source="current and same-pose approved reference",view_roles=list(cameras))))


def main(recipe):
    began=perf_counter_ns()
    PRIVATE.mkdir(parents=True,exist_ok=True)
    PUBLIC.mkdir(parents=True,exist_ok=True)
    spec=read(recipe)
    source=pin(SOURCE)
    assert source["sha256"]==SOURCE_SHA
    design=PRIVATE/"DESIGN.json"
    code=[pin(HERE/"prepare_yanyite.py"),pin(HERE/"native_yanyite.py")]
    if design.exists():
        locked=pin(design)
        initial=read(design)
        spec["ids"]=initial["parameters"]["ids"]
        assert initial["recipe"]==pin(recipe) and initial["parameters"]==spec and initial["source"]==source
        for index in range(1,10):
            receipt=PRIVATE/f"RECOVERY_{index:03}.json"
            if not receipt.exists():
                save(receipt,dict(original_design=locked,source_code=code,
                     change="Recovery of local Blender serialization or validation; the locked physical input design is preserved."))
                break
    else:
        spec["ids"]={role:"p"+secrets.token_hex(6) for role in ("reference","geometry","normals","light","normal","mixed")}
        locked=save(design,dict(contract=CONTRACT,source=source,recipe=pin(recipe),parameters=spec,source_code=code))
    assets,records,hashes,processes=capture_suite(spec)
    derived,mixed,window=qualify(spec,records)
    earlier=image(records["reference"]["views"]["front"]["image"])
    repeat=image(pin(Path(hashes["reference"]["path"]).parent/"repeat.png"))
    exact=bool(np.array_equal(earlier,repeat))
    required=[v["status"]=="pass" for k,v in derived.items() if k!="reference"]
    overall=all(required) and mixed["two_effects"] and exact
    truth=save(PRIVATE/"TRUTH.json",dict(status="pass" if overall else "fail",contract=CONTRACT,design=locked,
         fixture_family="yanyite",actual=derived,mixed_cross_conditional=mixed,analysis_window=window,
         role_identities=spec["ids"],inputs=assets,
         original_mesh_pin=source,readback=hashes,repeat_reference_true_rgb_exact=exact))
    public=publish(spec,assets,records,truth) if overall else None
    return save(PRIVATE/"RESULT.json",dict(status="pass" if overall else "fixture_prerequisite_failed",
         independent_truth=truth,models=0,public=public,processes=processes,wall_ns=perf_counter_ns()-began))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recipe",type=Path,required=True)
    print(main(p.parse_args().recipe))
