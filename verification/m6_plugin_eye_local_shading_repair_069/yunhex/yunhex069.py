"""Freeze and score the 035 Yunhex real sources for 069."""
import argparse
from hashlib import file_digest
import json
import math
from pathlib import Path
import subprocess
from time import perf_counter_ns

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069/yunhex")
OLD = RAW.parent.with_name("M6-PLUGIN-REFINE-NEIGHBOR-APPEARANCE-035")/"yunhex_001/FROZEN.json"
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
VIEWS = ("front", "oblique")
SIZE = 1440
ANCHOR = 38460
PERMITTED_VERTICES = (18429,18427,18426)


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as data:
        return {"path":str(path),"sha256":file_digest(data,"sha256").hexdigest(),"bytes":path.stat().st_size}


def put(path, value):
    with path.open("x",encoding="utf-8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write("\n")
    return pin(path)


def load(path):
    with np.load(path,allow_pickle=False) as data:
        return dict(data)


def run(source, output, loops, boxes, *, temporary_control=None, toggle_modifier=None):
    started = perf_counter_ns()
    output.mkdir(parents=True)
    request_data = {"size":SIZE,"boxes":boxes,"output":str(output),"loops":loops,"rays":True}
    if temporary_control is not None:
        request_data["temporary_control"]=temporary_control
    if toggle_modifier is not None:
        request_data["toggle_modifier"]=toggle_modifier
    request=put(output/"REQUEST.json",request_data)
    cmd = [str(BLENDER),"-b","--factory-startup","--disable-autoexec",source["path"],"--python-exit-code","7",
           "--python",str(HERE/"native_yunhex069.py"),"--",request["path"]]
    with (output/"STDOUT.txt").open("xb") as stdout:
        process = subprocess.run(cmd,stdout=stdout,stderr=subprocess.STDOUT,timeout=120,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
    after = pin(source["path"])
    put(output/"PROCESS.json",{"source":source,"after_source":after,"wall_ns":perf_counter_ns()-started,
                               "exit_code":process.returncode,"blender":pin(BLENDER),"request":request,"argv":cmd})
    assert process.returncode == 0 and after == source
    return read(output/"RESULT.json")


def boxes_for(frozen):
    boxes = {}
    for role in VIEWS:
        window = frozen["windows"][role]
        res = window["camera"]["resolution"][0]
        factor = SIZE/res
        x0,y0,x1,y1 = window["rect_xyxy_half_open"]
        # A fixed acquisition apron around the inherited 035 window, before looking at any 069 render.
        boxes[role] = [math.floor(x0*factor)-20,math.floor(y0*factor)-20,
                       math.ceil(x1*factor)+20,math.ceil(y1*factor)+20]
    return boxes


def prepare(root):
    start = perf_counter_ns()
    src = read(OLD)
    root.mkdir(parents=True)
    captures = root/"readback_private"
    foundation = {k:v["saved_blend"] for k,v in src["states"].items()}
    assert all(pin(v["path"])==v for v in foundation.values())
    assert pin(src["approved_original_same_pose_reference"]["path"]) == src["approved_original_same_pose_reference"]
    basis = src["states"]["normal"]["native_arrays"]
    assert pin(basis["path"]) == basis
    prior = load(basis["path"])
    ids = prior["triangles"][ANCHOR]
    assert tuple(ids) == PERMITTED_VERTICES and prior["polygon_ids"][ANCHOR] == 21836
    loops = np.flatnonzero(np.isin(prior["loops"],ids)).tolist()
    views = boxes_for(src)
    put(root/"FROZEN_INPUTS.json", {"contract":"ba6de27b27406bd99d28caeff41c51912a824045",
        "prior_freeze":pin(OLD),"sources":foundation,"approved_reference":src["approved_original_same_pose_reference"],
        "allowance":{"type":"explicit operator permission only for own private 069 studies","source":"always current scene tied",
                      "subject":"Subject","anchor":ANCHOR,"vertices":ids.tolist(),"trial_loops_before_visibility":loops,
                      "shall_not_touch":"Every other corner, coordinates, materials, lights, textures and hard edges"},
        "eyes_or_skin":"One Yunhex skin-only cheek patch below the eye, independent of Wind eyes.",
        "guide_plan":"Original healthy actual evaluated local vectors only for the selected three vertices' loops that are valid.",
        "scoring_plan":{"boxes":views,"resolution":[SIZE,SIZE],"threshold_dn":2.0,"edge_tolerance_dn":1.0,
                        "minimum_angular_change_deg":.05,"depth_tolerance_m":2e-6,
                        "rgb_score":"RGB RMS relative to independently read approved reference, in same polygon",
                        "detrended_edge_score":"RMS error versus approved cross-edge luminance differences after a least-squares plane over the proven skin window",
                        "primary_edge":"Adjacent pixel centers on a polygon influenced by authorized corners, versus another proven skin polygon",
                        "comparison":"Read 035 source and new candidate at the exact same original camera world matrices, scale, scene lights and resolution",
                        "holdout":"Damaged rows outside the permitted geometry, and pixels hitting only polygons with no permitted corners"}})
    for label, source in [*foundation.items(),("repeat_normal",foundation["normal"]),("repeat_damage",foundation["normal_only"])]:
        if label=="occluded":
            active_loops=[]
        elif label.startswith("repeat_"):
            active_loops=[]
        else:
            active_loops=loops
        run(source,captures/label,active_loops,views)
        if label == "normal_only":
            # Source custody and both material views are known at this point. Allow independent product setup now.
            stage_public(root,src,loops,views)
    put(root/"READ_COMPLETE.json",{"wall_ns":perf_counter_ns()-start,
         "all_capture_receipts":{x.name:pin(x/"PROCESS.json") for x in sorted(captures.iterdir())}})


def stage_public(root, previous, loops, views):
    private = root/"readback_private"
    good = load(private/"normal/NATIVE.npz")
    damaged = load(private/"normal_only/NATIVE.npz")
    invariant = [key for key in good if key not in {"normal","raw","base_raw"}]
    assert good.keys()==damaged.keys() and all(np.array_equal(good[key],damaged[key]) for key in invariant)
    runs = {name:read(private/name/"RESULT.json") for name in ("normal","normal_only")}
    reference = runs["normal"]
    assert reference["states"] == runs["normal_only"]["states"]
    qualified = []
    for pair in zip(*(run["per_loop_visibilities"] for run in runs.values()),strict=True):
        a,b=pair
        assert a["loop"] == b["loop"] and a["polygon"] == b["polygon"] and a["vertex"]==b["vertex"]
        if a["material_index"]==0 and b["material_index"]==0 and a["smooth"] and b["smooth"] and all(
                hit["object"]=="Subject" and hit["polygon"]==row["polygon"] and hit["distance_mm"] <= .01
                for row in pair for hit in row["views"].values()):
            qualified.append(a)
    approved = [row["loop"] for row in qualified]
    assert approved
    obj="Subject"
    source_tri=good["triangles"][ANCHOR]
    source_loops=good["triangle_loops"][ANCHOR]
    center=good["world"][source_tri].mean(axis=0)
    featured_polys=set(row["polygon"] for row in qualified)
    loop_polygons=np.repeat(np.arange(len(good["polys"])),good["polys"][:,1])
    perimeter_vertices=set(good["loops"][np.isin(loop_polygons,list(featured_polys))].tolist())-set(source_tri.tolist())
    for vertex in source_tri:
        attached = good["edges"][np.any(good["edges"] == vertex, axis=1)]
        edge_mask=np.any(good["edges"] == vertex, axis=1)
        assert len(attached) and not np.any(good["sharp"][edge_mask])
    assert all(good["polys"][polygon,2] == 0 for polygon in featured_polys)
    angle_back = np.array(previous["windows"]["oblique"]["camera"]["matrix_world"])[:3,2]
    right=np.array(previous["windows"]["front"]["camera"]["matrix_world"])[:3,0]
    registration={"object_name":obj,"source_triangle":ANCHOR,"source_polygon":int(good["polygon_ids"][ANCHOR]),
                  "source_vertices":source_tri.tolist(),"source_corner_loops":source_loops.tolist(),
                  "barycentric":[1./3.]*3,"point_world":center.tolist(),"view_direction_outward":[1.,0.,0.],
                  "visibility_ray":{"origin_world":(center+np.array([.55,0.,0.])).tolist(),
                                    "direction_world":[-1.,0.,0.],"max_distance_world":1.1},
                  "matrix_world":good["matrix_world"].tolist(),
                  "hard_regions":{"other_verified_skin":sorted(perimeter_vertices)},
                  "transition_vertices":source_tri.tolist(),"max_radius_m":.02,"units_m":1.,"frame":reference["scene_frame"]}
    optics={"size":SIZE,"views":{},"closeup":{"center_triangle":ANCHOR,"target":center.tolist(),"scale":.034,
            "markers":[{"triangle":ANCHOR,"polygon":registration["source_polygon"],"vertices":source_tri.tolist(),
                        "corner_loops":source_loops.tolist(),"barycentric":[1./3.]*3}],"outward":[1.,0.,0.]}}
    for role, name in (("front","front"),("oblique","target_angle"),("front","portrait")):
        camera=previous["windows"][role]["camera"]
        m=np.array(camera["matrix_world"])
        scale=float(camera["ortho_scale"])
        # Existing orthographic center and directions. The renderer owns the camera distance.
        optics["views"][name]={"target":(m[:3,3]-m[:3,2]*.5).tolist(),"back":m[:3,2].tolist(),
                               "scale":scale,"crop":None}
    public = root/"public"
    public.mkdir()
    put(public/"REGISTRATION.json",registration)
    put(public/"VISUAL.json",optics)
    put(public/"GUIDE.json",{"allowed_loops":approved,
                            "guide":[{"loop":i,"normal":good["normal"][i].tolist()} for i in approved],
                            "approved_reference":reference["source"],"reference_shape_frozen":True,
                            "approved_skin_material_indices":[0],"two_view_back_directions":[[1.,0.,0.],angle_back.tolist()]})
    e=put(root/"VISIBILITY_AND_CUSTODY.json",{"public":{x.name:pin(x) for x in sorted(public.iterdir())},
        "approved_sample_rows":qualified,"requested_loops":loops,"authorized_loops":approved,
        "scope_polygons":sorted(featured_polys),"invariants":invariant,"orientation_vectors":{"screen_right":right.tolist()},
        "source_damage":runs["normal_only"]["native"],"source_approved":reference["native"]})
    print(e,flush=True)


def angles(a,b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),np.einsum("ij,ij->i",a,b)))


def rms(d):
    return float(np.sqrt(np.mean(d*d))) if d.size else None


def optical_values(candidate, base, healthy, damage, scope):
    out={}
    for role in VIEWS:
        masks = {
            key:load(folder/f"{role}_RAYS.npz") for key,folder in (("base",healthy),("repeat",base),("before",damage),("after",candidate))}
        hit = masks["base"]["faces"]
        visible = hit>=0
        for a in masks.values():
            visible &= (hit==a["faces"]) & (np.abs(masks["base"]["depths"]-a["depths"])<=2e-6)
        inside = visible & np.isin(hit,scope)
        x,y=np.meshgrid(np.arange(hit.shape[1]),np.arange(hit.shape[0]))
        fit=np.stack((x,y,np.ones_like(x)),axis=-1)
        interior=[]
        for axis in (0,1):
            before=np.take(inside,range(inside.shape[axis]-1),axis=axis)
            after=np.take(inside,range(1,inside.shape[axis]),axis=axis)
            valid_a=np.take(visible,range(visible.shape[axis]-1),axis=axis)
            valid_b=np.take(visible,range(1,visible.shape[axis]),axis=axis)
            interior.append((before ^ after) & valid_a & valid_b)
        box=read(healthy/"RESULT.json")["views"][role]["box"]
        def image(folder):
            with Image.open(folder/f"{role}.png") as handle:
                return np.asarray(handle.convert("RGB").crop(box),dtype=float)
        source, repeat, first, last=map(image,(healthy,base,damage,candidate))
        rgbs={"healthy_repeat_noise":repeat-source,"before":first-source,"after":last-source}
        rows={}
        for name, raw in rgbs.items():
            luminance=raw@np.array([.2126,.7152,.0722])
            fit_coef=np.linalg.lstsq(fit[visible],luminance[visible],rcond=None)[0]
            residual=luminance-(fit@fit_coef)
            edge=np.concatenate([np.diff(residual,axis=i)[region] for i,region in enumerate(interior)])
            rows[name]={"scope_rgb_rms_dn":rms(raw[inside]),"outside_rgb_rms_dn":rms(raw[visible & ~inside]),
                        "average_scope_luminance_dn":float(luminance[inside].mean()) if inside.any() else None,
                        "scope_luminance_after_plane_rms_dn":rms(residual[inside]),
                        "scope_boundary_pair_rms_dn":rms(edge),"scope_boundary_pairs_over_2_dn":int(np.count_nonzero(np.abs(edge)>=2.))}
        out[role]={"paired_scope_pixels":int(inside.sum()),"paired_outside_pixels":int((visible & ~inside).sum()),
                   "paired_scope_boundary_edges":sum(int(x.sum()) for x in interior),"scores":rows}
    return out


def score(root, candidate, modifier, label, existing):
    freeze=read(root/"FROZEN_INPUTS.json")
    scope=read(root/"VISIBILITY_AND_CUSTODY.json")
    guide=read(root/"public/GUIDE.json")
    fixture=root/"readback_private"
    assert label and label.replace("_","").isalnum()
    capture=root/(label+"_readback")
    identity=pin(candidate)
    if existing:
        receipt=read(capture/"PROCESS.json")
        assert receipt["source"]==receipt["after_source"]==identity and receipt["exit_code"]==0
    else:
        run(identity,capture,guide["allowed_loops"],freeze["scoring_plan"]["boxes"],toggle_modifier=modifier)
    archives={x:load(p/"NATIVE.npz") for x,p in
              (("healthy",fixture/"normal"),("before",fixture/"normal_only"),("after",capture),
               ("repeat_healthy",fixture/"repeat_normal"),("light",fixture/"lighting_only"))}
    comparisons={}
    healthy,before,after=(archives[k] for k in ("healthy","before","after"))
    roi=np.isin(np.arange(len(healthy["loops"])),guide["allowed_loops"])
    injury=np.any(healthy["raw"]!=before["raw"],axis=1)
    for stage,arrays in archives.items():
        a=angles(healthy["normal"],arrays["normal"])
        groups={"authorized":roi,"damaged_withheld":injury & ~roi,"healthy_outside":~injury & ~roi}
        comparisons[stage]={"degrees":{name:{"corners":int(domain.sum()),"rms":rms(a[domain]),
                                            "max":float(a[domain].max()) if domain.any() else None}
                                     for name,domain in groups.items()},
                            "matches_damage_invariants":{key:np.array_equal(before[key],arrays[key]) for key in scope["invariants"]},
                            "encoded_changed_vs_damage_outside":int(np.count_nonzero(
                                np.any(arrays["raw"][~roi]!=before["raw"][~roi],axis=1))),
                            "normal_changed_vs_damage_outside":int(np.count_nonzero(
                                np.any(arrays["normal"][~roi]!=before["normal"][~roi],axis=1)))}
    photos=optical_values(capture,fixture/"repeat_normal",fixture/"normal",fixture/"normal_only",scope["scope_polygons"])
    public_after=read(capture/"RESULT.json")
    public_before=read(fixture/"normal_only/RESULT.json")
    toggle=public_after.get("independent_toggle")
    if toggle:
        enabled,disabled,restored=[load(toggle[name]["native"]["path"]) for name in ("enabled","disabled","restored")]
        actual_toggle={
            "enabled_equals_render_input":all(np.array_equal(enabled[k],after[k]) for k in after),
            "disabled_restores_damaged_before":all(np.array_equal(disabled[k],before[k]) for k in before),
            "restored_equals_original_enabled":all(np.array_equal(restored[k],enabled[k]) for k in enabled),
            "native_receipts":toggle}
    else:
        actual_toggle=None
    sides=("world_matrix","scale","box","size")
    bindings={"same_state":{k:public_before["states"][k]==public_after["states"][k]
                            for k in ("materials","packed_images","scene_lighting")},
              "same_optics":{role:all(public_before["views"][role][k]==public_after["views"][role][k]
                                     for k in sides) for role in VIEWS},
              "actual_modifier":public_after["states"]["modifiers"]}
    put(root/(label.upper()+"_SCORED.json"),{"candidate":pin(candidate),"bindings":bindings,"toggle":actual_toggle,
                                 "angles_and_guards":comparisons,"pictures":photos})


def lab_control(root):
    freeze=read(root/"FROZEN_INPUTS.json")
    scope=read(root/"VISIBILITY_AND_CUSTODY.json")
    guide=read(root/"public/GUIDE.json")
    fixture=root/"readback_private"
    capture=root/"transient_laboratory"
    result=run(freeze["sources"]["normal_only"],capture,guide["allowed_loops"],freeze["scoring_plan"]["boxes"],
               temporary_control=guide)
    photos=optical_values(capture,fixture/"repeat_normal",fixture/"normal",fixture/"normal_only",scope["scope_polygons"])
    put(root/"TRANSIENT_CONTROL.json",{"lab":result["temporary_image_control"],"photos":photos,
                                      "not_an_ordinary_plugin_preview_or_delivery":True})


def controls(root):
    """Recompute baseline exactness and optics of all controls before the product attempt."""
    fixture=root/"readback_private"
    source=load(fixture/"normal/NATIVE.npz")
    affected=load(fixture/"normal_only/NATIVE.npz")
    plan=read(root/"FROZEN_INPUTS.json")
    damaged_counts={"vertices":int(np.unique(source["loops"][np.any(source["raw"]!=affected["raw"],axis=1)]).size),
                    "encoded_corners":int(np.count_nonzero(np.any(source["raw"]!=affected["raw"],axis=1))),
                    "actual_changed_corners":int(np.count_nonzero(np.any(source["normal"]!=affected["normal"],axis=1)))}
    simple_controls={}
    for label in ("normal_only","repeat_normal","lighting_only","occluded","repeat_damage"):
        native=load(fixture/label/"NATIVE.npz")
        by_view={}
        norm_start=label=="repeat_damage"
        anchor_dir=fixture/("normal_only" if norm_start else "normal")
        reference=affected if norm_start else source
        metadata=read(fixture/label/"RESULT.json")
        original=read(anchor_dir/"RESULT.json")
        for role in VIEWS:
            with Image.open(fixture/label/f"{role}.png") as im, Image.open(anchor_dir/f"{role}.png") as previous:
                rgba=np.asarray(im.convert("RGB"),dtype=float)
                prior=np.asarray(previous.convert("RGB"),dtype=float)
                diffuse=rgba-prior
            rays=load(fixture/label/f"{role}_RAYS.npz")["faces"]
            by_view[role]={"same_pixels":not bool(np.any(diffuse)),"max_channel_dn":float(np.abs(diffuse).max()),
                           "foreground_pixels":int(np.count_nonzero(rays==-2)),
                           "owned_skin_pixels":int(np.count_nonzero(rays>=0))}
        simple_controls[label]={"geometry_and_normals":{k:k in native and np.array_equal(reference[k],native[k])
                                                        for k in reference},
                                "same_lighting":metadata["states"]["scene_lighting"]==original["states"]["scene_lighting"],
                                "visual":by_view}
    put(root/"BASELINE_AND_CONTROLS.json",{"fixture":pin(root/"FROZEN_INPUTS.json"),"exact_damage_count":damaged_counts,
          "facts":simple_controls,
          "fixture_label_erratum":"The actual archived and recomputed source position is under the image-right eye. The frozen manifest’s text 'beneath the lip' is a label error, without a change to source region, native indices, cameras or scores.",
          "model_calls":0})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest="action",required=True)
    p=subs.add_parser("prepare")
    p.add_argument("generation")
    s=subs.add_parser("score")
    s.add_argument("generation")
    s.add_argument("candidate",type=Path)
    s.add_argument("--modifier",default="Human Eye · Local Shading")
    s.add_argument("--label",default="ordinary")
    s.add_argument("--existing-readback",action="store_true")
    l=subs.add_parser("lab")
    l.add_argument("generation")
    c=subs.add_parser("controls")
    c.add_argument("generation")
    args=cli.parse_args()
    root=RAW/args.generation
    if args.action=="prepare":
        prepare(root)
    elif args.action=="score":
        score(root,args.candidate,args.modifier,args.label,args.existing_readback)
    elif args.action=="lab":
        lab_control(root)
    else:
        controls(root)
