"""Plot the sealed engineering trial in native millimetres without using rendered texture as geometry."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
CASE = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-ORDINARY-INTENT-039/engineering/ordinary_004/B_midgap")


def draw():
    facts = json.loads((HERE / "RESULTS.json").read_bytes())["archived_occluded_surface"]
    native_hits = json.loads((CASE / "FIRST_HITS.json").read_bytes())
    plate = np.array(native_hits["foreground_mesh"]["world_vertices"])
    center = plate[:,1:].mean(axis=0)
    with np.load(CASE / "NATIVE_BEFORE.npz") as source:
        triangle = source["world"][source["triangles"][facts["hidden_native_face"]]]
    chart = Image.new("RGB", (1130,565), "white")
    pen = ImageDraw.Draw(chart)
    ink, muted, blue, orange = "#1b2f3b", "#516470", "#217490", "#b85220"
    def label(x,y,txt,size=22,color=ink,bold=False):
        font = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",size)
        pen.text((x,y),txt,font=font,fill=color,anchor="lt")
    def project(v):
        y,z=(v[1:]-center)*1000
        return (round(260+420*y),round(194-420*z))
    vertices = [project(v) for v in triangle]
    label(38,26,"风持眼下　挡片落在一个变形三角面的内部",33,bold=True)
    label(39,79,"按登记方向投影 · 原生面 50579",22,blue)
    pen.polygon(vertices,fill="#d9edf3",outline=blue,width=3)
    for x,y in vertices:
        pen.ellipse((x-5,y-5,x+5,y+5),fill=blue)
    pen.polygon([project(v) for v in plate],fill="#eba77e",outline=orange,width=2)
    pen.line([(250,190),(177,153),(49,153)],fill=orange,width=2)
    label(48,123,"窄挡片",20,orange)
    pen.line((61,506,145,506),fill=blue,width=3)
    label(61,515,"0.20 毫米",18,muted)
    pen.line((520,90,520,489),fill="#d7dfe4",width=2)
    label(557,82,"同一皮肤点距前景的深度",24,blue,bold=True)
    label(557,132,"三个顶点都在这块挡片之外。",22)
    label(557,173,"挡片后面，面内的皮肤仍随顶点一起移动。",22)
    base_x = 662
    for y, text, gap in zip((278,345),("修前","试稿"),facts["same_point_behind_foreground_mm_before_after"],strict=True):
        end_x = round(base_x+95*gap)
        label(557,y-14,text,20)
        pen.line((base_x,y,end_x,y),fill=blue,width=7)
        pen.ellipse((end_x-5,y-5,end_x+5,y+5),fill=blue)
        label(end_x-100,y-30,f"{gap:.3f} 毫米",17,muted)
    pen.line((base_x,253,base_x,365),fill=orange,width=3)
    label(655,373,"前景平面",15,orange)
    label(557,424,f"实际向外移动 {facts['same_material_point_outward_change_mm']:.3f} 毫米",25,bold=True)
    label(557,477,"本次隔离试稿已撤回，未保存。",20,muted)
    chart.save(HERE/"OCCLUDED_PATCH.png")


if __name__ == "__main__":
    draw()
