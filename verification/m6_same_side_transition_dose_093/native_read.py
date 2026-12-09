"""Read a registered Lee source in a dedicated, script-disabled command-line Blender."""
import json
from pathlib import Path
import runpy
import sys

import bpy
import numpy as np


if __name__ == "__main__":
    cache, role = Path(sys.argv[-2]), sys.argv[-1]
    job = json.loads((cache / "job.json").read_bytes())
    read = runpy.run_path(job["reader_092"], run_name="read_only_helpers")
    spec = job["registration"]
    obj = bpy.context.scene.objects[spec["observation"]["object_name"]]
    assert obj.type == "MESH" and np.array_equal(np.asarray(obj.matrix_world), np.eye(4))
    frame=[bpy.context.scene.frame_current, bpy.context.scene.frame_subframe]
    assert frame == spec["observation"]["frame"]
    fetch = read["fetch"]
    xyz, faces, normals = fetch(obj)
    assert len(xyz)==9279 and len(faces)==17684 and len(obj.data.polygons)==len(faces)
    matnames=np.array([slot.material.name if slot.material else "" for slot in obj.material_slots])
    mid=np.empty(len(faces),np.int32)
    total=np.empty(len(faces),np.int32)
    obj.data.polygons.foreach_get("material_index",mid)
    obj.data.polygons.foreach_get("loop_total",total)
    assert np.all(total==3)
    # The registered Lee source has no preceding nonzero shape keys.
    sk = obj.data.shape_keys
    active = [] if sk is None else [(k, float(k.value)) for k in sk.key_blocks
                                    if k != sk.reference_key and k.value != 0]
    assert bool(active) == (role == "trial"), (role, [k.name for k,w in active])
    rays = read["sample"](bpy.context.scene, spec, np.asarray(job["points"]), obj)
    data = dict(xyz=xyz, faces=faces, normals=normals, samples=rays, material_names=matnames,
                material_index=mid, frame=frame)
    if active:
        for k,_ in active:
            k.value = 0.
        bpy.context.view_layer.update()
        off, ff, offnorm = fetch(obj)
        assert np.array_equal(faces,ff)
        data.update(off=off, off_normals=offnorm, key_names=np.array([k.name for k,w in active]),
                    key_values=np.array([w for k,w in active]))
        for k,w in active:
            k.value = w
        bpy.context.view_layer.update()
        assert all(np.array_equal(a,b) for a,b in zip(fetch(obj),(xyz,faces,normals)))
    np.savez(cache/(role+".npz"), **data)
