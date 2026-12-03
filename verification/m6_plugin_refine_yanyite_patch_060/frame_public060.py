"""Freeze a tighter public camera frame with the same 018 view directions."""
import argparse
from pathlib import Path

from public_geometry060 import Current, write


def frame(current, output):
    data = Current(current)
    panel_center = (412., 347.)
    marker = data.marker(panel_center)
    if marker["status"] != "measured":
        raise ValueError("Chosen view center does not land on the current visible cheek")
    views = {}
    for role, source in (("front", "front"), ("target_angle", "oblique")):
        camera = data.at[source]
        views[role] = {"target": marker["world"], "back": camera.back.tolist(),
                       "up": camera.matrix[:3, 1].tolist(), "scale": .0685, "crop": [220, 220, 1220, 1220]}
    front = data.at["front"]
    views["portrait"] = {"target": (front.matrix[:3, 3] - .5 * front.back).tolist(),
                         "back": front.back.tolist(), "up": front.matrix[:3, 1].tolist(),
                         "scale": .160, "crop": None}
    write(output, {"size": 1440, "views": views,
                   "sides": {"screen_left": "character_right", "screen_right": "character_left"}})


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("current", type=Path)
    args.add_argument("output", type=Path)
    opts = args.parse_args()
    frame(opts.current, opts.output)
