"""The independent 067 holdout builder and native audits."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
from mathutils import Vector
import numpy as np

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / "m6_plugin_eye_surface_reconstruction_066"
sys.path.insert(0, str(PREV))
sys.path.insert(0, str(HERE))
# Load the earlier independent geometry extractor without altering it.
from importlib.util import module_from_spec, spec_from_file_location
spec = spec_from_file_location("native_evidence_066", PREV / "native066.py")
previous = module_from_spec(spec)
spec.loader.exec_module(previous)

from fixture066 import need, pin, put, read


def register(region, obj, data, camera, first_pixel, opposite_pixel, *, read_support=False):
    from face_native import connected, project

    width, height = camera["resolution"]
    scale = camera["ortho_scale"]
    matrix = np.asarray(camera["matrix_world"], dtype=np.float64)
    outward = matrix[:3, 2]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene
    world = data["world"]
    triangles = data["faces"]
    optical = project(world, matrix, width, height, scale)

    def locate(pixel):
        x, y = pixel
        start = matrix[:3, 3] + matrix[:3, 0] * ((x-width/2)*scale/width) + matrix[:3, 1] * ((height/2-y)*scale/height)
        hit, point, normal, polygon, seen, _ = scene.ray_cast(depsgraph, Vector(start), Vector(-outward), distance=1.5)
        need(hit and seen.original == obj and np.dot(normal, outward) >= .30, "Holdout has no qualified actual first skin")
        candidates = []
        for row in np.flatnonzero(data["polygons"] == polygon):
            corners = world[triangles[row]]
            uv = np.linalg.lstsq((corners[1:]-corners[0]).T, np.asarray(point)-corners[0], rcond=None)[0]
            weights = np.array([1-uv.sum(), *uv])
            if np.min(weights) > .0005 and np.linalg.norm(weights@corners-point) <= 2e-6:
                candidates.append((row, weights))
        need(len(candidates) == 1, "The holdout ray does not name one exact triangle interior")
        row, weights = candidates[0]
        return (int(polygon), int(row), weights, np.asarray(point), start)

    poly, row, weights, anchor, ray_origin = locate(first_pixel)
    _, opposite_face, _, reference, _ = locate(opposite_pixel)
    slot = data["material"][row]
    need(data["material"][opposite_face] == slot and obj.material_slots[slot].name == region["material"],
         "Holdout is not on the registered current and opposite same-material skin")
    if read_support:
        return anchor, reference, outward
    units = float(scene.unit_settings.scale_length)
    scale_px = scale/max(width,height)*units*1000
    # The protect band is above the trial center and spans the actual lower lid.
    # Its row comes from the approved public eye crop, not the synthetic defect.
    x, y = optical.T
    x0, y0 = first_pixel
    x1, y1 = opposite_pixel
    lower = (np.abs(x-x0)*scale_px < 9.) & (y >= y0-50) & (y <= y0-27)
    other = (np.abs(x-x1)*scale_px < 10.) & (np.abs(y-y1)*scale_px < 12.)
    potential = (np.linalg.norm((optical-np.asarray(first_pixel))*scale_px, axis=1) < 10.) & ~lower & ~other
    same_material = np.zeros(len(world), dtype=bool)
    same_material[triangles[data["material"] == slot]] = True
    potential &= same_material
    allowed = connected(potential, np.unique(np.sort(triangles[:, ((0,1),(1,2),(2,0))].reshape(-1,2), axis=1), axis=0),
                       list(map(int, triangles[row])))
    need(np.all(potential[triangles[row]]) and lower.any() and other.any() and not np.any(lower & other),
         "Holdout registration cannot prove protected and edit boundaries")
    radial = region["allow_brush_radius_mm"]/1000
    reg = {"object_name": obj.name, "source_triangle": row, "source_polygon": poly,
           "source_vertices": triangles[row].tolist(), "source_corner_loops": data["loops"][row].tolist(),
           "barycentric": weights.tolist(), "point_world": anchor.tolist(), "view_direction_outward": outward.tolist(),
           "visibility_ray": {"origin_world": ray_origin.tolist(), "direction_world": (-outward).tolist(),
                              "max_distance_world": 1.5}, "units_m": units, "frame": [scene.frame_current, scene.frame_subframe],
           "hard_regions": {"lower_lid": np.flatnonzero(lower).tolist(), "contralateral_eye": np.flatnonzero(other).tolist()},
           "transition_vertices": allowed.tolist(), "max_radius_m": radial}
    return reg, reference, matrix


def build_holdout(job, where, obj, scene):
    region = job["registration"]
    first, opposite = region["nominal_centers_px"]
    camera = region["declared_camera"]
    initial = previous.native_read(obj)
    existing, _, matrix = register(region, obj, initial, camera, first, opposite)
    need(obj.data.shape_keys is None, "The isolated damage generator must not edit an existing authored key")
    world = initial["world"]
    point = np.asarray(existing["point_world"])
    front = np.asarray(existing["view_direction_outward"])
    units = existing["units_m"]
    r = (world-point) @ matrix[:3, :2] * units*1000
    scaled = np.minimum(np.linalg.norm(r, axis=1)/region["damage_support_mm"], 1.)
    allowed = np.isin(np.arange(len(world)), existing["transition_vertices"])
    depth = region["damage_peak_mm"]*(1-scaled)**4*(4*scaled+1)*allowed
    delta = (-depth[:,None]*front/(units*1000)) @ np.linalg.inv(initial["matrix"][:3,:3]).T
    edited = np.ascontiguousarray(initial["base"]+delta, dtype=np.float32)
    obj.data.vertices.foreach_set("co", edited.ravel())
    obj.data.update()
    bpy.context.view_layer.update()
    actual = previous.native_read(obj)
    # Keep one complete shared native object identity, including quad diagonals.
    need(all(np.array_equal(initial[key], actual[key]) for key in ("faces","loops","polygons","authored")),
         "Holdout manufactured perturbation changed independent triangle or authored-normal identity")
    moved = np.any(initial["points"] != actual["points"], axis=1)
    need(np.any(moved) and not np.any(moved & ~allowed),
         f"Holdout generated {int(moved.sum())} positions and {int((moved & ~allowed).sum())} outside support")
    reg, reference, _ = register(region, obj, actual, camera, first, opposite)
    need(existing["source_triangle"] == reg["source_triangle"] and
         existing["transition_vertices"] == reg["transition_vertices"] and
         existing["hard_regions"] == reg["hard_regions"], "The damage changed the declared permission")
    bpy.context.preferences.filepaths.save_version = 0
    file = where/"input.blend"
    need(bpy.ops.wm.save_as_mainfile(filepath=str(file), check_existing=False, copy=True) == {"FINISHED"},
         "Unable to save the isolated, controlled damaged source")
    right, up = matrix[:3,0], matrix[:3,1]
    left_eye = {"center_world": reg["point_world"], "outer_axis": (-right).tolist(), "down_axis": (-up).tolist(),
                "width_mm": 12., "height_mm": 10., "canthal_width_mm": 15.5, "support_top_mm": -5.}
    right_eye = {**left_eye, "center_world": reference.tolist(), "outer_axis": right.tolist(), "canthal_width_mm": 15.93}
    center = np.asarray(reg["point_world"])
    angle = (front + .34*right + .035*up).tolist()
    original_frame = {"target": [0.03, 0., .922], "back": front.tolist(), "up": up.tolist(), "scale": .155, "crop": None}
    local = {"target": center.tolist(),"back": angle,"up":up.tolist(),"scale":.086,"crop":[272,328,1168,1112]}
    marker = {a:reg[b] for a,b in (("triangle","source_triangle"),("polygon","source_polygon"),("vertices","source_vertices"),
                                  ("corner_loops","source_corner_loops"),("barycentric","barycentric"))}
    optics = {"size": 1440, "views": {"front": {**local, "back": front.tolist()}, "target_angle": local,
                                    "portrait": original_frame},
              "closeup": {"center_triangle": reg["source_triangle"], "target": center.tolist(), "scale": .020,
                          "markers": [marker], "outward": front.tolist()}}
    private = where / "PRIVATE_TRUTH.npz"
    with private.open("xb") as output:
        np.savez_compressed(output, **initial)
    return {"registration": reg, "settings": {"material": region["material"], "target": left_eye, "reference": right_eye},
            "optics": optics, "candidate_input": pin(file), "private_healthy_native": pin(private),
            "private_damage_moved_count": int(moved.sum()),
            "private_damage_actual_peak_mm": float(np.linalg.norm((initial["world"]-actual["world"]),axis=1).max()*units*1000)}


if __name__ == "__main__":
    start = perf_counter_ns()
    job_path = Path(sys.argv[sys.argv.index("--")+1])
    job = read(job_path)
    source = pin(bpy.data.filepath)
    need(source == job["source"], "Independent process opened different source bytes")
    scene = bpy.context.scene
    obj = scene.objects[job["object_name"]]
    if obj.mode != "OBJECT":
        need(obj == bpy.context.view_layer.objects.active, "Expected native source mesh is not active")
        bpy.ops.object.mode_set(mode="OBJECT")
    operations = {"build_holdout": build_holdout, "capture": previous.capture,
                  "photographs": previous.photographs, "bilateral": previous.bilateral}
    result = operations[job["action"]](job, job_path.parent, obj, scene)
    put(job_path.parent / "NATIVE.json", {"source": source, "pid": os.getpid(),
                                        "wall_ns": perf_counter_ns()-start, **result})
