"""Compose paired native PNGs without scaling or changing source pixels."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw
import numpy as np


def require(condition, description):
    if not condition:
        raise ValueError(description)


def display(initial_path, output):
    metadata = json.loads(initial_path.read_bytes())
    output.mkdir()
    indexed = {}
    for prop in metadata["images"]:
        path = Path(prop["path"])
        data = path.read_bytes()
        require(sha256(data).hexdigest() == prop["sha256"], "Native visual digest mismatch")
        source = Image.open(path).convert("RGB")
        require(source.size == (prop["width"], prop["height"]), "Native visual size mismatch")
        indexed[(prop["view"], prop["state"])] = source

    labels = {"front": "01_local_front", "target_angle": "02_local_oblique", "portrait": "03_full_face"}
    records = {}
    for role, name in labels.items():
        first, second = (indexed[(role, endpoint)] for endpoint in ("before", "preview"))
        require(first.size == second.size, "Unpaired camera frame sizes")
        width, height = first.size
        margin = 20
        board = Image.new("RGB", (2 * width + margin, height + margin * 2), "#eeeeee")
        board.paste(first, (0, margin * 2))
        board.paste(second, (width + margin, margin * 2))
        draw = ImageDraw.Draw(board)
        draw.text((12, 12), "1  /  Captured original", fill="#222222")
        draw.text((width + margin + 12, 12), "2  /  Saved draft", fill="#222222")
        board_path = output / f"{name}.png"
        with board_path.open("xb") as out:
            board.save(out, format="PNG")
        a, b = np.asarray(first, dtype=np.int16), np.asarray(second, dtype=np.int16)
        diff = np.abs(a-b)
        records[role] = {"image": str(board_path.resolve()), "sha256": sha256(board_path.read_bytes()).hexdigest(),
                         "source_size": [width, height], "board_size": list(board.size),
                         "changed_pixels_any_rgb_code": int(np.any(diff != 0, axis=2).sum()),
                         "changed_pixels_above_10_rgb_codes": int(np.any(diff > 10, axis=2).sum())}
    with (output / "INDEX.json").open("x", encoding="utf8") as f:
        json.dump(records, f, indent=2)
        f.write(chr(10))


if __name__ == "__main__":
    display(Path(sys.argv[1]), Path(sys.argv[2]))
