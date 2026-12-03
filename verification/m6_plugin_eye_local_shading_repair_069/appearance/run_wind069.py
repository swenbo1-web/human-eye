"""Freeze source, optics and tests before a protected-factor render or a candidate score."""

import argparse
from collections import defaultdict
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1] / "m6_plugin_eye_reference_guided_transition_068" / "appearance"))
from run_appearance068 import BLENDER, pin, put, read

RUNS = Path("D:/HumanEye/runs")
OLD = RUNS / "M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068"
RAW = RUNS / "M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069" / "appearance"
OLD_ORIGINALS = OLD / "presentation/wind_001/open_images/frames_02"
OLD_FACTOR = OLD / "appearance/factorial_001"
CACHE = OLD / "presentation/wind_001/open_images"


def worker(folder, pinned_source, spec, mode, *, rays):
    folder.mkdir(parents=True,exist_ok=False)
    origin = Path(pinned_source["path"])
    assert pin(origin) == pinned_source
    private = folder/"input.blend"
    shutil.copyfile(origin,private)
    assert pin(private)["sha256"] == pinned_source["sha256"]
    job = folder/"JOB.json"
    put(job,{**spec,"source":pinned_source,"mode":mode,"map":rays})
    command = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "-t", "2", str(private),
               "--python-exit-code","1","--python",str(HERE/"wind_native069.py"),"--",str(job)]
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
    profile = folder/"isolated_profile"
    profile.mkdir()
    env["BLENDER_USER_RESOURCES"] = str(profile)
    start = perf_counter_ns()
    with (folder/"BLENDER.log").open("xb") as stdout:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=stdout,stderr=subprocess.STDOUT,cwd=folder,
                              env=env,creationflags=subprocess.CREATE_NO_WINDOW) as child:
            put(folder/"SPAWN.json",{"pid":child.pid,"argv":command})
            try:
                code = child.wait(timeout=210)
            except subprocess.TimeoutExpired:
                child.kill()
                code = child.wait(timeout=10)
    intact = pin(origin)==pinned_source and pin(private)["sha256"]==pinned_source["sha256"]
    receipt = {"pid":child.pid,"exit":code,"wall_ns":perf_counter_ns()-start,"input_unchanged":intact,
               "real_result":pin(folder/"ACTUAL.json") if code==0 else None}
    put(folder/"CLOSED.json",receipt)
    print(folder.name,code,round(receipt["wall_ns"]/1e9,3),flush=True)
    assert intact and code==0
    return receipt


def recipe():
    earlier = read(OLD_ORIGINALS/"JOB.json")
    scopes = read(OLD_FACTOR/"FROZEN.json")["recipe"]
    source = earlier["source"]
    hard = scopes["lid_ids"]
    protected = set(hard) | set(scopes["contralateral_ids"])
    history = pin(OLD_FACTOR/"read_v22/NATIVE.npz")
    return {"source":source,"object_name":earlier["object_name"],"native_point_sha":earlier["native_point_sha"],
            "renderer":earlier["renderer"],"optics":earlier["optics"],"hard_lower_lid":hard,
            "appearance_vertices":sorted(set(scopes["transition_ids"])-protected),
            "anchors":{"permitted":scopes["anchors"]["registered"],"protected":scopes["anchors"]["protected_model"]},
            "review_camera":pin(OLD_ORIGINALS/"NATIVE.json"),"exact_exterior_tolerance":"bit equality of encoding and evaluated normals",
            "protected_action":"render-only, three protected source vertices; incident corners restricted to original slot and entirely hard-protected lid polygons",
            "historical_input":history}


def load_np(path):
    with np.load(path,allow_pickle=False) as n:
        return {k:n[k] for k in n.files}


def edge_codes(native):
    faces = [native["corners"][start:start+count].tolist()
             for start,count in zip(native["start"],native["total"],strict=True)]
    shared = defaultdict(list)
    for j,vertices in enumerate(faces):
        for a,b in zip(vertices,vertices[1:]+vertices[:1],strict=True):
            shared[tuple(sorted((a,b)))].append(j)
    return np.array(sorted(min(m)*len(faces)+max(m) for m in shared.values() if len(m)==2 and m[0]!=m[1]))


def scan_pairs(hits, materials, inside, native_edges):
    """Six taps straddling a real native edge, with three same-polygon pixels on each side."""
    a,b = np.where(inside)
    count = len(materials)
    candidates = []
    for dy,dx in ((0,1),(1,0)):
        stay = (a-2*dy>=0) & (a+3*dy<hits.shape[0]) & (b-2*dx>=0) & (b+3*dx<hits.shape[1])
        y,x = a[stay],b[stay]
        left,right = hits[y,x],hits[y+dy,x+dx]
        keep = (left>=0) & (right>=0) & (left!=right) & inside[y+dy,x+dx]
        keep &= materials[left.clip(0)] == materials[right.clip(0)]
        ids = np.minimum(left,right).astype(np.int64)*count+np.maximum(left,right)
        keep &= np.isin(ids,native_edges)
        for i in (-2,-1):
            keep &= hits[y+i*dy,x+i*dx]==left
        for i in (2,3):
            keep &= hits[y+i*dy,x+i*dx]==right
        candidates.append(np.column_stack([y[keep],x[keep],np.full(keep.sum(),dy),np.full(keep.sum(),dx),ids[keep]]))
    return np.concatenate(candidates,axis=0)


def mask_source(native, tracing, image):
    hits = np.load(tracing["native_first_polygons"]["path"],allow_pickle=False)
    bounds = tracing["full_raster_box"]
    y,x = np.mgrid[bounds[1]:bounds[3],bounds[0]:bounds[2]]
    radius = image["full_resolution"][0]/(image["scale"]*1000)
    corner_owner = np.repeat(np.arange(len(native["slots"])),native["total"])
    domains = {}
    # Keep native owned surface, same original slot, and a fixed disk at each anchor.
    for anchor, flag in (("permitted","allowed"),("protected","protected")):
        p = tracing["anchors"][anchor]
        px,py = p["pixel"]
        ranges = ((x+.5-px)**2+(y+.5-py)**2)/radius**2
        slot = native["slots"][p["expected_polygon"]]
        ring = np.unique(corner_owner[native[flag]])
        same_slot = (hits>=0) & (native["slots"][hits.clip(0)]==slot)
        domains[anchor] = same_slot & np.isin(hits,ring) & (ranges<=4)
        collar = same_slot & ~np.isin(hits,ring) & (ranges>4) & (ranges<=16)
        domains[anchor+"_collar"] = collar & (native["hard_polygons"][hits.clip(0)] if flag=="protected" else
                                              ~native["hard_polygons"][hits.clip(0)])
        if not p["first_layer_holds"]:
            domains[anchor][:] = False
    return hits,domains


def rgb(path,box=None):
    with Image.open(path) as pic:
        colors=pic.convert("RGB")
        if box:
            colors=colors.crop(box)
        return np.asarray(colors,dtype=np.float64)


def components(image, pairs):
    if not len(pairs):
        return np.empty(0),np.empty(0)
    y,x,dy,dx,_ = pairs.T
    rgb_step = np.abs(image[y,x]-image[y+dy,x+dx]).max(axis=1)
    Y = image @ np.array([.2126,.7152,.0722])
    sides = [[Y[y+i*dy,x+i*dx] for i in inds] for inds in ((-2,-1,0),(3,2,1))]
    # Linear extrapolation to the midpoint identically on both sides cancels a smooth linear brightness ramp.
    intercept = [(-5*near0+4*near1+13*near2)/12 for near0,near1,near2 in sides]
    return rgb_step, np.abs(intercept[0]-intercept[1])


def mean_max(values):
    if not len(values):
        return None
    return {"mean":float(np.mean(values)), "p90":float(np.quantile(values,.9)), "max":float(values.max())}


def stats(img, before, repeat, mask, pairs):
    pixel_diff = np.abs(img-before).max(axis=2)[mask]
    noise = np.abs(repeat-before).max(axis=2)[mask]
    step_before, residual_before = components(before,pairs)
    step_repeat, residual_repeat = components(repeat,pairs)
    step_end, residual_end = components(img,pairs)
    residual_change = residual_end - residual_before
    eps = max(.50,float(np.abs(residual_repeat-residual_before).max(initial=0))+.50)
    threshold = max(3.,float(noise.max(initial=0))+1.)
    return {"first_layer_pixels":int(mask.sum()), "pair_count":len(pairs), "native_edge_count":len(set(pairs[:,4])),
            "rgb_delta_over_noise":int((pixel_diff>=threshold).sum()),"pixel_rgb_delta":mean_max(pixel_diff),
            "repeat_rgb_delta":mean_max(noise),"rgb_delta_threshold_dn":threshold,
            "mean_signed_luma_delta":float(((img-before)[mask] @ [.2126,.7152,.0722]).mean()) if np.any(mask) else None,
            "rgb_step_count_at_least_4":{key:int((v>=4).sum()) for key,v in (("before",step_before),("after",step_end))},
            "detrended_edge_step":{key:mean_max(v) for key,v in (("before",residual_before),("after",residual_end))},
            "above_repeat_epsilon_dn":eps,"detrended_step_decreased":int((residual_change < -eps).sum()),
            "detrended_step_increased":int((residual_change > eps).sum()),
            "detrended_step_within_repeat_epsilon":int((np.abs(residual_change) <= eps).sum()),
            "strong_residual_count_at_least_4":{key:int((v>=4).sum()) for key,v in
                                               (("before",residual_before),("after",residual_end))}}


def baseline(root):
    root.mkdir(parents=True,exist_ok=False)
    config = recipe()
    put(root/"PREIMAGE_PLAN.json",{**config,"radius_mm":2,"collar_radius_mm":[2,4],
        "polygons": "same source, same visible skin polygon, exact render orientation",
        "primary_score":"Luma-code intercept difference extrapolated from three actual pixel centers per side of a shared real native edge",
        "parallel_measurement":"raw neighboring RGB step >=4 and mean signed luma change are reported separately",
        "threshold":"RGB >= max(3, repeat maximum+1) luma edge improvement > max(.5, repeat residual maximum+.5)",
        "views":"068 ordinary front/oblique/portrait and actual near rerender, report independently",
        "no_treatment_before_this_freeze":True})
    worker(root/"baseline",config["source"],config,"baseline",rays=True)
    worker(root/"same_state",config["source"],config,"same_state_repeat",rays=False)
    actual = read(root/"baseline/ACTUAL.json")
    repeat = read(root/"same_state/ACTUAL.json")
    old = read(OLD_ORIGINALS/"NATIVE.json")
    native = load_np(actual["native"]["path"])
    edges = edge_codes(native)
    kept = {}
    packets = {}
    for view,image in actual["images"].items():
        assert image["camera"]==repeat["images"][view]["camera"]==old["images"][view]["camera"]
        rays = actual["pixels_raycast_only_geometric"][view]
        box = rays["full_raster_box"]
        hits, domains = mask_source(native,rays,image["camera"])
        before = rgb(image["source_image"]["path"],box)
        repeated = rgb(repeat["images"][view]["source_image"]["path"],box)
        comparison = rgb(old["images"][view]["source_image"]["path"],box)
        kept[view] = {"matching_camera":True,"trace":rays,
                      "old_render_max_channel_delta":float(np.abs(before-comparison).max()),
                      "new_repeat_max_channel_delta":float(np.abs(before-repeated).max()),"domains":{}}
        for name, mask in domains.items():
            pairs = scan_pairs(hits,native["slots"],mask,edges)
            packets[f"{view}_{name}_mask"] = mask
            packets[f"{view}_{name}_pairs"] = pairs
            kept[view]["domains"][name] = stats(before,before,repeated,mask,pairs)
    path = root/"FIXED_NATIVE_PIXEL_PAIRS.npz"
    with path.open("xb") as sink:
        np.savez_compressed(sink,**packets)
    put(root/"FROZEN.json", {"plan":pin(root/"PREIMAGE_PLAN.json"),"baseline":pin(root/"baseline/ACTUAL.json"),
                           "same_state":pin(root/"same_state/ACTUAL.json"),"views":kept,"fixed_masks":pin(path),
                           "before_any_target_writes_or_candidate_photo_review":True})


def angles(a,b):
    a,b=a.astype(np.float64),b.astype(np.float64)
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),np.sum(a*b,axis=1)))


def score(root, name, candidate, refusal, *, existing=False):
    plan = read(root/"PREIMAGE_PLAN.json")
    frozen = read(root/"FROZEN.json")
    actual = read(root/"baseline/ACTUAL.json")
    repeated = read(root/"same_state/ACTUAL.json")
    directory = root/name
    source = plan["source"] if candidate is None else pin(candidate)
    spec = {**plan,"strict_refusal":pin(refusal)} if refusal is not None else plan
    if not existing:
        worker(directory,source,spec,
               "protected_factor" if candidate is None else "closed_candidate",rays=True)
    after = read(directory/"ACTUAL.json")
    assert after["source"]["sha256"] == source["sha256"] and read(directory/"CLOSED.json")["input_unchanged"]
    orig, fresh, historical = map(lambda source:load_np(source["path"]),(actual["native"],after["native"],plan["historical_input"]))
    unchanged = [key for key in orig if key not in {"normal"}]
    assert all(np.array_equal(orig[key],fresh[key]) for key in unchanged)
    flag = "protected" if candidate is None else "allowed"
    allowed = fresh[flag]
    outside = np.any(orig["normal"]!=fresh["normal"],axis=1) & ~allowed
    result = {"mode":after["mode"],"protected_render_only":candidate is None,"outside_actual_normals_changed":int(outside.sum()),
              "inside_actual_normals_changed":int(np.sum(np.any(orig["normal"]!=fresh["normal"],axis=1)&allowed)),
              "target_outside_guard_ok":not outside.any(),
              "inside_error_to_v22_deg":{key:mean_max(angles(x["normal"][allowed],historical["normal"][allowed]))
                                         for key,x in (("before",orig),("after",fresh))},
              "normal_snapshot":after["native"],"ordinary_068_geometry_same":True,"views":{}, "zero_repaired_protected_drafts":True}
    fixed = load_np(frozen["fixed_masks"]["path"])
    if candidate is not None:
        native_control = root/"proxy_same_state"
        if not (native_control/"ACTUAL.json").is_file():
            worker(native_control,plan["source"],plan,"proxy_control",rays=True)
        proxy = read(native_control/"ACTUAL.json")
        proxy_state = load_np(proxy["native"]["path"])
        assert all(np.array_equal(orig[key],proxy_state[key]) for key in orig)
        result["same_geometry_comparable_proxy"] = pin(native_control/"ACTUAL.json")
    for view, info in frozen["views"].items():
        v = info["trace"]
        box = v["full_raster_box"]
        alt = after["pixels_raycast_only_geometric"][view]
        assert v["full_raster_box"]==alt["full_raster_box"]
        for key,v_anchor in v["anchors"].items():
            a_anchor = alt["anchors"][key]
            assert v_anchor["pixel"]==a_anchor["pixel"] and v_anchor["first_layer_holds"]==a_anchor["first_layer_holds"]
            assert v_anchor["first_polygon"]==a_anchor["first_polygon"]
        original_hits = np.load(v["native_first_polygons"]["path"])
        new_hits = np.load(alt["native_first_polygons"]["path"])
        agree = original_hits==new_hits
        assert actual["images"][view]["camera"] == after["images"][view]["camera"]
        before,repeat,image = (rgb(cell["images"][view]["source_image"]["path"],box) for cell in (actual,repeated,after))
        base_render_diff = 0.
        if candidate is not None:
            compare_from = proxy["images"][view]
            assert compare_from["camera"]==after["images"][view]["camera"]
            same_proxy_rays = proxy["pixels_raycast_only_geometric"][view]
            assert box==same_proxy_rays["full_raster_box"]
            agree &= original_hits==np.load(same_proxy_rays["native_first_polygons"]["path"])
            known_proxy = rgb(compare_from["source_image"]["path"],box)
            base_render_diff = float(np.abs(known_proxy-before).max())
            before,repeat = known_proxy,before
        result["views"][view] = {"full_ray_map_diff_rows":int(np.sum(~agree)),
            "fixed_render_representation_delta_dn":base_render_diff}
        for region in info["domains"]:
            mask = fixed[f"{view}_{region}_mask"]
            pairs = fixed[f"{view}_{region}_pairs"]
            y,x,dy,dx,_ = pairs.T
            usable = np.logical_and.reduce([agree[y+i*dy,x+i*dx] for i in (-2,-1,0,1,2,3)])
            evidence = stats(image,before,repeat,mask & agree,pairs[usable])
            result["views"][view][region] = {**evidence,"unmatched_frozen_pixels":int((mask & ~agree).sum()),
                                             "unmatched_frozen_pairs":int((~usable).sum())}
    result["paired_photo_outputs"] = boards(directory, actual, after, anchor="protected" if candidate is None else "permitted")
    put(directory/"SCORED.json",{**result,"frozen":pin(root/"FROZEN.json"),"after":pin(directory/"ACTUAL.json"),
                                 "source_unchanged":True})


def boards(output, baseline, selected, anchor):
    fonts=Path("C:/Windows/Fonts")
    font=ImageFont.truetype(str(fonts/"msyh.ttc"),20)
    colors={"permitted":"#087783","protected":"#bb571f"}
    kept={}
    start = read(CACHE/"frames_00/NATIVE.json")["images"] if anchor=="permitted" else None
    for view in ("front","target_angle","portrait","closeup"):
        frame=baseline["images"][view]
        trace=baseline["pixels_raycast_only_geometric"][view]
        bounds=trace["full_raster_box"]
        with Image.open(frame["source_image"]["path"]) as source:
            marked=source.convert("RGB")
        draw=ImageDraw.Draw(marked)
        for label, text in (("permitted","A 许可皮肤"),("protected","B 下睑硬保护")):
            x,y=trace["anchors"][label]["pixel"]
            draw.ellipse((x-8,y-8,x+8,y+8),outline=colors[label],width=3)
            dx,dy=(13,10) if label=="permitted" else (13,-31)
            draw.rounded_rectangle((x+dx-3,y+dy-2,x+dx+119,y+dy+27),radius=4,fill="#f4f6fa")
            draw.text((x+dx,y+dy),text,fill=colors[label],font=font)
        marked.save(output/f"{view}_locations.png")
        a=Image.fromarray(rgb(frame["source_image"]["path"],bounds).astype(np.uint8))
        b=Image.fromarray(rgb(selected["images"][view]["source_image"]["path"],bounds).astype(np.uint8))
        width,height=a.size
        frames=[("068 几何定稿",a),("B 局部只读显示对照" if anchor=="protected" else "069 实存着色稿",b)]
        if start is not None:
            initial = start[view]
            assert initial["camera"]==frame["camera"]
            assert pin(initial["source_image"]["path"])["sha256"] == initial["source_image"]["sha256"]
            frames.insert(0,("原修前",Image.fromarray(rgb(initial["source_image"]["path"],bounds).astype(np.uint8))))
        canvas=Image.new("RGB",(width*len(frames),height+38),"#edf1f5")
        caption=ImageDraw.Draw(canvas)
        for i,(name,panel) in enumerate(frames):
            caption.text((i*width+9,4),name,fill="#174052",font=font)
            canvas.paste(panel,(width*i,38))
        canvas.save(output/f"{view}_local_pair.png")
        kept[view]={"native_resolution_comparison":pin(output/f"{view}_local_pair.png"),
                    "anchored_full_source":pin(output/f"{view}_locations.png"),"unannotated_original":frame,
                    "unannotated_target":selected["images"][view]}
    return kept


def compare_ordinary(root, name, official_path):
    folder = root/name
    original = read(root/"baseline/ACTUAL.json")
    candidate = read(folder/"ACTUAL.json")
    official = read(official_path)
    frozen = read(root/"FROZEN.json")
    samples = load_np(frozen["fixed_masks"]["path"])
    assert official["status"]=="saved_verified"
    assert official["delivery"]["sha256"]==candidate["source"]["sha256"]
    details={}
    for state, same_pose in (("before",original),("preview",candidate)):
        for view, source_frame in same_pose["images"].items():
            shown = official["pictures"][f"{view}_{state}"]
            assert shown["camera"]==source_frame["camera"]
            assert pin(shown["file"]["path"])["sha256"]==shown["file"]["sha256"]
            assert pin(source_frame["path"])["sha256"]==source_frame["sha256"]
            alternative = rgb(source_frame["path"])
            live = rgb(shown["file"]["path"])
            assert list(shown["dimensions"])==[alternative.shape[1], alternative.shape[0]]
            delta=np.abs(live-alternative).max(axis=2)
            frame_crop = shown["camera"]["crop"] or [0,0,alternative.shape[1],alternative.shape[0]]
            x0,y0,x1,y1 = frozen["views"][view]["trace"]["full_raster_box"]
            a,b,c,d = frame_crop
            left,top,right,bottom = max(x0,a),max(y0,b),min(x1,c),min(y1,d)
            assert left < right and top < bottom
            work = delta[top-b:bottom-b,left-a:right-a]
            domains={}
            for label in ("permitted","protected","permitted_collar","protected_collar"):
                mask = samples[f"{view}_{label}_mask"][top-y0:bottom-y0,left-x0:right-x0]
                domains[label] = {"native_valid_pixels":int(mask.sum()),
                                  "max_channel_delta_dn":float(work[mask].max(initial=0)),
                                  "nonmatching_rgb_pixels":int((work[mask]>0).sum())}
            details[f"{view}_{state}"]={
                "normal_png":shown["file"],"independent_closed_file_png":pin(source_frame["path"]),
                "camera_equal":True, "dimensions":shown["dimensions"],
                "match_identical_rgb":not np.any(delta), "max_channel_delta_dn":float(delta.max()),
                "nonmatching_rgb_pixels":int((delta>0).sum()),"native_local_comparison":domains}
    put(folder/"ORDINARY_PIXELS.json",{"normal_slot":pin(official_path),
        "independent_saved_file":candidate["source"],"ordinary_photo_comparisons":details})


def ordinary_delta(root,name,official_path):
    folder=root/name
    ordinary=read(official_path)
    frozen=read(root/"FROZEN.json")
    masks=load_np(frozen["fixed_masks"]["path"])
    report={}
    for role, part in frozen["views"].items():
        start, finish = (ordinary["pictures"][f"{role}_{suffix}"] for suffix in ("before","preview"))
        assert start["camera"]==finish["camera"]
        assert all(pin(p["file"]["path"])==p["file"] for p in (start,finish))
        pixels=rgb(start["file"]["path"])
        x0,y0,x1,y1 = part["trace"]["full_raster_box"]
        a,b,c,d = start["camera"]["crop"] or [0,0,pixels.shape[1],pixels.shape[0]]
        left,top,right,bottom = max(x0,a),max(y0,b),min(x1,c),min(y1,d)
        window=np.abs(pixels-rgb(finish["file"]["path"])).max(axis=2)[top-b:bottom-b,left-a:right-a]
        facts={}
        for label in part["domains"]:
            mask=masks[f"{role}_{label}_mask"][top-y0:bottom-y0,left-x0:right-x0]
            value=window[mask]
            facts[label] = {"native_screen_pixels":int(mask.sum()),"image_delta_at_least_3":int((value>=3).sum()),
                            "max_channel_delta_dn":float(value.max(initial=0))}
        report[role]=facts
    put(folder/"ORDINARY_DELTA.json",{"normal_slot":pin(official_path),"frozen_same_material_mask":frozen["fixed_masks"],
        "paired_rendered_delta_only_not_edit_authority":report})


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("mode",choices=("freeze","protected","candidate","compare-ordinary","ordinary-delta"))
    cli.add_argument("--candidate",type=Path)
    cli.add_argument("--label")
    cli.add_argument("--narrow-by",type=Path)
    cli.add_argument("--existing-closed-worker",action="store_true")
    cli.add_argument("--ordinary-result",type=Path)
    args=cli.parse_args()
    folder=RAW/args.generation
    if args.mode=="freeze":
        baseline(folder)
    elif args.mode in {"compare-ordinary","ordinary-delta"}:
        if args.ordinary_result is None or args.label is None:
            cli.error("ordinary comparison requires the runner RESULT.json and the candidate assessment label")
        comparison=compare_ordinary if args.mode=="compare-ordinary" else ordinary_delta
        comparison(folder,args.label,args.ordinary_result)
    else:
        if args.mode=="candidate" and args.candidate is None:
            cli.error("candidate mode requires an independently reopened product file")
        score(folder,args.label or args.mode,args.candidate,args.narrow_by,existing=args.existing_closed_worker)
