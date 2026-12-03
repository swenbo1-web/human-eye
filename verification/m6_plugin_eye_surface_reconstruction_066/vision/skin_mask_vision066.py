"""Capture independent first-hit skin masks at every original front pixel."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns


def native(spec):
    import bpy
    from mathutils import Matrix
    import numpy as np

    scene = bpy.context.scene
    obj = scene.objects[spec["object"]]
    if obj.mode != "OBJECT":
        assert bpy.context.view_layer.objects.active == obj
        bpy.ops.object.mode_set(mode="OBJECT")
    dep = bpy.context.evaluated_depsgraph_get()
    mesh = obj.evaluated_get(dep).data
    material_idx = {index for index, slot in enumerate(obj.material_slots) if slot.name in spec["skin_materials"]}
    cam = Matrix(spec["camera"]["matrix"])
    right, up, back = cam.to_3x3().col[:]
    size, scale = spec["size"], spec["camera"]["scale"]
    points_x = [right * (((x+.5)/size-.5)*scale) for x in range(size)]
    points_y = [cam.translation + up * ((.5-(y+.5)/size)*scale) for y in range(size)]
    mask = np.zeros((size, size), dtype=np.bool_)
    for y, start in enumerate(points_y):
        for x, offset in enumerate(points_x):
            hit, _, _, polygon, owner, _ = scene.ray_cast(dep, start+offset, -back, distance=20.)
            mask[y, x] = hit and owner.original == obj and polygon >= 0 and mesh.polygons[polygon].material_index in material_idx
    with Path(spec["bitmap"]).open("xb") as out:
        np.save(out, mask, allow_pickle=False)


def apply():
    from prepare_vision066 import BLENDER, dump, pin, ROOT, SLOTS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("raster_summary", type=Path)
    args = parser.parse_args()
    root = ROOT / "score_skin" / args.generation
    root.mkdir(parents=True, exist_ok=False)
    assets = json.loads(args.raster_summary.read_bytes())["cases"]
    receipts = {}
    for slot in SLOTS:
        state = assets[slot]
        render = json.loads(Path(state["render"]["path"]).read_bytes())
        source = render["input"]
        assert pin(Path(source["path"])) == source
        path = root / f"{slot}_PIN.json"
        prepared = {"object": render["render_geometry_binding"]["object"], "camera": render["views"]["front"],
                    "skin_materials": state["skin_materials"], "size": render["images"]["front"]["width"],
                    "bitmap": str(root / f"{slot}.npy")}
        dump(path, prepared)
        start = perf_counter_ns()
        with (root / f"{slot}.log").open("xb") as trace:
            capture = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", source["path"],
                                      "--python-exit-code", "1", "--python", str(Path(__file__)), "--", str(path)],
                                     stdin=subprocess.DEVNULL, stdout=trace, stderr=subprocess.STDOUT, cwd=root, timeout=120,
                                     env={**os.environ, "BLENDER_USER_RESOURCES": str(root / ("private_" + slot))},
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        assert capture.returncode == 0 and pin(Path(source["path"])) == source
        receipts[slot] = {"bitmap": pin(Path(prepared["bitmap"])), "native_settings": pin(path),
                          "input": source, "wall_ns": perf_counter_ns() - start}
        print(slot, receipts[slot]["wall_ns"]/1e9, flush=True)
    dump(root / "MASKS.json", receipts)


if __name__ == "__main__":
    if "--" in sys.argv:
        native(json.loads(Path(sys.argv[sys.argv.index("--")+1]).read_bytes()))
    else:
        apply()
