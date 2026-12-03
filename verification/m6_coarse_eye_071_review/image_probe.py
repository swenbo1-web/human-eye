"""One retrospective optical screen from eye corners alone. Score native witnesses afterwards."""
import json
from pathlib import Path

import numpy as np
from PIL import Image


ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind")
HERE=Path(__file__).resolve().parent


def luminance(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"),dtype=float) @ np.array([.2126,.7152,.0722])


def candidates(eyes, current, diagnostic):
    # The strength of a boundary whose light-to-dark direction reverses under one intervention.
    contrast = np.zeros(current.shape)
    reversal=[]
    for axis in (0,1):
        a=np.diff(current,axis=axis,append=np.take(current,[-1],axis=axis))
        b=np.diff(diagnostic,axis=axis,append=np.take(diagnostic,[-1],axis=axis))
        strength=np.minimum(abs(a),abs(b))
        accepted=np.where((a*b<0)&(strength>=3),strength,0)
        reversal.append(accepted)
        contrast+=accepted
    options=[]
    for side,corners in eyes.items():
        left,right=sorted(corners)
        w=right[0]-left[0]
        xx,yy=np.meshgrid(np.arange(int(left[0]-.1*w),int(right[0]+.1*w)+1),
                          np.arange(int(min(left[1],right[1])),int(max(left[1],right[1])+.42*w)+1))
        lid=left[1]+(xx-left[0])*(right[1]-left[1])/w
        valid=yy>=lid+.10*w
        mass=np.where(valid,contrast[yy,xx],0.)
        summed=np.pad(mass,((1,0),(1,0))).cumsum(0).cumsum(1)
        half_x,half_y=round(.09*w),round(.07*w)
        for y in range(half_y,mass.shape[0]-half_y,3):
            for x in range(half_x,mass.shape[1]-half_x,3):
                if not valid[y,x]: continue
                a,b,c,d=x-half_x,y-half_y,x+half_x+1,y+half_y+1
                score=float(summed[d,c]-summed[b,c]-summed[d,a]+summed[b,a])
                if score<=1e-7: continue
                center=[int(xx[y,x]),int(yy[y,x])]
                box=[center[0]-half_x,center[1]-half_y,center[0]+half_x+1,center[1]+half_y+1]
                options.append({"screen_side":side,"center":center,"image_box":box,"mass_dn":round(score,5),"w":w})
    selected=[]
    for row in sorted(options,key=lambda r:(-r["mass_dn"],*r["center"])):
        if any(np.linalg.norm(np.subtract(row["center"],r["center"]))<.20*row["w"] for r in selected):
            continue
        a,b,c,d=row["image_box"]
        first,second=sorted(eyes[row["screen_side"]])
        x,y=np.meshgrid(np.arange(a,c),np.arange(b,d))
        lid=first[1]+(x-first[0])*(second[1]-first[1])/row["w"]
        interior=y>=lid+.10*row["w"]
        patches=np.stack([np.where(interior,z[b:d,a:c],0.) for z in reversal])
        axis,y0,x0=np.unravel_index(int(np.argmax(patches)),patches.shape)
        row["strongest_edge"]=[[int(a+x0),int(b+y0)],[int(a+x0+(axis==1)),int(b+y0+(axis==0))]]
        selected.append(row)
        if len(selected)==3:break
    return selected


def run():
    config=json.loads((ROOT/"public/APPROVED.json").read_bytes())
    base=luminance(ROOT/"controls_001/baseline/front.png")
    results={}
    for name,path in [("shading_disabled","controls_002/no_custom_normal"),("light_shift","controls_002/light_shift"),
                      ("unchanged_render","controls_001/repeat")]:
        results[name]=candidates(config["eyes"],base,luminance(ROOT/path/"front.png"))
    witnesses=json.loads((ROOT/"witnesses_001/witness/ACTUAL.json").read_bytes())["records"]
    for options in results.values():
        for r in options:
            a,b,c,d=r["image_box"]
            r["known_071_points_inside_after_ranking"]=[w["point"]["triangle"] for w in witnesses
                if a<=w["point"]["front_native_pixel"][0]<c and b<=w["point"]["front_native_pixel"][1]<d]
    out={"scope":"Retrospective Wind, fixed frontal rough bands. Pixel change under a rendering control only; this is not yet a full-scene proof, a material diagnosis, a new blind holdout, or permission to alter pixels or polygons.",
         "input":"Two pairs of coarse eye corners, two unmarked native 1440x1440 renders; both eyes eligible. Per-pixel sign-reversed adjacent luma edges at >=3 DN in each render. Top three disjoint-centre windows by reversal mass; widths 0.18 eye span, heights 0.14.",
         "results":results}
    (HERE/"IMAGE_PROBE.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(results))


if __name__=="__main__":
    run()
