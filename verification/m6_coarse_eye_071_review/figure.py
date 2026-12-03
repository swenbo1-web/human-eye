"""Make a measurement plate from the actual 1440px frontal image and certified points."""
from pathlib import Path
import json

import numpy as np
from PIL import Image, ImageDraw, ImageFont


HERE=Path(__file__).resolve().parent
ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/wind")


def run():
    donor=json.loads((HERE/"DONOR.json").read_bytes())["records"][-2:]
    selection=json.loads((HERE/"IMAGE_PROBE.json").read_bytes())["results"]["shading_disabled"][0]
    cam=json.loads((ROOT/"public/APPROVED.json").read_bytes())["cameras"]["front"]
    matrix=np.array(cam["world_camera"]); size=np.array(cam["full_resolution"])
    def project(p):
        local=(p-matrix[:3,3]) @ matrix[:3,:3]
        return np.floor(size*(.5+local[:2]*[1,-1]/cam["scale"])).astype(int)
    source=project(np.array(donor[0]["donor_point"]))
    target=np.array(donor[0]["pixel"])
    assert all(r["views"]["front_actual"]["same_surface_point"] for r in donor)
    with Image.open(ROOT/"controls_001/baseline/front.png") as original:
        rgb=original.convert("RGB")
    fig=Image.new("RGB",(1110,630),"#f7f5f0")
    draw=ImageDraw.Draw(fig)
    def label(pos,text,size=21,bold=False):
        font=ImageFont.truetype("C:/Windows/Fonts/"+("msyhbd.ttc" if bold else "msyh.ttc"),size)
        draw.text(pos,text,fill="#253645",font=font)
    label((29,15),"风持眼下 · 插件该看的位置",30,True)
    label((29,62),"上图是同一张正脸。蓝框标左侧来源，橙框标从双眼粗范围排在第一的窗口。",19)
    overview=(245,678,1301,880)
    fig.paste(rgb.crop(overview),(27,106))
    def mapped_rect(box,color):
        x1,y1,x2,y2=box
        draw.rectangle((27+x1-overview[0],106+y1-overview[1],27+x2-overview[0],106+y2-overview[1]),outline=color,width=2)
    mapped_rect([source[0]-20,source[1]-15,source[0]+20,source[1]+15],"#07759b")
    mapped_rect(selection["image_box"],"#dd5c25")
    label((29,321),"左眼 · 同源位置",23,True)
    label((563,321),"右眼 · 首选窗口中的色块",23,True)
    for (cx,cy),x0 in [(source,29),(target,563)]:
        # Identical pixel aperture and integer magnification; retain the original RGB.
        crop=(int(cx)-64,int(cy)-28,int(cx)+64,int(cy)+28)
        fig.paste(rgb.crop(crop).resize((512,224),Image.Resampling.NEAREST),(x0,365))
        x=x0+64*4+2
        draw.polygon([(x-5,358),(x+5,358),(x,364)],fill="#263a4a")
    label((29,597),"两处均由 Blender 正面和斜视认回。下图等比例放大 4 倍，箭头对准同一来源关系下的横向位置。",17)
    fig.save(HERE/"WIND_EYE_LOCATION.png")


if __name__=="__main__":
    run()
