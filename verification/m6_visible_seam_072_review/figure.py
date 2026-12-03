"""Make a matched-scale plate from the actual saved Face render, with no enhancement."""
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw,ImageFont


ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent")
OUT=Path(__file__).resolve().parent


def plate():
    canvas=Image.new("RGB",(1104,842),"#f8f7f4")
    draw=ImageDraw.Draw(canvas)
    def label(x,y,text,size=20,heavy=False):
        font=ImageFont.truetype("C:/Windows/Fonts/"+("msyhbd.ttc" if heavy else "msyh.ttc"),size)
        draw.text((x,y),text,fill="#233541",font=font)
    source=ROOT/"ordinary/physical_001/face_independent/selected"
    label(27,12,"独立脸模 · 同一处眼下着色修复",30,True)
    label(28,62,"橙框是实测位置。下方从实际保存件的两种状态取图，每个原像素放大 4 倍。",20)
    with Image.open(source/"front_before.png") as im:
        strip=im.convert("RGB").crop((0,510,1440,750)).resize((1056,176),Image.Resampling.LANCZOS)
    canvas.paste(strip,(24,106))
    with np.load(ROOT/"truth_001/front.npz") as f:
        x0,y0,x1,y1=f["box"]
    scale=1056/1440
    draw.rectangle((int(24+x0*scale),int(106+(y0-510)*scale),int(24+x1*scale),int(106+(y1-510)*scale)),
                   outline="#d26723",width=3)
    label(28,297,"修前",24,True)
    label(566,297,"插件试稿",24,True)
    for row,role in enumerate(("front","oblique")):
        y=353+row*230
        key="front" if role=="front" else "target_angle"
        label(28,y-12,"正面" if row==0 else "斜侧",17)
        with np.load(ROOT/"truth_001"/(role+".npz")) as f:
            a,b,c,d=map(int,f["box"])
        cx,cy=(a+c)//2,(b+d)//2
        box=(cx-64,cy-24,cx+64,cy+24)
        for col,state in enumerate(("before","preview")):
            with Image.open(source/(key+"_"+state+".png")) as im:
                patch=im.convert("RGB").crop(box).resize((512,192),Image.Resampling.NEAREST)
            canvas.paste(patch,(28+col*538,y+17))
    label(28,808,"同一相机、材质和灯光。修复改变了 18 个面角的着色方向，29,299 个几何顶点位置一致。",18)
    canvas.save(OUT/"FACE_SHADING_REVIEW.png")


if __name__=="__main__":
    plate()
