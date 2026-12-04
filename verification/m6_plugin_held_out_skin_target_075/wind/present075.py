"""Draw only supported sections over the stored native-resolution photos."""
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from wind075 import ARCHIVE, LINES, RAW, SOURCE, load, receipt, write, xyz_to_pixel

FONT="C:/Windows/Fonts/msyh.ttc"
COLORS={"registered_horizontal":"#ffa958","longitudinal":"#ffe069", "parallel_lid_0p5":"#7af1d6",
        "parallel_cheek_1p0":"#c1a7ff"}
NAMES={"registered_horizontal":"H  中央横线", "longitudinal":"V  向脸颊纵线",
       "parallel_lid_0p5":"L  向睑缘 0.5 mm", "parallel_cheek_1p0":"C  向脸颊 1 mm"}


def open_image(record):
    if receipt(record["path"])["sha256"]!=record["sha256"]:
        raise ValueError("Existing original photo changed")
    with Image.open(record["path"]) as original:
        return original.convert("RGB")


def project(point,camera):
    uv=xyz_to_pixel(point,{**camera,"resolution":camera["full_resolution"]})
    if camera["crop"]:
        uv-=np.asarray(camera["crop"][:2])
    return tuple(map(float,uv))


def write_label(draw,pos,text,*,color="white",size=20):
    font=ImageFont.truetype(FONT,size)
    a,b,c,d=draw.textbbox((0,0),text,font=font)
    x,y=pos
    draw.rounded_rectangle((x-6,y-3,x+c+6,y+d+4),radius=5,fill="#15242e")
    draw.text((x,y),text,font=font,fill=color)


def overlay(draft,reading,original,role,output):
    canvas=open_image(original)
    draw=ImageDraw.Draw(canvas)
    camera=original["camera"]
    sides=("target","reference") if role=="portrait" else ("target",)
    anchors={}
    for side in sides:
        for number,label in enumerate(LINES):
            rows=reading["lines"][label][side]["points"]
            points=[]
            for row in rows:
                point=(row.get("front") or row.get("front_first"))
                if point:
                    points.append(project(point["world"],camera))
                else:
                    points.append(None)
            color=COLORS[label]
            for i in range(len(rows)-1):
                start,end=points[i:i+2]
                a,b=rows[i:i+2]
                if start is None or end is None:
                    continue
                if a["status"]==b["status"]=="measured":
                    draw.line((start,end),fill="#14222c",width=6)
                    draw.line((start,end),fill=color,width=3)
                elif i%2==0:
                    draw.line((start,end),fill="#14222c",width=4)
                    draw.line((start,end),fill="#ffffff",width=2)
            for i in (0,len(rows)//2,len(rows)-1):
                point=points[i]
                if point is not None:
                    x,y=point
                    draw.ellipse((x-3,y-3,x+3,y+3),outline="#111921",
                                 fill=color if rows[i]["status"]=="measured" else "#ffffff")
            if label=="registered_horizontal":
                anchors[side]=points[len(rows)//2]
            if side=="target":
                x,y=points[0] if label=="longitudinal" else points[-1]
                # Labels do not encode a proposed repair site or writable point.
                text_x=x+11 if label!="longitudinal" else x-5
                text_y=y-25 if label=="parallel_lid_0p5" else y+3
                if label=="registered_horizontal": text_y=y-7
                if label=="parallel_cheek_1p0": text_y=y+12
                write_label(draw,(text_x,text_y),NAMES[label][0],color=color,size=17)
    if role=="portrait":
        for side,name,color,shift in (("reference","左眼  ·  局部对侧参照","#90d9ff",-115),
                                     ("target","右眼  ·  实测区域","#ffbd87",-65)):
            x,y=anchors[side]
            write_label(draw,(x+shift,y+48),name,color=color,size=18)
    labels=" / ".join(NAMES.values())
    write_label(draw,(30,31),f"风持 {draft}  |  {labels}",size=21 if role=="portrait" else 17)
    write_label(draw,(30,65),"原像素叠图  ·  彩线为两视提供同层样点  ·  白虚线为未定  ·  无新试笔",size=18)
    canvas.save(output)
    return {"annotated":receipt(output),"original":receipt(original["path"]),"projection_camera":camera,
            "canvas_size":list(canvas.size),"legend":"Guide shows historical physical section locations; neighboring colored points do not establish continuously visible oblique surface."}


def main():
    start=perf_counter_ns()
    target=RAW/"presentation_001"
    target.mkdir(exist_ok=False)
    parent=SOURCE/"presentation/wind_001/open_images/PRESENTATION.json"
    sources=load(parent)["same_pose_photo_receipts"]
    stages={}
    for stage,alias in (("before","修前"),("052","既有稿"),("068","稿件 1")):
        pinned=sources[alias]["output"]["images"]
        reading=load(RAW/"reading_001"/stage/"READINGS.json")
        stages[stage]={role:overlay(stage,reading,pinned[role],role,target/(stage+"_"+role+".png"))
                       for role in ("portrait","target_angle")}
    write(target/"PRESENTATION.json", {"same_source_068_photo_receipts":receipt(parent), "drafts":stages,
                                     "wall_ns":perf_counter_ns()-start})


if __name__=="__main__":
    main()
