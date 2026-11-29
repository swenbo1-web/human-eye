"""Read an anonymous Fengchi file and render its four registered views in background Blender."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np


def coordinates(mesh):
    data = np.empty(len(mesh.vertices) * 3, dtype="<f4")
    mesh.vertices.foreach_get("co", data)
    return hashlib.sha256(data.tobytes()).hexdigest()


def main():
    jobfile = Path(sys.argv[sys.argv.index("--") + 1])
    job = json.loads(jobfile.read_text(encoding="utf-8"))
    actual = Path(bpy.data.filepath)
    assert actual.samefile(job["input"]["path"])
    assert hashlib.sha256(actual.read_bytes()).hexdigest() == job["input"]["sha256"]
    renderer = Path(job["renderer"]["path"])
    assert hashlib.sha256(renderer.read_bytes()).hexdigest() == job["renderer"]["sha256"]
    spec = importlib.util.spec_from_file_location("registered_fengchi_view", renderer)
    views = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(views)
    source = bpy.context.scene
    visible = [obj for obj in source.objects if obj.type == "MESH" and not obj.hide_render]
    subject, = [obj for obj in visible if len(obj.data.vertices) == 28318]
    deps = bpy.context.evaluated_depsgraph_get()
    evaluated = subject.evaluated_get(deps)
    mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=deps)
    try:
        evaluated_coordinates = coordinates(mesh)
    finally:
        evaluated.to_mesh_clear()
    textures = sorted(hashlib.sha256(bytes(item.data)).hexdigest()
                      for image in bpy.data.images for item in
                      [element.packed_file for element in image.packed_files])
    assert len(textures) == 4 and not bpy.data.libraries
    frames = {}
    with views.studio() as (scene, camera):
        for obj in visible:
            scene.collection.objects.link(obj)
        scene.frame_set(source.frame_current, subframe=source.frame_subframe)
        for role in ("portrait", "front", "target_angle", "reference_angle"):
            result = views.render_view(scene, camera, role, "material", jobfile.parent / (role + ".png"))
            result["crops"] = {side: views.crop_window(center) for side, center in result["eyes"].items()}
            frames[role] = result
    receipt = dict(pid=os.getpid(), blender=bpy.app.version_string, input_sha256=job["input"]["sha256"],
                   vertices=len(subject.data.vertices), base=coordinates(subject.data),
                   evaluated=evaluated_coordinates, textures=textures, frames=frames)
    (jobfile.parent / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
