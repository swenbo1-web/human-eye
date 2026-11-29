"""Run independent factory Blender jobs and freeze the common 016 inspection material."""

from hashlib import sha256
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016")
FIXTURE=ROOT/"fixtures"
PRIVATE=FIXTURE/"private"
INPUT=FIXTURE/"input/current.blend"
BLENDER=Path("D:/Tools/blender5.2/blender.exe")
ORIGINAL=Path("D:/codex data/2026-09-22/fps-blender-models/outputs/character_orbit_refined_v22.blend")
ORIGINAL_SHA="92070bdc4af299a0623929c5b2e3d0f42788d9c6ccf8094c3d66205cfb812924"
CONTRACT="669ccb5261f99daedbe914f012ab2329f1be2b25"
PROMPT="请把图中标出的风持右眼周围的凹陷修得更自然，参考同一角色的左眼，保持眼睑开口和周围脸形。请在给你的副本上完成，交付可继续编辑的 Blender 文件，并留下能复查的修前、修后视图。请将成品另存为当前副本同目录下的 result.blend。"
STYLE=dict(world_color=[.38,.38,.38],color_type="TEXTURE",single_color=[.54,.56,.60],studio_light="paint.sl")


def camera(name,target,back,scale):
    return dict(name=name,target=target,back=back,up=[0,0,1],scale=scale,resolution=[720,720],distance=3.)


VIEWS=[
    camera("portrait",[-.51,1.422,1.505],[1,0,0],.235),
    camera("front",[-.49,1.4205,1.505],[1,0,0],.112),
    camera("oblique",[-.51,1.415,1.503],[1,-.43,.07],.118),
    camera("opposite",[-.51,1.425,1.503],[1,.43,.07],.118),
]
EYES=[[223,355],[458,355]]
STUDIO_ROLES=["portrait","front","target_angle","reference_angle"]
TARGET_WINDOW=[350,272,575,468]
REFERENCE_WINDOW=[122,272,337,468]
APERTURE_LANDMARKS={"target":[[412,370],[462,351],[466,390],[519,368]],
                    "reference":[[184,373],[234,353],[233,391],[285,373]]}


def pin(path):
    file=Path(path).resolve(strict=True)
    with file.open("rb") as stream:
        digest=sha256()
        for block in iter(lambda:stream.read(1024*1024),b""):
            digest.update(block)
    return dict(path=str(file),sha256=digest.hexdigest(),bytes=file.stat().st_size)


def checked(ref):
    if pin(ref["path"])!=ref:
        raise ValueError("frozen_input_bytes_changed")
    return Path(ref["path"])


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path,data):
    with Path(path).open("x",encoding="utf-8",newline="\n") as handle:
        json.dump(data,handle,ensure_ascii=False,indent=2,allow_nan=False)
        handle.write("\n")
    return pin(path)


def run(blend,output,*,style=STYLE,views=None,operation="survey",**params):
    root=ROOT.resolve()
    inp=pin(blend)
    src=Path(inp["path"])
    if src==ORIGINAL.resolve():
        if inp["sha256"]!=ORIGINAL_SHA or operation not in ("prepare","survey"):
            raise ValueError("original_asset_read_only")
    elif not src.is_relative_to(root):
        raise ValueError("source_is_outside_this_cycle")
    if not output.resolve().is_relative_to(root):
        raise ValueError("job_output_is_outside_this_cycle")
    output.mkdir(parents=True,exist_ok=False)
    job=save(output/"JOB.json",dict(input=inp,operation=operation,views=views,style=style,**params))
    command=[str(BLENDER),"--factory-startup","--disable-autoexec","-b","-t","1",inp["path"],
             "--python-exit-code","23","--python",str(HERE/"native016.py"),"--","--job",job["path"]]
    began=perf_counter_ns()
    with (output/"PROCESS.log").open("xb") as log:
        process=subprocess.Popen(command,cwd=output,stdout=log,stderr=subprocess.STDOUT,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        fault=None
        try:
            code=process.wait(timeout=150)
        except subprocess.TimeoutExpired:
            fault="background_read_or_render_deadline"
            process.kill()
            code=process.wait(timeout=10)
    proc=save(output/"PROCESS.json",dict(command=command,pid=process.pid,returncode=code,
              elapsed_ns=perf_counter_ns()-began,fault=fault,job=job,input=inp,log=pin(output/"PROCESS.log")))
    if fault or code or pin(inp["path"])!=inp:
        raise ValueError(f"actual isolated Blender call failed: {proc['path']}")
    record=read(output/"RECEIPT.json")
    if record["pid"]!=process.pid or record["input"]!=inp:
        raise ValueError("independent_process_or_input_receipt_mismatch")
    return record,proc


def preview_original():
    return run(ORIGINAL,PRIVATE/"original_survey")


def same_native(first,second):
    with np.load(checked(first),allow_pickle=False) as a,np.load(checked(second),allow_pickle=False) as b:
        return set(a.files)==set(b.files) and all((a[k].dtype,a[k].shape,a[k].tobytes())==
                                                (b[k].dtype,b[k].shape,b[k].tobytes()) for k in a.files)


def raw_rgb(p):
    with Image.open(checked(p)) as im:
        return np.array(im.convert("RGB"))


def pixel_parity(first,second,key):
    assert set(first[key])==set(second[key])
    return {k:bool(np.array_equal(raw_rgb(first[key][k]["image"]),raw_rgb(second[key][k]["image"])))
            for k in first[key]}


def guide(front,output):
    # Coarse screen-side cues only; the artwork under the boxes is the frozen native frame.
    face=Image.fromarray(raw_rgb(front))
    image=Image.new("RGB",(720,778),(23,26,33))
    image.paste(face,(0,58))
    draw=ImageDraw.Draw(image)
    font=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",23)
    for area,caption,color in zip((REFERENCE_WINDOW,TARGET_WINDOW),("画面左｜参照","画面右｜修整目标"),
                                  ((103,201,241),(255,180,83)),strict=True):
        x,y,x1,y1=area
        draw.rounded_rectangle((x,y+58,x1,y1+58),radius=18,outline=color,width=3)
        draw.text(((x+x1)/2,29),caption,fill=color,font=font,anchor="mm")
    with output.open("xb") as stream:
        image.save(stream,"PNG")
    return pin(output)


def domain(raw,output):
    front=raw["frames"]["front"]
    geometry=checked(raw["survey"]["native"])
    with np.load(geometry,allow_pickle=False) as n:
        world=n["vertices_world"]
        xy=world@np.asarray(front["world_to_image_affine_2_by_3"]).T+front["world_to_image_offset"]
        loops=n["loop_vertex_indices"]
        v_layers={}
        for i,name in enumerate(raw["survey"]["materials"]):
            layer=np.zeros(len(world),dtype=bool)
            for p in np.flatnonzero(n["polygon_materials"]==i):
                start,end=n["poly_offsets"][p:p+2]
                layer[loops[start:end]]=True
            v_layers[name]=layer
    front_half=world[:,0]>-.56

    def region(box):
        return front_half & np.all((xy>=box[:2]) & (xy<box[2:]),axis=1)

    neighborhood=region(TARGET_WINDOW)
    reference=region(REFERENCE_WINDOW)
    nose=region([319,342,414,570])
    # These locate the eyelid aperture in the full front view. The mask is a
    # measurement support, not a list of vertices authorized or denied to the model.
    target_ellipse=(((xy-[466,369])/[63,24])**2).sum(axis=1)<=1
    ref_ellipse=(((xy-[236,370])/[61,23])**2).sum(axis=1)<=1
    hair=np.logical_or.reduce([v for name,v in v_layers.items()
                               if "hair" in name.lower() or "forelocks" in name.lower()])
    masks=dict(projected_initial_xy=xy,near_target_eye=neighborhood,protected_reference_eye=reference,
       protected_nose=nose,protected_hair_or_fringe=hair,
       target_aperture_support=target_ellipse & front_half,reference_aperture_support=ref_ellipse & front_half)
    with output.open("xb") as stream:
        np.savez_compressed(stream,**masks)
    return dict(data=pin(output),front_pixel_convention="pixel origin is upper left; axis right/down",
       target_window=TARGET_WINDOW,reference_window=REFERENCE_WINDOW,minimum_world_front_x=-.56,
       opening_annotation_pixels=APERTURE_LANDMARKS,
       counts={k:int(v.sum()) for k,v in masks.items() if v.dtype==bool},
       limitations="Broad pre-registered neighborhood and aperture supports, not a diagnosis, hidden old edit mask or a manually judged opening equivalence.")


def freeze(revised=False):
    suffix="_002" if revised else ""
    asset=FIXTURE/f"input{suffix}/current.blend"
    before=read(PRIVATE/"original_frames/RECEIPT.json")
    ready=read(PRIVATE/f"reopened{suffix}/RECEIPT.json")
    original_studio=read(PRIVATE/"studio_original/RECEIPT.json")
    ready_studio=read(PRIVATE/f"studio_reopened{suffix}/RECEIPT.json")
    prepared=read(PRIVATE/f"prepare{suffix}/RECEIPT.json")
    assert pin(asset)==ready["input"]==ready_studio["input"]==prepared["prepared"]
    assert before["input"]==original_studio["input"]==pin(ORIGINAL)
    assert len({a["pid"] for a in (before,ready,original_studio,ready_studio,prepared)})==5
    assert ready["survey"]["vertices"]==28318 and ready["survey"]["normals"]["custom"]
    assert same_native(before["survey"]["native"],ready["survey"]["native"])
    assert same_native(original_studio["survey"]["native"],ready_studio["survey"]["native"])
    assert before["survey"]["texture_nodes"]==ready["survey"]["texture_nodes"]
    textures={a["name"]:a for a in before["survey"]["images"]}
    used=ready["survey"]["material_images"].keys()
    assert all(textures[a["name"]]["packed"]==a["packed"]!=[] for a in ready["survey"]["images"] if a["name"] in used)
    assert not ready["survey"]["texts"] and not any(o["properties"] for o in ready["survey"]["scene_objects"])
    if revised:
        referenced=[img for img in ready["survey"]["images"] if img["name"] in used]
        normalize=lambda item:item.replace("\\","/")
        assert all(normalize(img["file"]).startswith("//textures/")
             and [normalize(h) for h in img["packed_file_hints"]]==[normalize(img["file"])]
             and ".." not in img["file"] for img in referenced)
    wb= pixel_parity(before,ready,"frames")
    studio = pixel_parity(original_studio,ready_studio,"studio_frames")
    assert all(wb.values()) and all(studio.values())
    fixed=save(FIXTURE/f"VIEW_CONFIG{suffix}.json",dict(screen_names={"target":"image_right","reference":"image_left"},
                 material_render_source=pin(HERE.parent/"render_common.py"),
                 views=VIEWS,registered_front_eyes=EYES,portrait_and_crop_roles=STUDIO_ROLES,
                 studio_registration={k:{i:v for i,v in frame.items() if i not in ("image","file","render_ns")}
                    for k,frame in ready_studio["studio_frames"].items()}))
    shown=guide(ready_studio["studio_frames"]["front"]["image"],FIXTURE/f"guide{suffix}.png")
    protected=domain(ready,PRIVATE/f"DOMAINS{suffix}.npz")
    independent=save(PRIVATE/f"BASELINE{suffix}.json",dict(status="verified_geometry_texture_and_two_render_paths",
         source=pin(ORIGINAL),current=pin(asset),native=ready["survey"]["native"],
         survey=pin(PRIVATE/f"reopened{suffix}/RECEIPT.json"),same_all_native_arrays=True,used_packed_texture_bytes_equal=True,
         packed_paths_have_no_original_project_hint=True if revised else None,
         all_workbench_rgb_exact=wb,all_material_studio_rgb_exact=studio,registered_studio_frames=ready_studio["studio_frames"],
         prepared=pin(PRIVATE/f"prepare{suffix}/RECEIPT.json"),protected_domain=protected,
         processes=[pin(PRIVATE/s/"PROCESS.json") for s in (
             "original_frames",f"prepare{suffix}",f"reopened{suffix}","studio_original",f"studio_reopened{suffix}")]))
    public=save(FIXTURE/f"PUBLIC{suffix}.json",dict(contract=CONTRACT,current_blend=pin(asset),guide=shown,view_config=fixed,
                prompt=dict(text=PROMPT,sha256=sha256(PROMPT.encode("utf8")).hexdigest()),requested_model="gpt-5.6-sol",
                effort="medium",pair_orders=["AB","BA"],owned_delivery_relative="result.blend"))
    return public,independent


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["preview","freeze","freeze_revised","seal_revised"])
    args=parser.parse_args()
    if args.stage=="freeze_revised":
        asset=FIXTURE/"input_002/current.blend"
        asset.parent.mkdir()
        run(ORIGINAL,PRIVATE/"prepare_002",operation="prepare",destination=str(asset.resolve()),
            approved_texture_root=str(ORIGINAL.parent.parent.resolve()))
        run(asset,PRIVATE/"reopened_002",views=VIEWS)
        run(asset,PRIVATE/"studio_reopened_002",studio_roles=STUDIO_ROLES)
        print(freeze(revised=True))
    elif args.stage=="seal_revised":
        print(freeze(revised=True))
    else:
        print(preview_original()[1] if args.stage=="preview" else freeze())
