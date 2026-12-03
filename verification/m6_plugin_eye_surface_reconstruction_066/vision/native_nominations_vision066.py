"""Independently reopen the frozen scene and read real model nomination centers without model calls."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
from types import ModuleType


def native(job):
    import bpy
    import numpy as np
    from mathutils import Vector

    pack = ModuleType("human_eye_plugin")
    pack.__path__ = [str(Path(job["source"]) / "human_eye_plugin")]
    sys.modules[pack.__name__] = pack
    from human_eye_plugin import local_refine_native as core
    from human_eye_plugin.regional_face_observation import camera, stable_native_binding, cast, project
    from human_eye_plugin.regional_modeling_native import _identity

    begin = perf_counter_ns()
    scene = bpy.context.scene
    name = job["registration"]["render_geometry_binding"]["object"]
    obj = scene.objects[name]
    if obj.mode != "OBJECT":
        assert bpy.context.view_layer.objects.active == obj
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    binding = stable_native_binding(_identity(scene, obj, core))
    assert binding == job["registration"]["render_geometry_binding"]
    dep = bpy.context.evaluated_depsgraph_get()
    subject = obj.evaluated_get(dep)
    mesh = subject.data
    mesh.calc_loop_triangles()
    triangles = {}
    for tri in mesh.loop_triangles:
        triangles.setdefault(tri.polygon_index, []).append(tri)
    views = {name: camera(value) for name, value in job["registration"]["views"].items()}
    front_back = views["front"][0].to_3x3().col[2]
    scale = scene.unit_settings.scale_length * 1000

    def audit(point):
        hit, record = cast(scene, dep, obj, views["front"], point)
        if hit is None:
            return record
        pos, normal, polygon = hit
        mat_index = mesh.polygons[polygon].material_index
        material = obj.material_slots[mat_index].name
        record.update(material=material, registered_skin=material in job["skin_materials"])
        corners_verified = []
        for triangle in triangles[polygon]:
            corners = np.asarray([subject.matrix_world @ mesh.vertices[v].co for v in triangle.vertices], np.float64)
            axes = (corners[1:] - corners[0]).T
            uv, _, rank, _ = np.linalg.lstsq(axes, np.array(pos) - corners[0], rcond=None)
            weights = np.array([1. - uv.sum(), *uv])
            closure_mm = np.linalg.norm(weights @ corners - np.asarray(pos)) * scale
            if rank != 2 or weights.min() < -.0001 or closure_mm > .002:
                continue
            gn = np.cross(axes[:, 0], axes[:, 1])
            gn /= np.linalg.norm(gn)
            smooth = sum((mesh.corner_normals[loop].vector * weight for loop, weight in
                          zip(triangle.loops, weights, strict=True)), Vector())
            smooth = (subject.matrix_world.to_3x3().inverted().transposed() @ smooth).normalized()
            angle = np.degrees(np.arccos(np.clip(gn @ np.array(smooth), -1., 1.)))
            corners_verified.append({"triangle": triangle.index, "barycentric": weights.tolist(),
                                     "closure_mm": closure_mm, "geometric_shading_delta_deg": angle})
        observations = {}
        for name in ("oblique_a", "oblique_b"):
            uv = project(views[name], pos)
            further, lookup = cast(scene, dep, obj, views[name], uv)
            lookup.update({"xy": uv, "same_native_polygon": bool(further is not None and further[2] == polygon),
                           "separation_mm": (further[0] - pos).length * scale if further is not None else None})
            observations[name] = lookup
        depths = []
        for x, y in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            offset = np.asarray([x,y]) * 2.5 / (scale * views["front"][1])
            near, _ = cast(scene, dep, obj, views["front"], (np.asarray(point) + offset).tolist())
            mm = ((near[0] - pos).dot(front_back) * scale if near is not None and
                  mesh.polygons[near[2]].material_index == mat_index else None)
            depths.append({"offset_mm": [2.5*x, 2.5*y], "towards_camera_vs_center_mm": mm})
        record.update(native_triangle_status="unique_verified" if len(corners_verified) == 1 else "ambiguous_or_unknown",
                      witnesses=corners_verified, obliques=observations, local_depth=depths,
                      custom_split_normals=bool(mesh.has_custom_normals))
        return record

    checks = [{**row, **audit(row["xy"])} for row in job["points"]]
    assert sha256(Path(bpy.data.filepath).read_bytes()).hexdigest() == job["sha256"]
    with Path(job["output"]).open("x", encoding="utf8") as output:
        json.dump({"read_only": True, "file_unchanged": True, "native_geometry": binding, "point_checks": checks,
                   "elapsed_ns": perf_counter_ns()-begin,
                   "limit": "Current first-hit surface, corner normals and oblique consistency. No healthy geometry, edit or input to formal model."},
                  output, ensure_ascii=False, indent=2)


def run(audit_path, rasters_path, source, output):
    from prepare_vision066 import BLENDER, dump, pin, ROOT
    output.mkdir(parents=True, exist_ok=False)
    audit = json.loads(audit_path.read_bytes())
    rasters = json.loads(rasters_path.read_bytes())["cases"]
    result = {}
    for slot, data in audit["formal"].items():
        render = json.loads(Path(rasters[slot]["render"]["path"]).read_bytes())
        copies = []
        for number, box in enumerate(data["turns"]["1"]["boxes"], 1):
            a, b, c, d = box["normalized"]
            copies.append({"rank": number, "box": box["normalized"], "xy": [(a+c)/2, (b+d)/2]})
        path = output / f"{slot}_JOB.json"
        expected = output / f"{slot}_NATIVE.json"
        job = {"source": str(source), "registration": render, "skin_materials": rasters[slot]["skin_materials"],
               "points": copies, "output": str(expected), "sha256": render["input"]["sha256"]}
        dump(path, job)
        start = perf_counter_ns()
        with (output / f"{slot}.log").open("xb") as log:
            process = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", render["input"]["path"],
                                      "--python-exit-code", "1", "--python", str(Path(__file__)), "--", str(path)],
                                     stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, cwd=output, timeout=55,
                                     env={**os.environ, "BLENDER_USER_RESOURCES": str(output / ("private_" + slot))},
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        result[slot] = {"exit": process.returncode, "wall_ns": perf_counter_ns()-start,
                        "native": pin(expected) if expected.is_file() else None, "registration": pin(path)}
    dump(output / "INDEX.json", {"actual_formal_score": pin(audit_path), "copies": result, "model_receipts_changed": False})


if __name__ == "__main__":
    if "--" in sys.argv:
        config = Path(sys.argv[sys.argv.index("--")+1])
        native(json.loads(config.read_bytes()))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("audit", type=Path)
        parser.add_argument("rasters", type=Path)
        parser.add_argument("source", type=Path)
        parser.add_argument("output", type=Path)
        args = parser.parse_args()
        run(args.audit, args.rasters, args.source, args.output)
