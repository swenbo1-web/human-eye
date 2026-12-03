"""Independent factory Blender evidence. No authored score values enter the repair runtime."""

from hashlib import sha256
import importlib
import os
from pathlib import Path
import sys
from time import perf_counter_ns
import types

import bpy
import numpy as np

from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_dent_repair_022"))
sys.path.insert(0, str(HERE))
from face_native import native, register, rows

from fixture066 import need, pin, put, read


def native_read(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    arrays = native(obj.data, evaluated.data)
    arrays["matrix"] = np.asarray(evaluated.matrix_world, dtype=np.float64)
    arrays["world"] = arrays["points"] @ arrays["matrix"][:3, :3].T + arrays["matrix"][:3, 3]
    arrays["material"] = rows(evaluated.data.polygons, "material_index", 1, np.int32).reshape(-1)[arrays["polygons"]]
    return arrays


def build_tight(job, where, obj, scene):
    """Bounded manufactured fixture whose only altered coordinates are under the registered public neighborhood."""
    reg = job["registration"]
    before = native_read(obj)
    world = before["world"]
    direction = np.asarray(reg["view_direction_outward"])
    at = world - np.asarray(reg["point_world"])
    radial = np.linalg.norm(at - (at @ direction)[:, None] * direction, axis=1) * 1000
    x = np.minimum(radial / job["radius_mm"], 1.)
    amount = job["peak_mm"] * (1 - x)**4 * (4*x + 1)
    allowed = np.zeros(len(world), dtype=bool)
    allowed[reg["transition_vertices"]] = True
    move = (amount > 0) & allowed
    amount[~move] = 0
    delta = (-amount[:, None] * direction / 1000) @ np.linalg.inv(before["matrix"][:3, :3]).T
    need(obj.data.shape_keys is None and obj.mode == "OBJECT" and int(move.sum()) >= 3,
         "The intended compact depression has no compatible native controls")
    coords = np.ascontiguousarray(before["base"] + delta, dtype=np.float32)
    obj.data.vertices.foreach_set("co", coords.ravel())
    obj.data.update()
    bpy.context.view_layer.update()
    after = native_read(obj)
    need(np.array_equal(before["faces"], after["faces"]) and not np.any((after["points"] != before["points"])[~move]),
         "Private fixture changed topology or coordinates outside its own support")
    actual = np.linalg.norm(after["world"] - world, axis=1)*1000
    path = where / "input.blend"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False, copy=True)
    registration, resumed = register(scene, obj, after, after["matrix"], job)
    changed = where / "PRIVATE_DAMAGE_MASK.npz"
    with changed.open("xb") as stream:
        np.savez_compressed(stream, targets=np.flatnonzero(actual > 0), displacement_mm=actual,
                            original_native_world=world, source_faces=before["faces"])
    return {"output": pin(path), "registration": registration, "qualification": resumed, "score_only": pin(changed),
            "number_changed": int(np.count_nonzero(actual)), "peak_actual_mm": float(actual.max())}


def geometry_hash(array):
    return sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def capture(job, where, obj, scene):
    before = native_read(obj)
    owner_key = job.get("editable_key")
    exercise = None
    keys = obj.data.shape_keys
    if owner_key is not None:
        key = keys.key_blocks[owner_key]
        start = float(key.value)
        need(start == 1 and keys.use_relative and key.relative_key == keys.key_blocks[0], "Inactive draft in file")
        key.value = 0.
        bpy.context.view_layer.update()
        off = native_read(obj)
        key.value = start
        bpy.context.view_layer.update()
        again = native_read(obj)
        need(np.array_equal(again["points"], before["points"]) and np.array_equal(again["faces"], before["faces"]),
             "Independent shape key failed to restore")
        before["off_points"] = off["points"]
        before["off_world"] = off["world"]
        exercise = {"layer": key.name, "value": start, "toggle_restored_exact": True,
                    "enabled_native_sha": geometry_hash(again["points"]), "disabled_native_sha": geometry_hash(off["points"])}
    slots = [s.name for s in obj.material_slots]
    animations = []
    for block in (obj, keys):
        if block is not None and (data := getattr(block, "animation_data", None)) is not None:
            animations.append({"owner": block.name, "action": data.action.name if data.action else None,
                               "nonlinear_tracks": len(data.nla_tracks), "drivers": len(data.drivers)})
    rows_path = where / "NATIVE.npz"
    with rows_path.open("xb") as stream:
        np.savez_compressed(stream, **before)
    return {"native": pin(rows_path), "object": obj.name, "units_m": scene.unit_settings.scale_length,
            "frame": [scene.frame_current, scene.frame_subframe], "materials": slots, "keys": exercise,
            "native_point_sha": geometry_hash(before["points"]), "pose_animation_sources": animations,
            "other_authored_layers": [{"name": k.name, "value": float(k.value)} for k in keys.key_blocks] if keys else []}


def photographs(job, where, obj, scene):
    renderer = job["renderer"]
    path = Path(renderer["path"])
    need(pin(path) == renderer, "Fixed renderer changed")
    package = types.ModuleType("_m6_eye_photo")
    package.__path__ = [str(path.parent)]
    sys.modules[package.__name__] = package
    visual = importlib.import_module(package.__name__ + ".local_refine_visual")
    topology = native_read(obj)
    digest = geometry_hash(topology["points"])
    expected = job.get("native_point_sha")
    need(expected is None or expected == digest, "Closed file points differ from the independently approved draft")
    meshes, condition, _ = visual.context(scene, obj, digest)
    images = visual._render(job["optics"], scene, meshes, where,
                            ("front", "target_angle", "portrait", "closeup"), lambda: None)
    need(geometry_hash(native_read(obj)["points"]) == digest, "Camera worker changed actual shape")
    return {"native_sha": digest, "image_state": condition, "images": images,
            "frame": [scene.frame_current, scene.frame_subframe], "renderer": renderer}


def bilateral(job, where, obj, scene):
    old = read(Path(job["sample_map"]["path"]))
    need(pin(job["sample_map"]["path"]) == job["sample_map"], "Scoring-only old material-point mapping changed")
    points = native_read(obj)
    dep = bpy.context.evaluated_depsgraph_get()
    scale = scene.unit_settings.scale_length * 1000
    front = np.asarray(job["front_axis"])
    direction = {key: np.asarray(value) for key, value in job["angle_axes"].items()}
    evidence = {}
    for side in ("target", "reference"):
        records = []
        for line in old[side]:
            rows_for_line = []
            for sample in line:
                expected = sample.get("front")
                if sample.get("status") != "measured" or not expected or expected["owner"] != "subject":
                    rows_for_line.append(None)
                    continue
                row = expected["row"]
                need(int(points["polygons"][row]) == expected["polygon"]
                     and int(points["material"][row]) == expected["material"], "Old stored material source changed")
                here = np.asarray(expected["barycentric"]) @ points["world"][points["faces"][row]]
                current = {}
                for role, eye in (("front", front), ("oblique", direction[side])):
                    eye = eye / np.linalg.norm(eye)
                    hit, location, _, polygon, seen, _ = scene.ray_cast(
                        dep, Vector(here + .25 * eye), Vector(-eye), distance=.5)
                    current[role] = bool(hit and seen.original == obj and polygon == expected["polygon"]
                                         and np.linalg.norm(here-np.asarray(location))*scale <= .012)
                rows_for_line.append({"source_row": row, "current_visibility": current,
                    "world": here.tolist(), "outward_depth_mm": float((here @ front) * scale)})
            records.append(rows_for_line)
        evidence[side] = records
    return {"verified_current_same_material_rays": evidence, "half_width_was_nominal_3_5_mm": True,
            "frame": [scene.frame_current, scene.frame_subframe], "scoring_only": job["sample_map"]}


def main(path):
    start = perf_counter_ns()
    job, where = read(path), path.parent
    source = pin(bpy.data.filepath)
    need(source == job["source"], "The exact requested file was not opened")
    scene = bpy.context.scene
    obj = scene.objects[job["object_name"]]
    if obj.mode != "OBJECT":
        need(bpy.context.view_layer.objects.active == obj, "Independent object mode unavailable")
        bpy.ops.object.mode_set(mode="OBJECT")
    result = {"build_tight": build_tight, "capture": capture,
              "photographs": photographs, "bilateral": bilateral}[job["action"]](job, where, obj, scene)
    put(where / "NATIVE.json", {"source": source, "pid": os.getpid(), "wall_ns": perf_counter_ns() - start, **result})


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
