"""Make a lossless two-times zoom from the audited original-lit RGB samples."""
import json
from hashlib import sha256
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
from cold_evidence import ROOT, read, checked, rgb


def main():
    cold=read(HERE/"COLD.json")
    width,height=176,104
    scale=2
    gutter=12
    block=width*scale
    canvas=Image.new("RGB",(block*3+gutter*4,576),(247,248,246))
    draw=ImageDraw.Draw(canvas)
    font=lambda px:ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",px)
    draw.text((gutter,4),"Lee 眼下底色 · 同机位原光正脸局部",font=font(24),fill="#142623")
    for i,label in enumerate(("修前","099 实际试后","同源健康参照")):
        draw.text((gutter+i*(block+gutter),44),label,font=font(18),fill="#263d39")
    for idx,(name,slot,pub,label) in enumerate((
        ("full","b_final_full_revert_004/texture","reused_001","原选框　恢复 195 / 197 个纹素"),
        ("holdout","b_final_saved_holdout_004/holdout","holdout_001_corrected","独立新色斑　恢复 54 / 54 个纹素"),
    )):
        data=cold[name]
        outcome=read(ROOT/"engineering"/slot/"RESULT.json")
        originals={v["role"]:checked(v) for v in outcome["review_originals"]}
        ref=checked(read(ROOT/"fixture"/pub/"PUBLIC.json")["cases"]["healthy"]["views"]["front"]["file"])
        box=data["rectangle"]
        x=(box["x1"]+box["x2"]-width)//2
        y=(box["y1"]+box["y2"]-height)//2
        crop=(x,y,x+width,y+height)
        row_top=78+idx*249
        for i,img in enumerate([originals["front_before"],originals["front_preview"],ref]):
            raw=rgb(img)
            if i<2:
                field=("before_rgb_sha256","after_rgb_sha256")[i]
                assert sha256(raw.tobytes()).hexdigest()==data["pictures"]["front"][field]
            local=Image.fromarray(raw).crop(crop).resize((block,height*scale),resample=Image.Resampling.NEAREST)
            canvas.paste(local,(gutter+i*(block+gutter),row_top))
        draw.text((gutter,row_top+height*scale+2),label,font=font(17),fill="#263d39")
    canvas.save(HERE/"LOCAL_COLOUR.png",optimize=True)


if __name__=="__main__":
    main()
