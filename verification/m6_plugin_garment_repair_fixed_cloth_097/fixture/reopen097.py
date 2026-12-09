"""Cold-open essential 097 pictures, native sources and original ray proof."""
from pathlib import Path
import json
import os
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_pose_local_garment_repair_096" / "fixture"))
from qualify096 import one
from stage096 import pin, save


def main():
    manifest, negative, output = [Path(x) for x in sys.argv[sys.argv.index("--") + 1:]]
    main_set = json.loads(manifest.read_bytes())["cases"]
    bend = json.loads(negative.read_bytes())["cases"]["anchor_bend"]
    near1 = one(main_set["near"], 49.34375, 49.34375)
    near2 = one(main_set["reverse_near"], 49.65625, 49.65625)
    midpoint = one(main_set["midpose"], 49.5)
    control = one(bend, 49.5)
    compare = [(x["sleeve_triangle"], x["arm_triangle"]) for x in midpoint["observations"]["strict_crossings"]]
    same = [(x["sleeve_triangle"], x["arm_triangle"]) for x in control["observations"]["strict_crossings"]]
    assert compare == same and len(compare) == 7
    save(output, {"native_process": {"pid": os.getpid(), "blender": bpy.app.version_string},
                  "first_near": near1, "reverse_near": near2, "center": midpoint, "anchor_negative_center": control,
                  "sources": [pin(manifest), pin(negative)]})


if __name__ == "__main__":
    main()
