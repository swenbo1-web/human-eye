"""Blender preparation on a numeric STL. No application state or source is saved."""
from pathlib import Path
import hashlib
import json
import sys
import time

import bpy
import numpy as np


def run(path, dest, targets):
    start = time.monotonic()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    result = bpy.ops.wm.stl_import(filepath=str(path), use_facet_normal=False,
                                     forward_axis='Y', up_axis='Z')
    objects = list(bpy.context.scene.objects)
    if 'FINISHED' not in result or len(objects) != 1 or objects[0].type != "MESH":
        raise ValueError("single_input_required")
    obj, = objects
    src = obj.data
    if len(src.polygons) > 2600000 or len(src.polygons) < max(targets):
        raise ValueError("unexpected_source_size")
    info = dict(input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                source_faces=len(src.polygons), source_vertices=len(src.vertices),
                blender=bpy.app.version_string, outputs=[])
    for target in targets:
        mod = obj.modifiers.new("Fixed resolution", 'DECIMATE')
        mod.decimate_type = "COLLAPSE"
        mod.use_collapse_triangulate = True
        mod.ratio = target / len(src.polygons)
        bpy.context.view_layer.update()
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = ev.data
        v = np.empty((len(mesh.vertices), 3), dtype='<f4')
        f = np.empty((len(mesh.loop_triangles), 3), dtype='<i4')
        mesh.vertices.foreach_get('co', v.ravel())
        mesh.loop_triangles.foreach_get('vertices', f.ravel())
        obj.modifiers.remove(mod)
        if (len(v) > 16384 or len(f) > 32768 or not np.isfinite(v).all()
                or f.min() < 0 or f.max() >= len(v) or len(f) < target*.95):
            raise ValueError("geometry_outside_envelope")
        p = dest / (str(target) + '.npz')
        with p.open("xb") as fp:
            np.savez_compressed(fp, vertices=v, triangles=f)
        info['outputs'].append(dict(faces=len(f), vertices=len(v), target=target,
                                    sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    info.update(seconds=time.monotonic()-start)
    with (dest/'REDUCTION.json').open('x') as fp:
        json.dump(info, fp, sort_keys=True, indent=2)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    run(Path(args[0]), Path(args[1]), [int(v) for v in args[2:]])
