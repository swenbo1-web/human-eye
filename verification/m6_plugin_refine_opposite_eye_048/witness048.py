"""Check declared bilateral sample locations with actual Blender scene rays."""
from collections import Counter
from pathlib import Path
import os
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native048 import BLENDER, RAW, _run_blender, load, receipt, write


def worker(job_path, destination):
    import bpy
    from mathutils import Vector

    began = perf_counter_ns()
    job = load(job_path)
    reg = job["registration"]
    assert receipt(bpy.data.filepath) == job["source"]
    scene = bpy.context.scene
    subject = scene.objects[reg["object_name"]]
    if subject.mode != "OBJECT":
        bpy.context.view_layer.objects.active = subject
        bpy.ops.object.mode_set(mode="OBJECT")
    graph = bpy.context.evaluated_depsgraph_get()
    rows = []
    for probe in job["queries"]:
        expected = np.asarray(probe["world"])
        for view, outward_tuple in probe["directions_outward"].items():
            outward = np.asarray(outward_tuple, dtype=float)
            outward /= np.linalg.norm(outward)
            camera_key = "front" if view == "front" else probe["side"]+"_angle"
            camera_origin = np.asarray(job["camera_origins"][camera_key])
            distance = float((camera_origin-expected)@outward)
            assert 0 < distance < 6
            start = expected+distance*outward
            hit, point, _normal, polygon, obj, _ = scene.ray_cast(graph, Vector(start), Vector(-outward),
                                                                  distance=distance+.02)
            error = float(np.linalg.norm(np.asarray(point)-expected))*reg["units_m"]*1000 if hit else None
            confirmed_object = obj.original.name if obj else None
            rows.append({**probe, "view": view, "actual_owner": confirmed_object, "actual_polygon": polygon,
                         "hit": bool(hit), "distance_error_mm": error, "ray_origin": start.tolist(),
                         "pass": bool(hit and confirmed_object == subject.name and polygon in probe["native_polygons"]
                                      and error <= .002)})
    write(destination/"RAYS.json", {"pid": os.getpid(), "status": "pass" if all(r["pass"] for r in rows) else "partial",
                                    "source": job["source"], "rows": rows, "native_wall_ns": perf_counter_ns()-began})


def run():
    began = perf_counter_ns()
    recipe = RAW/"registration/RAY_REQUESTS.json"
    plan = load(recipe)["stages"]
    cfg = load(RAW/"INPUTS.json")
    cameras = load(Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind/fixture/generation_001/VIEW_CONFIG.json"))
    refs = {view: np.asarray(cameras[view]["world_camera"])[:3,3].tolist()
            for view in ("front", "target_angle", "reference_angle")}
    target = RAW/"bilateral_native_rays"
    target.mkdir(exist_ok=False)
    stats = {}
    for state, queries in plan.items():
        path = target/state
        path.mkdir()
        job = {"source": cfg["inputs"][state], "registration": cfg["registration"], "queries": queries, "camera_origins": refs}
        closed = _run_blender(BLENDER, job, path, 60, worker=__file__, required_result="RAYS.json")
        rows = load(path/"RAYS.json")["rows"]
        by_kind = Counter(f'{x["side"]}/{x["kind"]}/{x["view"]}/{"pass" if x["pass"] else "unknown"}' for x in rows)
        stats[state] = {"count": len(rows), "categories": dict(by_kind),
                        "max_distance_error_mm": max((x["distance_error_mm"] or 0) for x in rows),
                        "successful": sum(x["pass"] for x in rows), "evidence": receipt(path/"RAYS.json"),
                        "blender_lifecycle": closed}
    write(target/"RESULT.json", {"probe_recipe": receipt(recipe), "stages": stats, "wall_ns": perf_counter_ns()-began})


if __name__ == "__main__":
    if "--" in sys.argv:
        worker(*map(Path, sys.argv[sys.argv.index("--")+1:]))
    else:
        run()
