"""Plot measured native cross sections with identical axes across panels."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


BACKGROUND = "#F4F6F9"
INK = "#15263D"
TICK = "#3F5671"
CURVE = {"before": "#546784", "light": "#A86424", "subtle": "#007D79", "trial": "#694BA8"}
LABELS = {"before": "修前", "light": "原轻档", "subtle": "已保存轻微稿", "trial": "封存试稿"}
PROFILES = [("horizontal_quarter", "横向 · 半径的 1/4"), ("horizontal_half", "横向 · 半径的 1/2"),
            ("vertical_quarter", "纵向 · 半径的 1/4"), ("vertical_half", "纵向 · 半径的 1/2")]
XLIM = (-4.5, 4.5)
YLIM = (-.8, 1.12)


def plot(source, output, regular_font, bold_font):
    with source.open("rb") as stream:
        document = json.load(stream)
    if document["includes_private_truth"] or document["candidate_received_healthy_reference"]:
        raise ValueError("public figure requires no healthy target")
    picture = Image.new("RGB", (1540, 1330), BACKGROUND)
    brush = ImageDraw.Draw(picture)
    font = lambda size, strong=False: ImageFont.truetype(str(bold_font if strong else regular_font), size=size)
    title, secondary, small, card_title = font(42, True), font(24), font(17), font(23, True)
    brush.text((40, 26), "风持与 Face · 同尺度局部截面", font=title, fill=INK)
    brush.text((42, 94), "以各稿自己的两端连线为零，线下表示相对该连线较低。横纵轴均为毫米。", font=secondary, fill=TICK)
    names = (("wind", "风持"), ("face", "Face"))
    for col, (family, label) in enumerate(names):
        origin = 40 + col*750
        brush.text((origin, 144), label, font=card_title, fill=INK)
        stages = document["cases"][family]["stages"]
        x = origin + 150
        for name in stages:
            brush.line([(x, 164), (x+27, 164)], fill=CURVE[name], width=5)
            brush.text((x+36, 151), LABELS[name], font=small, fill=INK)
            x += 170
        for index, (profile, profile_label) in enumerate(PROFILES):
            upper = 200 + 274*index
            brush.rounded_rectangle((origin, upper, origin+710, upper+250), radius=16,
                                    outline="#D7DFE9", fill="#FFFFFF", width=1)
            rows = {name: stage["profiles"][profile] for name, stage in stages.items()}
            width = (3.5 if profile.endswith("quarter") else 7) if family == "wind" else (
                4.25 if profile.endswith("quarter") else 8.5)
            brush.text((origin+22, upper+14), profile_label + f" · {width:g} mm", font=card_title, fill=INK)
            if any(row["status"] != "measured" for row in rows.values()):
                brush.text((origin+22, upper+78), "未取得整段同层证据", font=secondary, fill=INK)
                brush.text((origin+22, upper+117), "截线跨入未确认的材质区域。", font=secondary, fill=TICK)
                continue
            left, top, right, bottom = origin + 69, upper + 66, origin + 686, upper + 204

            def pos(x_mm, z_mm):
                return (left+(x_mm-XLIM[0])/(XLIM[1]-XLIM[0])*(right-left),
                        bottom-(z_mm-YLIM[0])/(YLIM[1]-YLIM[0])*(bottom-top))

            for t in (-.8, -.4, 0, .4, .8):
                p = pos(XLIM[0], t)
                brush.line((p, pos(XLIM[1], t)), fill="#A6B4C4" if t == 0 else "#ECF0F5", width=2 if t == 0 else 1)
                brush.text((origin+9, p[1]-11), f"{t:g}", font=small, fill=TICK)
            for t in (-4, -2, 0, 2, 4):
                p = pos(t, YLIM[0])
                brush.line((p, pos(t, YLIM[1])), fill="#E9EDF3", width=1)
                brush.text((p[0], bottom+11), f"{t:g}", font=small, fill=TICK, anchor="mt")
            for name, row in rows.items():
                coords = [pos(x_mm, z_mm) for x_mm, z_mm in row["profile_vs_own_chord_mm"]]
                brush.line(coords, fill=CURVE[name], width=4, joint="curve")
                cx, cz = pos(0, -row["distance_centre_to_own_chord_mm"])
                brush.ellipse((cx-4, cz-4, cx+4, cz+4), fill=CURVE[name])
    with output.open("xb") as handle:
        picture.save(handle, format="PNG", optimize=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", type=Path, default=Path("C:/Windows/Fonts/msyh.ttc"))
    parser.add_argument("--bold", type=Path, default=Path("C:/Windows/Fonts/msyhbd.ttc"))
    args = parser.parse_args()
    plot(args.source, args.output, args.font, args.bold)
