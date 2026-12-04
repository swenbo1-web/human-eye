"""Independent read from the real saved or render-snapshot Blender file."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import numpy as np


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def coords(obj):
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    points = np.empty(3*len(mesh.data.vertices),np.float32)
    mesh.data.vertices.foreach_get("co",points)
    matrix = np.asarray(mesh.matrix_world,dtype=np.float64)
    world = points.reshape(-1,3).astype(np.float64) @ matrix[:3,:3].T + matrix[:3,3]
    return world * bpy.context.scene.unit_settings.scale_length * 1000.


def main(job_path):
    start = perf_counter_ns()
    job = json.loads(job_path.read_bytes())
    source = Path(bpy.data.filepath).resolve()
    if source != Path(job["source"]["path"]).resolve() or digest(source) != job["source"]["sha256"]:
        raise ValueError("Native scoring process opened another file")
    obj = bpy.context.scene.objects[job["object"]]
    points = coords(obj)
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    evaluated.calc_loop_triangles()
    faces = np.empty(3*len(evaluated.loop_triangles),np.int32)
    evaluated.loop_triangles.foreach_get("vertices",faces)
    keys = obj.data.shape_keys
    layer = keys.key_blocks.get(job["layer"]) if keys else None
    if layer is None:
        raise ValueError("Actual preview or persisted edit layer missing")
    value = float(layer.value)
    layer.value=0.
    bpy.context.view_layer.update()
    zero=coords(obj)
    layer.value=value
    bpy.context.view_layer.update()
    restored=coords(obj)
    if not np.array_equal(points,restored) or digest(source)!=job["source"]["sha256"]:
        raise ValueError("Native readback is not reversible")
    path=job_path.parent/"NATIVE.npz"
    with path.open("xb") as out:
        np.savez_compressed(out,world_mm=points,faces=faces.reshape(-1,3),zero_mm=zero)
    with (job_path.parent/"REOPENED.json").open("x",encoding="utf8",newline="\n") as out:
        json.dump({"original":job["source"],"pid":os.getpid(),"editable_layer":job["layer"],
                   "value":value,"restored_equal":True,"native_sha256":digest(path),
                   "wall_ns":perf_counter_ns()-start},out,indent=2)
        out.write("\n")


if __name__=="__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
