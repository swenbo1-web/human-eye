"""Read the frozen 066 inputs in a separate Blender process, without editing the mesh."""

import hashlib
import json
import sys
from pathlib import Path
from time import perf_counter_ns
from types import ModuleType

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import barycentric_transform


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066")
sys.dont_write_bytecode = True
case = sys.argv[sys.argv.index("--") + 1]
is_face = case == "face_normal"
package = ModuleType("human_eye_plugin")
package.__path__ = [str(ROOT / ("repair_002" if is_face else "vision/candidate_001") / "src/human_eye_plugin")]
sys.modules[package.__name__] = package


def read(path):
    return json.loads(path.read_bytes())


def mode_and_object(name):
    obj = bpy.context.scene.objects[name]
    if obj.mode != "OBJECT":
        assert bpy.context.view_layer.objects.active == obj
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    return obj


def recompute_healthy_field():
    from human_eye_plugin import local_refine_native as native
    from human_eye_plugin.local_refine_eye_surface import reconstruct_delta

    lane = read(ROOT / "fixtures/frozen_002/inputs/PUBLIC.json")["lanes"][case]
    registration = read(Path(lane["registration"]["path"]))
    obj = mode_and_object(registration["object_name"])
    mesh = native.mesh_read(obj)
    original_keys = native.key_state(obj)
    anchor, direction, eligible, protected, units, radius = native.registered_surface(mesh, obj, registration)
    weights, edges, lengths = native.brush(mesh, anchor, eligible, registration["source_vertices"], radius, units)
    scope = dict(anchor=anchor, direction=direction, eligible=eligible, hard=protected, metres=units,
                 original=mesh, weights=weights, edges=edges, lengths=lengths)
    settings = read(ROOT / "geometry/SETTINGS_002.json")["face"]
    delta, _ = reconstruct_delta(dict(eye_surface=settings, deadline_ns=perf_counter_ns() + 30_000_000_000),
                                 scope, obj, radius * native.STRENGTH_FRACTIONS["moderate"])
    predicted = (mesh.base + delta @ np.linalg.inv(mesh.matrix[:3, :3]).T).astype(np.float32)
    assert mesh.geometry() == native.mesh_read(obj).geometry() and native.key_state(obj) == original_keys
    actual = read(ROOT / "ordinary/physical_002/face_normal/geometry/LIVE_PREVIEW_NATIVE.json")
    receipt = json.loads(actual["response"]["result"]["result"].strip().removeprefix("QA021="))
    sha = hashlib.sha256(predicted.tobytes()).hexdigest()
    assert sha == receipt["evaluated"] == receipt["keys"][-1][2], (sha, receipt["evaluated"])
    changed = np.flatnonzero(np.any(predicted != mesh.base, axis=1))
    return {"matched_actual_coordinate_sha256": sha, "changed_ids": changed.tolist(),
            "max_displacement_mm": float(np.linalg.norm(delta, axis=1).max() * 1000 * units)}


def inspect_probe_math():
    from human_eye_plugin.regional_face_observation import camera, cast, source_witness

    render = read(ROOT / f"vision/rasters/physical_003/{case}/RENDER.json")
    obj = mode_and_object(render["render_geometry_binding"]["object"])
    dep = bpy.context.evaluated_depsgraph_get()
    subject = obj.evaluated_get(dep)
    mesh = subject.data
    mesh.calc_loop_triangles()
    mat = subject.matrix_world
    view = camera(render["views"]["front"])
    checks = []
    for xy in ([.38, .51], [.58, .54]):
        hit, _ = cast(bpy.context.scene, dep, obj, view, xy)
        assert hit is not None
        pos, _, poly = hit
        baseline = source_witness(mesh, subject, hit)
        options = []
        for tri in mesh.loop_triangles:
            if tri.polygon_index != poly:
                continue
            corners = [mesh.vertices[v].co for v in tri.vertices]
            world = np.asarray([mat @ a for a in corners], dtype=float)
            axes = (world[1:] - world[0]).T
            uv, _, rank, _ = np.linalg.lstsq(axes, np.asarray(pos) - world[0], rcond=None)
            weights = np.r_[1 - uv.sum(), uv]
            closure = float(np.linalg.norm(weights @ world - np.asarray(pos)) * 1000 * bpy.context.scene.unit_settings.scale_length)
            if rank != 2 or closure > .002 or min(weights) < -.0001:
                continue
            raw = barycentric_transform(mat.inverted() @ pos, *corners, *(Vector(v) for v in np.eye(3)))
            options.append({"triangle": int(tri.index), "independent_weights": weights.tolist(),
                            "closure_mm": closure, "original_api_weights": list(raw),
                            "original_weighted_reprojection_distance_local": float(np.linalg.norm(
                                np.asarray(raw) @ np.asarray(corners) - np.asarray(mat.inverted() @ pos)))})
        checks.append({"xy": xy, "polygon": int(poly), "original_got_witness": baseline is not None,
                       "verified_options": options})
    return checks


if __name__ == "__main__":
    data = recompute_healthy_field() if is_face else inspect_probe_math()
    print("M6_REVIEW066=" + json.dumps(data, allow_nan=False))
