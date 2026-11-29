"""Make a paired fixed-camera visual from independently reopened engineering saves."""
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_reference_contour_011"))
from blind_comparison import panel
from run_engineering_013 import RAW,checked,identity,read,save


def main():
    rows = []
    for stage,generation in (("development","receipt_recovery_001"),("holdout","attempt_001")):
        archive = read(RAW/"engineering"/stage/generation/"RESULT.json")
        cases = [read(checked(record)) for record in archive["slots"]]
        first = next(case for case in cases if case["status"]=="local_deviation")
        zone = read(checked(first["live"]["analysis"]))["focus"]["window"]
        x0,y0,x1,y1 = zone
        crop = (max(0,x0-96),max(0,y0-38),min(1000,x1+96),min(1400,y1+38))
        rows.append({"stage":stage,"crop":crop,"images":[first["live"]["reference"],first["before"]["front"],first["after"]["front"]],
                     "saved":first["live"]["saved"],"readback":first["after"]["geometry"]})
    folder = RAW/"appearance"
    folder.mkdir(exist_ok=False)
    font = "C:/Windows/Fonts/msyh.ttc"
    title = ImageFont.truetype(font,34)
    label = ImageFont.truetype(font,23)
    sub = ImageFont.truetype(font,18)
    canvas = Image.new("RGB",(1312,1116),"#f6f8fa")
    draw = ImageDraw.Draw(canvas)
    draw.text((24,16),"肩袖轮廓 · 保存与独立重开",font=title,fill="#152a3a")
    draw.text((25,65),"相同正交机位与透明度参照",font=sub,fill="#466377")
    columns = (24,452,880)
    for xp,heading in zip(columns,("同姿态参照","修改前","实际保存后"),strict=True):
        draw.text((xp,103),heading,font=label,fill="#152a3a")
    for xp,ref in zip(columns,rows[0]["images"],strict=True):
        canvas.paste(panel(checked(ref),(406,430)),(xp,139))
    for i,row in enumerate(rows):
        ypos = 627 + 237*i
        draw.text((24,ypos-38),("开发例","同角色留出例")[i],font=label,fill="#152a3a")
        for xp,ref in zip(columns,row["images"],strict=True):
            canvas.paste(panel(checked(ref),(406,200),row["crop"]),(xp,ypos))
    png = folder/"ENGINEERING_COMPARISON.png"
    canvas.save(png,optimize=True)
    print(save(folder/"SOURCE.json",{"image":identity(png),"rows":rows}))


if __name__=="__main__":
    main()
