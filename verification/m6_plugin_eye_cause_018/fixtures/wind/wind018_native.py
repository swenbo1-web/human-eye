"""Build and independently reopen development controls from the archived Wind asset."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[2]
sys.path.insert(0, str(VERIFY / "m6_plugin_fengchi_native_refine_016"))
from native016 import components
from render_common import camera_in_scene
sys.path.insert(0, str(HERE.parent / "yanyite"))
from native_yanyite import (audited_arrays, install_cameras_and_lights, raw_custom, shade, tilt_custom_normals)

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/wind").resolve()


def pin(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {"path": str(path), "sha256": sha256(data).hexdigest(), "bytes": len(data)}


def save(path, data):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(data, out, indent=2, allow_nan=False)
        out.write("\n")


def subject():
    obj, = [item for item in bpy.context.scene.objects if item.type == "MESH" and len(item.data.vertices) == 28318
            and not item.hide_render]
    if obj.mode != "OBJECT":
        if bpy.context.view_layer.objects.active != obj or obj.mode != "SCULPT":
            raise RuntimeError("unexpected archived viewport mode")
        bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def change(body, settings, apply):
    data = audited_arrays(body)
    xyz = data["local"]
    world = data["world"]
    tris = data["triangles"]
    group = components(tris, len(xyz))
    ids, sizes = np.unique(group, return_counts=True)
    primary = np.zeros(len(xyz), dtype=bool)
    primary[np.unique(tris[group == ids[sizes.argmax()]])] = True
    x, y, z = world.T
    y0, z0 = settings["center_yz"]
    r1, r2 = settings["radii_yz"]
    weight = np.maximum(1-((y-y0)/r1)**2-((z-z0)/r2)**2, 0)**2 * primary * (x >= settings["min_x"])
    if apply:
        inverse = body.matrix_world.inverted()
        assert len(xyz) == len(body.data.vertices)
        for v in np.flatnonzero(weight):
            a, b, c = world[v]
            body.data.vertices[v].co = inverse @ Vector((a-settings["depth_m"]*weight[v], b, c))
        body.data.update()
        bpy.context.view_layer.update()
    return weight


def cover(scene, center):
    x, y, z = center
    mesh = bpy.data.meshes.new("Mesh 02")
    mesh.from_pydata([(x, y-.015, z-.016), (x, y+.015, z-.016), (x, y+.015, z+.016),
                      (x, y-.015, z+.016)], [], [(0, 1, 2, 3)])
    mesh.update()
    matte = bpy.data.materials.new("Material 20")
    matte.diffuse_color = (.16, .18, .21, 1)
    mesh.materials.append(matte)
    scene.collection.objects.link(bpy.data.objects.new("Object 02", mesh))


def prepare(job, body):
    scene = bpy.context.scene
    body.name, body.data.name = "Character", "Mesh 01"
    install_cameras_and_lights(job["studio"])
    for view, tag in (("front", "Camera 01"), ("target_angle", "Camera 02")):
        camera_in_scene(scene, scene.objects[tag], view)
    scene.camera = scene.objects["Camera 01"]
    weight = change(body, job["surface"], job["geometry"])
    if job["shading"]:
        tilt_custom_normals(body, weight, job["angle_deg"])
    if job["lighting"]:
        scene.objects["Light 01"].data.energy = job["alternate_energy"]
    if job["cover"]:
        cover(scene, job["cover_xyz"])
    output = Path(job["destination"]).resolve()
    if output.name != "current.blend" or not output.is_relative_to(ROOT / "public") or output.exists():
        raise ValueError("Destination outside the new private Wind copy")
    output.parent.mkdir(parents=True, exist_ok=False)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True, relative_remap=False)
    return {"published_copy": pin(output), "mask_vertices": int(np.count_nonzero(weight))}


def audit(job, body, out):
    scene = bpy.context.scene
    mesh = body.data
    arr = audited_arrays(body)
    arr.update(custom_raw=raw_custom(mesh), evaluated_shading=shade(mesh))
    path = out / "NATIVE.npz"
    np.savez_compressed(path, **arr)
    cameras = {}
    for role, key in (("front", "Camera 01"), ("target_angle", "Camera 02")):
        c = scene.objects[key]
        cameras[role] = {"matrix_world": [list(row) for row in c.matrix_world], "ortho_scale": c.data.ortho_scale,
                         "resolution": [scene.render.resolution_x, scene.render.resolution_y]}
    if job["render"]:
        scene.render.filepath = str(out / "CURRENT.png")
        bpy.ops.render.render(write_still=True)
    return {"native": pin(path), "cameras": cameras, "subject_name": body.name,
            "lights": {item.name: {"energy": item.data.energy, "matrix": [list(row) for row in item.matrix_world]}
                       for item in scene.objects if item.type == "LIGHT"},
            "cover_present": "Object 02" in scene.objects,
            "current_image": pin(out / "CURRENT.png") if job["render"] else None}


def main(request):
    start = perf_counter_ns()
    job = json.loads(request.read_bytes())
    source = pin(bpy.data.filepath)
    if source != job["asset"] or not request.resolve().is_relative_to(ROOT):
        raise ValueError("Wrong isolated native source")
    obj = subject()
    out = request.parent
    facts = prepare(job, obj) if job["phase"] == "prepare" else audit(job, obj, out)
    if pin(source["path"]) != source:
        raise ValueError("Read-only source changed")
    save(out / "RESULT.json", {"source": source, "pid": os.getpid(), "wall_ns": perf_counter_ns()-start, **facts})


if __name__ == "__main__":
    main(Path(sys.argv[-1]))
