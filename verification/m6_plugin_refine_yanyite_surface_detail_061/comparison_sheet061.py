"""Put actual zero and active same-camera renders side by side."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def sheet(root, output):
    zero = root / "research/zero_001/states/zero"
    active = root / "research/detail_001/states/detail"
    result = json.loads((root / "research/detail_001/RESULT.json").read_bytes())
    if result["status"] != "saved_requires_independent_cold_toggle":
        raise ValueError("The active result was not actually saved by the research handoff")
    crop = (410, 435, 1050, 915)
    rows = (("front", "正面眼下"), ("target_angle", "斜侧眼下"), ("portrait", "全脸"))
    board = Image.new("RGB", (1304, 2 * 526 + 576), "#1d2838")
    text = ImageDraw.Draw(board)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 25)
    for r, (role, name) in enumerate(rows):
        top = 35 + r * 526
        for c, (state, label) in enumerate(((zero, "关闭细节层"), (active, "开启细节层"))):
            left = 8 + 648 * c
            with Image.open(state / (role + ".png")) as frame:
                if role == "portrait":
                    picture = frame.resize((525, 525), Image.Resampling.LANCZOS)
                    board.paste(picture, (left + (640 - 525) // 2, top))
                else:
                    board.paste(frame.crop(crop), (left, top))
            text.text((left, top - 31), f"{name}  {label}", font=font, fill="#f4f6fa")
    with output.open("xb") as stream:
        board.save(stream, format="PNG")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("output", type=Path)
    opts = cli.parse_args()
    sheet(opts.root, opts.output)
