"""Place two authentic, same-camera Face engineering PNGs side by side at 1:1."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import unpack_from

from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

from face025 import ROOT

VIEWS = (
    ("portrait", "01_full_face.png", "全脸"),
    ("front", "02_local_front.png", "局部正面"),
    ("target_angle", "03_local_oblique.png", "局部斜侧"),
)
COLOR_TYPES = {b"cHRM", b"gAMA", b"iCCP", b"sRGB", b"cICP"}


def pin(path):
    data = path.read_bytes()
    return {"path": str(path.resolve()), "bytes": len(data), "sha256": sha256(data).hexdigest()}


def color_chunks(data):
    location = 8
    chunks = []
    while location + 12 <= len(data):
        length, name = unpack_from(">I4s", data, location)
        end = location + 12 + length
        if end > len(data):
            raise ValueError("PNG chunk exceeds file")
        if name in COLOR_TYPES:
            chunks.append((name, data[location + 8 : end - 4]))
        if name == b"IEND" and end == len(data):
            return chunks
        location = end
    raise ValueError("PNG does not have a complete IEND")


def authentic_png(row):
    path = Path(row["png"]["path"])
    if pin(path) != row["png"]:
        raise ValueError("Delivered original PNG changed")
    data = path.read_bytes()
    with Image.open(path) as source:
        dims = (row["receipt"]["width"], row["receipt"]["height"])
        if source.format != "PNG" or source.mode != "RGB" or source.size != dims:
            raise ValueError("Unexpected original PNG encoding or native dimensions")
        return source.copy(), color_chunks(data)


def board(output, light, moderate, legend, font):
    if light["receipt"]["camera"] != moderate["receipt"]["camera"]:
        raise ValueError("Camera or native crop changed")
    original, light_color = authentic_png(light)
    next_view, moderate_color = authentic_png(moderate)
    if original.size != next_view.size or light_color != moderate_color:
        raise ValueError("Image shape or color interpretation differs")
    width, height = original.size
    gap, header = 16, 50
    panel_roots = ((0, header), (width + gap, header))
    canvas = Image.new("RGB", (2 * width + gap, height + header), "#20242a")
    title = ImageDraw.Draw(canvas)
    for image, (x, y), variant in zip(
        (original, next_view), panel_roots, ("轻档", "中档"), strict=True
    ):
        canvas.paste(image, (x, y))
        title.text((x + 14, header / 2), f"{variant}  ·  {legend}",
                   font=font, fill="#f1f3f6", anchor="lm")
    colors = PngInfo()
    for kind, content in light_color:
        colors.add(kind, content)
    with output.open("xb") as stream:
        canvas.save(stream, format="PNG", pnginfo=colors)
    with Image.open(output) as saved:
        for (x, y), source in zip(panel_roots, (original, next_view), strict=True):
            if saved.crop((x, y, x + width, y + height)).tobytes() != source.tobytes():
                raise ValueError("Rendered comparison pixels failed exact readback")
    if color_chunks(output.read_bytes()) != light_color:
        raise ValueError("Comparison changed original color interpretation")
    return {
        "board": pin(output), "board_dimensions": list(canvas.size),
        "original_dimensions": [width, height], "panel_origins": [list(ij) for ij in panel_roots],
        "camera": light["receipt"]["camera"], "exact_pixels": True, "original_color_chunks_equal": True,
        "light_original": light["png"], "moderate_original": moderate["png"],
    }


def compare(audit_file, output, font_file):
    audit = json.loads(audit_file.read_bytes())
    if not (audit["status"] == "pass" and audit["engineering_only"]):
        raise ValueError("Expected fixed engineering evidence")
    font = ImageFont.truetype(str(font_file), 25)
    output.mkdir(exist_ok=False)
    results = {}
    light, moderate = (audit["captured_views"][x]["roles"] for x in ("LIGHT_VIEW", "VIEW"))
    for key, filename, title in VIEWS:
        role = key + "_preview"
        results[key] = board(output / filename, light[role], moderate[role], title, font)
    with (output / "INDEX.json").open("x", encoding="utf8", newline="\n") as stream:
        json.dump({"status": "pass", "engineering_comparison": True, "model_choice": False,
                   "source": pin(audit_file), "boards": results}, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "FACE_025_ENGINEERING.json")
    parser.add_argument("--out", type=Path, default=ROOT / "face_review")
    parser.add_argument("--font", type=Path,
                        default=Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc")
    opts = parser.parse_args()
    compare(opts.source, opts.out, opts.font)
