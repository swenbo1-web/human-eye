"""Make a coordinate-reading sheet from the actual public 018 renders only."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw


def sheet(source, output):
    rect = (350, 293, 480, 411)
    zoom = 4
    width, height = ((right - left) * zoom for left, right in zip(rect[:2], rect[2:]))
    tile_width, tile_height = width + 50, height + 45
    panel = Image.new("RGB", (2 * tile_width, 2 * tile_height), "#242424")
    label = ImageDraw.Draw(panel)
    for row, role in enumerate(("front", "oblique")):
        for col, stage in enumerate(("reference", "current")):
            with Image.open(source / stage / f"{role}_1280.png") as original:
                crop = original.crop(tuple(2 * value for value in rect)).resize((width, height), Image.Resampling.NEAREST)
            left, top = col * tile_width + 40, row * tile_height + 30
            panel.paste(crop, (left, top))
            label.text((left, top - 24), f"{stage} {role} (axis coordinates at 640 pixels)", fill="white")
            for x in range(360, 480, 10):
                xpos = left + (x - rect[0]) * zoom
                label.text((xpos, top - 13), str(x), fill="white")
            for y in range(300, 411, 10):
                ypos = top + (y - rect[1]) * zoom
                label.text((left - 28, ypos), str(y), fill="white")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        panel.save(stream, format="PNG")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    sheet(options.source, options.output)
