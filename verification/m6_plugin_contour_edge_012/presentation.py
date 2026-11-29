"""Render a neutral side-by-side from the first saved development counterexample."""
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_plugin_reference_contour_011"))
from blind_comparison import panel
from run_engineering import checked, identity, read, save

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012")
DEV = RAW/"engineering/development"


def main():
    score = read(DEV/"independent_score_001/RESULT.json")
    failing = read(checked(score["first_failure"]))
    case = read(checked(failing["case"]))
    observed = read(checked(case["live"]["analysis"]))
    x0, y0, x1, y1 = observed["focus"]["window"]
    bounds = (max(0,x0-84), max(0,y0-30), min(1000,x1+65), min(1400,y1+31))
    pins = (case["live"]["reference"], case["before"]["front"], case["after"]["front"])
    dest = RAW/"appearance"
    dest.mkdir(exist_ok=False)
    font = "C:/Windows/Fonts/msyh.ttc"
    title = ImageFont.truetype(font, 32)
    small = ImageFont.truetype(font, 24)
    canvas = Image.new("RGB", (1280, 728), "#f6f8fa")
    mark = ImageDraw.Draw(canvas)
    mark.text((27,14), "肩袖轮廓 · 同一正交机位", font=title, fill="#152a3a")
    for col, text, pin in zip((27,440,853), ("全身参照", "修改前", "保存后独立重开"), pins, strict=True):
        mark.text((col,72), text, font=small, fill="#152a3a")
        image_path = checked(pin)
        canvas.paste(panel(image_path,(400,388)), (col,112))
        canvas.paste(panel(image_path,(400,196),bounds), (col,518))
    png = dest/"COMPARISON.png"
    canvas.save(png, optimize=True)
    print(save(dest/"SOURCE.json", {"result": identity(png), "same_image_box": bounds,
                                    "references": list(pins), "counterexample": score["first_failure"]}))


if __name__ == "__main__":
    main()
