"""Label the frozen public marks on the actual tight render pairs for review."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from public_geometry060 import Current, View


def read(path):
    return json.loads(path.read_bytes())


def make(root, output):
    source = root / "annotation_001"
    studio = source / "narrow_002"
    frozen = read(source / "frozen_public/PUBLIC_FREEZE.json")
    choices = read(source / "CHOICES_CURRENT.json")
    marks = frozen["marks"]
    targets = read(source / "frozen_public/SPARSE_TARGETS.json")["guides"][0]["points"]
    data = Current(root / "intake/public_open_001/current")
    guide_world = [data.marker(knot).get("world") for knot in choices["guide"]["screen_xy"]]
    cameras = read(studio / "current/CAMERAS.json")
    bounds = (415, 435, 1055, 985)
    width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
    board = Image.new("RGB", (width * 2 + 24, (height + 43) * 2 + 54), "#242e3c")
    draw = ImageDraw.Draw(board)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 21)
    label = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 18)
    for row, (role, heading) in enumerate((("front", "正面"), ("target_angle", "斜侧"))):
        camera = cameras[role]["camera_readback"]
        view = View({"matrix_world": camera["world_camera"], "ortho_scale": float(np.float32(camera["scale"])),
                     "resolution": camera["full_resolution"]}, data)
        for col, (state, note) in enumerate((("current", "受损皮肤 · 现场样点"), ("reference", "同姿态认可参照 · 公开目标的投影"))):
            left, top = col * (width + 8) + 8, row * (height + 43) + 36
            with Image.open(studio / state / f"{role}.png") as frame:
                board.paste(frame.crop(bounds), (left, top))
            draw.text((left, top - 29), f"{heading}  {note}", fill="white", font=font)

            def sheet_point(full):
                return float(full[0] + left - bounds[0]), float(full[1] + top - bounds[1])

            for number, (mark, target) in enumerate(zip(marks, targets, strict=True), start=1):
                pixel = (view.project(mark["world"])[0] if state == "current" else
                         np.asarray(target["target_pixels"][role]) + camera["crop"][:2])
                x, y = sheet_point(pixel)
                draw.ellipse((x - 7, y - 7, x + 7, y + 7), outline="#00202a", width=4)
                draw.ellipse((x - 7, y - 7, x + 7, y + 7), outline="#82f8ff", width=2)
                draw.text((x + 8, y - 23), str(number), font=label, fill="#0d4663", stroke_width=2,
                          stroke_fill="#b7f8fb")
            if state == "current" and all(point is not None for point in guide_world):
                line = [sheet_point(view.project(point)[0]) for point in guide_world]
                for start, end in zip(line[:-1], line[1:], strict=True):
                    dx, dy = end[0] - start[0], end[1] - start[1]
                    for t in np.arange(0, 1, 1 / 8):
                        u = min(t + 1 / 14, 1)
                        draw.line((start[0] + t * dx, start[1] + t * dy,
                                   start[0] + u * dx, start[1] + u * dy), fill="#da832a", width=4)
    draw.text((12, board.height - 42), "蓝圈为三个公开位置。橙虚线是希望接回原走势的造型线，原网格未核成可用导引。",
              font=font, fill="white")
    with output.open("xb") as stream:
        board.save(stream, format="PNG")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    make(args.root, args.output)
