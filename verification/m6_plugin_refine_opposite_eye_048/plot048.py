"""Draw the verified 7 mm profiles in the plot format used by 037."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from native048 import RAW, load

FONT = Path("C:/Windows/Fonts/msyh.ttc")
BOLD = Path("C:/Windows/Fonts/msyhbd.ttc")
COLORS = {"left": "#2566B1", "base": "#637188", "subtle": "#9D614D", "light": "#BC650B"}


def render():
    source = load(RAW/"registered_profile/RESULT.json")
    binding = load(RAW/"registration/BASELINE_BINDING.json")
    left = binding["baseline_sections"]["reference"]["continuous_front"]
    assert left["status"] == "measured"
    right = {key: item["profile"] for key,item in source["states"].items()}
    curves = {"left": sorted((-x, y) for x,y in left["profile_vs_own_chord_mm"]),
              **{key: row["profile_vs_own_chord_mm"] for key,row in right.items()}}
    labels = {"left": "蓝框左眼下", "base": "橙框修前", "subtle": "橙框轻微档", "light": "橙框轻档"}
    page = Image.new("RGB", (1600, 940), "#F4F6F9")
    draw = ImageDraw.Draw(page)
    typeface = lambda size, bold=False: ImageFont.truetype(str(BOLD if bold else FONT), size)
    ink, quiet = "#15263D", "#415771"
    draw.text((58, 42), "风持眼下 · 双侧 7 毫米横截面", fill=ink, font=typeface(50, True))
    draw.text((60, 115), "各侧用自己的端点连线为零。线下是局部凹入，线上是局部凸起。",
              fill=quiet, font=typeface(27))
    for i, key in enumerate(curves):
        x = 70 + i*365
        draw.line((x, 193, x+64, 193), fill=COLORS[key], width=7)
        draw.text((x+78,179), labels[key], fill=ink, font=typeface(24))
    left_x, top, right_x, bottom = 168, 248, 1498, 748
    y_min, y_max = -.8, .8

    def point(x,y):
        return (left_x+(x+3.5)/7*(right_x-left_x), bottom-(y-y_min)/(y_max-y_min)*(bottom-top))

    draw.rectangle((left_x,top,right_x,bottom), fill="#FFFFFF", outline="#D7DFE9", width=2)
    for t in (-.8,-.6,-.4,-.2,0,.2,.4,.6,.8):
        x,y = point(-3.5,t)
        draw.line(((x,y),point(3.5,t)), fill="#B8C1CE" if t == 0 else "#E9EDF3", width=2)
        draw.text((x-19, y), "0" if t == 0 else f"{t:.1f}", fill=quiet, font=typeface(21), anchor="rm")
    for t in (-3.5,-3,-2,-1,0,1,2,3,3.5):
        x,y = point(t,y_min)
        draw.line(((x,y),point(t,y_max)), fill="#B8C1CE" if t == 0 else "#E9EDF3", width=2)
        draw.text((x,y+17), f"{t:g}", fill=quiet, font=typeface(21), anchor="mt")
    for key, curve in curves.items():
        assert all(y_min <= y <= y_max for _,y in curve)
        draw.line([point(x,y) for x,y in curve], fill=COLORS[key], width=6, joint="curve")
        center = left if key == "left" else right[key]
        cx,cy = point(0,-center["distance_centre_to_own_chord_mm"])
        draw.ellipse((cx-6,cy-6,cx+6,cy+6), fill=COLORS[key])
    draw.text((left_x,815), "靠鼻侧     ←     横向偏移（毫米）     →     靠外眼角", fill=ink, font=typeface(26))
    draw.text((left_x,870), "纵轴：相对端点高度（毫米）。蓝线是配准后的一条参考线，比较限于这条线。",
              fill=quiet, font=typeface(24))
    out = RAW/"visual"/"BILATERAL_SECTION_7MM.png"
    with out.open("xb") as target:
        page.save(target, format="PNG", optimize=True)


if __name__ == "__main__":
    render()
