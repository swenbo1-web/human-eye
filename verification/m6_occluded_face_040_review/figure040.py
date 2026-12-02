"""Draw the registered plan view from the original saved native mesh (millimetres)."""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
LEAF = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OCCLUDED-FACE-040/engineering/baseline_controls_001/wind_open_subtle")


def draw():
    from itertools import pairwise
    report = json.loads((HERE / "RESULTS.json").read_bytes())["offline_frozen_vertices"]["subtle"]
    reg = json.loads((LEAF / "LIVE_PROFILE_039.json").read_bytes())["local_refine"]["registration"]
    with np.load(LEAF / "NATIVE_FIXTURE_BASE.npz") as base, np.load(LEAF / "NATIVE_TRIAL.npz") as trial:
        world, faces = base["world"], base["triangles"]
        moved = np.any(base["local"] != trial["local"], axis=1)
    d = np.array(reg["visibility_ray"]["direction_world"])
    xy = (world[:, 1:] - world[:, :1]*d[1:]/d[0])*1000
    anchor = np.average(xy[reg["source_vertices"]], axis=0, weights=reg["barycentric"])
    xy -= anchor
    image = Image.new("RGB", (1300, 740), "white")
    canvas = ImageDraw.Draw(image)
    @lru_cache(maxsize=None)
    def font(size, bold):
        return ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc", size)
    def text(pos, msg, size=23, color="#263e48", bold=False):
        canvas.text(pos, msg, font=font(size, bold), fill=color)
    def pt(point):
        return (round(483 + 44*point[0]), round(426 - 44*point[1]))
    def dot(pos, radius, color):
        x, y = pos
        canvas.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color, outline="white", width=2)
    text((42, 23), "风持眼下的原生网格", 37, bold=True)
    text((44, 80), "从登记方向看修前皮肤。图中标出原笔触及离线复算时固定的位置。", 23)
    triangles = faces[moved[faces].any(axis=1)]
    protected = set(int(k) for k in report["before"]["covered"])
    for face in triangles:
        for a, b in pairwise([*face, face[0]]):
            canvas.line([pt(xy[a]), pt(xy[b])], fill="#d3e2e4", width=1)
    for row in sorted(protected):
        vs = [pt(v) for v in xy[faces[row]]]
        canvas.polygon(vs, fill="#ffdfca")
        canvas.line(vs + vs[:1], fill="#b96330", width=2)
    held = set(report["originally_moving_now_fixed"])
    for v in np.flatnonzero(moved):
        if v not in held:
            dot(pt(xy[v]), 5, "#237c85")
    for v in held:
        dot(pt(xy[v]), 9, "#af431b")
    x, y = pt([0, 0])
    canvas.line((x-10, y, x+10, y), fill="#212e4a", width=4)
    canvas.line((x, y-10, x, y+10), fill="#212e4a", width=4)
    canvas.line((65,636,153,636), fill="#344f5a", width=3)
    text((66,643), "2 毫米", 19)
    canvas.line((850,143,850,643), fill="#d8e0e1", width=2)
    text((885,172), "原先有 59 个点会动", 27, bold=True)
    for k,(mark,caption,color) in enumerate([("＋","用户指定的提拉中心","#212e4a"),
                                              ("●","57 个保留原位移的点","#237c85"),
                                              ("●","2 个恢复修前位置的点","#af431b")]):
        text((885,248+61*k),mark,24,color,True)
        text((923,248+61*k),caption)
    text((885,453), "浅橙色是有遮挡的三张面。", 21)
    text((885,491), "只要三个角都固定，", 21)
    text((885,527), "面内的皮肤也就保持原位。", 21)
    text((42,688), "档案几何复算  ·  当前姿态和登记方向  ·  图中不显示纹理、光照或新稿的外观", 19, "#556a73")
    image.save(HERE / "WIND_VISIBLE_SUPPORT.png")


if __name__ == "__main__":
    draw()
