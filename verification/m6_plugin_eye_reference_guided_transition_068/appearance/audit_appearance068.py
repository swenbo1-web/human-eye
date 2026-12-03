"""Relate the actual Wind images to scoped native factors and render-repeat residuals."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from run_appearance068 import FACTORS, R067, pin, put, read


CLASSES = {0:"non_skin_or_no_geometric_hit",1:"skin_with_possible_transition_corner",
           2:"skin_polygon_all_lid_protected",3:"other_or_mixed_read_only_skin"}
RGB={1:(30,194,172,76),2:(234,146,55,82),3:(123,145,181,43)}
LABELS={1:"含许可点的皮肤面",2:"整面在下睑硬保护内",3:"其他皮肤或边界混合，仅观察"}
ARMS={("g21_n21","g21_n22"):"normal_at_g21",("g22_n21","g22_n22"):"normal_at_g22",
      ("g21_n21","g22_n21"):"geometry_at_n21",("g21_n22","g22_n22"):"geometry_at_n22",
      ("g21_n21","g22_n22"):"joint",("g21_n21","repeat_g21_n21"):"same_state_repeat",
      ("original","g21_n21"):"normal_reencoding_reference"}


def load(path):
    with np.load(path,allow_pickle=False) as network:
        return {k:network[k] for k in network}


def delta(a,b):
    first=np.array(a,dtype=np.int16)
    second=np.array(b,dtype=np.int16)
    return np.abs(first-second).max(axis=2)


def summary(values, threshold):
    if not len(values):
        return {"count":0}
    return {"count":len(values),"average_abs_rgb_dn":float(values.mean()),
            "p95_abs_rgb_dn":float(np.quantile(values,.95)),
            "p99_abs_rgb_dn":float(np.quantile(values,.99)),
            "max_abs_rgb_dn":int(values.max()),"at_or_above_threshold":int(np.count_nonzero(values>=threshold)),
            "above_threshold_fraction":float(np.mean(values>=threshold))}


def add_world_to_screen_groups(native, settings):
    wall=set(settings["lid_ids"])
    editable=set(settings["transition_ids"]) - wall - set(settings["contralateral_ids"])
    assert len(editable)>0
    output=np.zeros(len(native["slots"]),np.uint8)
    for p,(start,count,slot) in enumerate(zip(native["start"],native["total"],native["slots"],strict=True)):
        corners=set(native["corners"][start:start+count])
        if slot not in settings["skin_slots"]:
            continue
        if corners & editable:
            output[p]=1
        elif corners <= wall:
            output[p]=2
        else:
            output[p]=3
    return output


def one_ring(native, tri):
    corner=native["faces"][tri]
    found=np.isin(native["corners"],corner)
    return np.flatnonzero(np.add.reduceat(found.astype(np.int16),native["start"])>0)


def fonts():
    reg="C:/Windows/Fonts/msyh.ttc"
    bold="C:/Windows/Fonts/msyhbd.ttc"
    return {size:ImageFont.truetype(bold if size in {26,32,38} else reg,size) for size in (16,18,22,26,32,38)}


def overlay(path, base_image, base_rays, scope, view, model_box):
    width,height=base_image.size
    canvas=Image.new("RGBA",(width,height+100),(248,249,251,255))
    canvas.paste(base_image.convert("RGBA"),(0,0))
    fill=np.zeros((*scope.shape,4),np.uint8)
    for code,palette in RGB.items():
        fill[scope==code]=palette
    left,top,right,bottom=base_rays["query_box"]
    canvas.alpha_composite(Image.fromarray(fill), (left,top))
    draw=ImageDraw.Draw(canvas)
    font=fonts()
    if view=="front":
        draw.rectangle(tuple(model_box),outline=(236,245,249,225),width=2)
    for i,(name,letter,top_label) in enumerate(
            (("registered","A","已登记的眼下皮肤"),("protected_model","B","模型圈中的保护面"))):
        row=base_rays["hits"][name]
        x,y=row["pixel"]
        in_front=row["same_geometric_first_point"]
        color=(32,230,202,255) if i==0 else (255,179,67,255)
        draw.ellipse((x-10,y-10,x+10,y+10),outline=color,width=3)
        target=(x+110,y+77) if i==0 else (x+110,y-58)
        if target[0]>1180:
            target=(x-230,target[1])
        draw.line((x,y,*target),fill=color,width=3)
        text=f"{letter}  {top_label}"
        if not in_front:
            text+="（该视角非首层）"
        l,t=float(target[0]),float(target[1])-14
        tw=draw.textlength(text,font=font[22])
        if l+tw>width-16:
            l=width-tw-20
        draw.rounded_rectangle((l-8,t-4,l+tw+8,t+28),radius=7,fill=(20,29,44,235),outline=color,width=2)
        draw.text((l,t),text,font=font[22],fill=(248,251,254,255))
    draw.text((27,height+14),"实际相机与首层几何交点",font=font[26],fill=(29,39,58,255))
    x=427
    for code,label in LABELS.items():
        c=RGB[code]
        draw.rounded_rectangle((x,height+19,x+23,height+40),radius=5,fill=(*c[:3],255))
        draw.text((x+32,height+13),label,font=font[22],fill=(29,39,58,255))
        x+=int(draw.textlength(label,font=font[22]))+65
    draw.text((27,height+55),"颜色只标范围，不代表损伤或准许改动。A / B 使用两份原生读数；半透明材质的最终遮挡另计。",
              font=font[22],fill=(59,69,87,255))
    canvas.convert("RGB").save(path,format="PNG",compress_level=5)
    return pin(path)


def pairwise_panel(path, recorded, box, render_cases, headline):
    w,h=box[2]-box[0],box[3]-box[1]
    extra=120
    panel=Image.new("RGB",(w*3+72,2*(h+48)+extra),(248,249,250))
    draw=ImageDraw.Draw(panel)
    f=fonts()
    draw.text((22,17),headline,font=f[32],fill=(18,28,44))
    draw.text((22,62),"四格只替换诊断区对应的形状或着色方向，材质、灯光、相机和前景共用",font=f[18],fill=(71,82,101))
    rows=(("g21_n21","V21 形状 / 原着色"),("g21_n22","V21 形状 / V22 着色"),
          ("g22_n21","V22 形状 / 原着色"),("g22_n22","V22 形状 / V22 着色"))
    for k,(key,title) in enumerate(rows):
        x=24+(w+12)*(k%2)
        y=99+(h+47)*(k//2)
        draw.text((x,y),title,font=f[18],fill=(24,40,59))
        panel.paste(render_cases[key].crop(box).convert("RGB"),(x,y+30))
        draw.rectangle((x,y+30,x+w,y+30+h),outline=(212,222,234),width=1)
    x=24+2*(w+12)
    draw.text((x,99),"原始视图（同一角色范围）",font=f[18],fill=(24,40,59))
    panel.paste(recorded.crop(box).convert("RGB"),(x,129))
    draw.text((x,99+(h+47)),"同态重渲（噪声基准）",font=f[18],fill=(24,40,59))
    panel.paste(render_cases["repeat_g21_n21"].crop(box).convert("RGB"),(x,129+h+47))
    panel.save(path,format="PNG",compress_level=5)
    return pin(path)


def analyze(experiment,output):
    tick=perf_counter_ns()
    output.mkdir(parents=True,exist_ok=False)
    freeze=read(experiment/"FROZEN.json")
    settings=freeze["recipe"]
    archived=read(Path(freeze["ordinary_camera_receipt"]["path"]))
    data={case:read(experiment/case/"ACTUAL.json") for case in FACTORS}
    vectors={case:load(experiment/case/"EVALUATED.npz") for case in FACTORS}
    native=load(experiment/"read_v21"/"NATIVE.npz")
    native_22=load(experiment/"read_v22"/"NATIVE.npz")
    shades=add_world_to_screen_groups(native,settings)
    groups={k:one_ring(native,anchor["triangle"]) for k,anchor in settings["anchors"].items()}
    any_moved=np.linalg.norm(vectors["g22_n21"]["coords"]-vectors["g21_n21"]["coords"],axis=1)>0
    rings={}
    for key, polygons in groups.items():
        corners=np.concatenate([native["corners"][native["start"][i]:native["start"][i]+native["total"][i]] for i in polygons])
        all_corners=np.unique(corners)
        loops=np.concatenate([np.arange(native["start"][i],native["start"][i]+native["total"][i]) for i in polygons])
        lid=set(settings["lid_ids"])
        rings[key]={"native_polygons":list(map(int,polygons)),
                    "native_vertices":len(all_corners), "composite_moved_corners":int(any_moved[all_corners].sum()),
                    "source_v22_moved":int(np.count_nonzero(np.linalg.norm(native_22["coords"][all_corners]-native["coords"][all_corners],axis=1))),
                    "all_raw_pinned_triangle_corners_protected":all(int(i) in lid for i in native["faces"][settings["anchors"][key]["triangle"]]),
                    "native_held_normal_reencode_max_deg": {
                        arm:float(vectors[arm]["angles_error_deg"][loops].max(initial=0)) for arm in FACTORS}}
    assert np.array_equal(vectors["g21_n21"]["coords"],vectors["g21_n22"]["coords"])
    assert np.array_equal(vectors["g22_n21"]["coords"],vectors["g22_n22"]["coords"])
    assert np.array_equal(vectors["g21_n21"]["wanted"],vectors["g22_n21"]["wanted"])
    assert np.array_equal(vectors["g21_n22"]["wanted"],vectors["g22_n22"]["wanted"])
    result={}
    for view,view_detail in settings["views"].items():
        baseline_rays=data["g21_n21"]["rays"][view]
        candidate_rays=data["g22_n21"]["rays"][view]
        assert baseline_rays["query_box"]==candidate_rays["query_box"]
        area=baseline_rays["query_box"]
        x0,y0,x1,y1=area
        a=np.load(experiment/"g21_n21"/f"{view}_polygons.npy",allow_pickle=False)
        b=np.load(experiment/"g22_n21"/f"{view}_polygons.npy",allow_pickle=False)
        assert a.shape==b.shape==(y1-y0,x1-x0)
        scopes=np.choose(a>=0,[np.zeros(a.shape,np.uint8),shades[np.maximum(a,0)]])
        actual_original=Image.open(Path(archived["images"][view]["path"])).convert("RGB")
        images={case:Image.open(Path(row["images"][view]["png"]["path"])).convert("RGB") for case,row in data.items()}
        crop={case:im.crop(area) for case,im in images.items()}
        noise=delta(crop["g21_n21"],crop["repeat_g21_n21"])
        threshold=max(3,int(np.ceil(np.quantile(noise,.99)))+1)
        common=(a==b)&(scopes>0)
        masks={"unchanged_visible_skin_polygon":common,
               "nonmatching_first_polygon_any":(a!=b)&(scopes>0),"protected_same_first_polygon":common&(scopes==2)}
        for name,neighbor in groups.items():
            row=baseline_rays["hits"][name]
            (x,y)=row["pixel"]
            scale=settings["size"]/view_detail["scale"]/1000.
            fy,fx=np.mgrid[y0:y1,x0:x1]
            disk=(fx+.5-x)**2+(fy+.5-y)**2<=(2.0*scale)**2
            masks[name+"_same_first_in_native_one_ring"]=common&np.isin(a,neighbor)&disk
            if not row["same_geometric_first_point"]:
                # A visible patch beside an occluded sample does not certify the highlighted point.
                assert (name+"_same_first_in_native_one_ring") in masks
        cases={}
        for pair,label in ARMS.items():
            diff=delta(crop[pair[0]],crop[pair[1]])
            cases[label]={key:summary(diff[mask],threshold) for key,mask in masks.items()}
        report_board=pairwise_panel(output/f"{view}_factors.png",actual_original,area,images,
                                    {"front":"正面 · 形状与着色方向拆开看","oblique_a":"斜侧一 · 同一范围的对照",
                                     "oblique_b":"斜侧二 · 同一范围的对照"}[view])
        rendered=overlay(output/f"{view}_locations.png",actual_original,baseline_rays,scopes,view,settings["model_box"])
        available_counts=None
        if view=="front":
            lx,ty,rx,by=settings["model_box"]
            assert lx>=x0 and ty>=y0 and rx<=x1 and by<=y1
            regions=scopes[ty-y0:by-y0,lx-x0:rx-x0]
            available_counts={CLASSES[i]:int(np.count_nonzero(regions==i)) for i in CLASSES}
        result[view]={"baseline_geometric_hits":baseline_rays["hits"],"factor_geometry_hits":candidate_rays["hits"],
                      "raw_067":archived["images"][view],"study_overlay":rendered,"controlled_panel":report_board,
                      "control_repeat_statistics":summary(noise.ravel(),threshold),"threshold_abs_channel_dn":threshold,
                      "deltas":cases,"front_box_scope_counts":available_counts,
                      "archived_vs_native_reproduction":summary(delta(actual_original.crop(area),crop["original"]).ravel(),threshold)}
    report=output/"RESULTS.json"
    put(report,{"sealed_run":pin(experiment/"SUMMARY.json"),"native_one_rings":rings,"images":result,
                "comparison_basis":"Literal 1440 px image pixels, common first geometric polygon on skin; isolated proof does not infer alpha compositing. "
                "Restrict local metrics to an actual original native one-ring within physical 2 mm around the material witness. "
                "If the designated point does not land on its material polygon, any neighboring coverage cannot validate that point.",
                "native_factor_identity":"positions read back exactly between normal variants; requested loop normals exactly equal between geometry variants. "
                "Native normal-vector quantization/re-encoding residuals independently measured for each case.",
                "wall_ns":perf_counter_ns()-tick})


if __name__ == "__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("experiment",type=Path)
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    analyze(args.experiment,args.output)
