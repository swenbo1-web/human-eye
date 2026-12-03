"""Verify both old-camera search pixels in a fresh Blender process."""
from pathlib import Path
import os
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native048 import BLENDER, RAW, _run_blender, load, receipt, write


def worker(job_path, out):
    import bpy
    from mathutils import Vector

    start = perf_counter_ns()
    job = load(job_path)
    cfg = job["setup"]
    assert receipt(bpy.data.filepath) == job["source"]
    scene = bpy.context.scene
    obj = scene.objects[cfg["registration"]["object_name"]]
    if obj.mode != "OBJECT":
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="OBJECT")
    graph = bpy.context.evaluated_depsgraph_get()
    matrix = np.asarray(cfg["registered_front_camera"]["world_camera"])
    width, height = cfg["registered_front_camera"]["resolution"]
    step = cfg["registered_front_camera"]["scale"]/width
    direction = -matrix[:3, 2]
    rows = {}
    with np.load(RAW/"native/base/NATIVE.npz", allow_pickle=False) as capture:
        for label, (px, py) in cfg["coarse_search_pixels"].items():
            origin = matrix[:3, 3] + (px+.5-width/2)*step*matrix[:3, 0] + (height/2-py-.5)*step*matrix[:3, 1]
            def ray():
                hit, point, normal, polygon, owner, _ = scene.ray_cast(graph, Vector(origin), Vector(direction),
                                                                         distance=10)
                return hit, tuple(point), tuple(normal), polygon, owner.original.name if owner else None
            result = ray()
            assert ray() == result
            hit, point, normal, polygon, owner = result
            found = []
            if hit and owner == obj.name:
                for idx in np.flatnonzero(capture["polygons"] == polygon):
                    tri = capture["triangles"][idx]
                    xyz = capture["world"][tri]
                    d = np.asarray(point) - xyz[0]
                    v, w = np.linalg.lstsq((xyz[1:]-xyz[0]).T, d, rcond=None)[0]
                    barycentric = np.array((1-v-w, v, w))
                    difference = float(np.linalg.norm(barycentric@xyz-point))*1000
                    if barycentric.min() >= -.0005 and difference <= .002:
                        found.append({"triangle": int(idx), "vertices": tri.tolist(),
                                      "material_slot": int(capture["material_slots"][idx]),
                                      "barycentric": barycentric.tolist(), "barycentric_residual_mm": difference})
            rows[label] = {"pixel": [px, py], "found_subject": owner == obj.name, "point_world": point,
                           "world_normal": normal, "scene_polygon": polygon, "scene_object": owner,
                           "native": found, "repeat_exact": True}
    write(out/"RAYS.json", {"source": job["source"], "pid": os.getpid(), "read_only": True,
                            "role": "locators_only_not_automatic_cross_eye_correspondence", "rows": rows,
                            "native_wall_ns": perf_counter_ns()-start})


if __name__ == "__main__":
    if "--" in sys.argv:
        worker(*map(Path, sys.argv[sys.argv.index("--")+1:]))
    else:
        setup = load(RAW/"INPUTS.json")
        out = RAW/"coarse_blender_002"
        out.mkdir(exist_ok=False)
        _run_blender(BLENDER, {"source": setup["inputs"]["base"], "setup": setup}, out, 45,
                     worker=__file__, required_result="RAYS.json")
