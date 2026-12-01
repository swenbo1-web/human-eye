"""Native archive diagnostic and independent camera-to-registered-skin witness."""
from __future__ import annotations

import hashlib
import importlib
import json
from pathlib import Path
import sys
import types
from time import perf_counter_ns

import bpy
from mathutils import Vector


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def witness(config, name, proof):
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    obj = scene.objects[name]
    mesh = obj.evaluated_get(depsgraph)
    mesh.data.calc_loop_triangles()
    row = mesh.data.loop_triangles[proof["source_triangle"]]
    if list(row.vertices) != proof["source_vertices"]:
        raise ValueError("Registered native triangle differs")
    coordinates = [mesh.matrix_world @ mesh.data.vertices[i].co for i in row.vertices]
    anchor = sum((x * w for x, w in zip(coordinates, proof["barycentric"], strict=True)), Vector((0, 0, 0)))
    units = scene.unit_settings.scale_length
    results = {}
    for role, pose in config["views"].items():
        back = Vector(pose["back"]).normalized()
        right = Vector(pose.get("up", (0, 0, 1))).cross(back).normalized()
        up = back.cross(right)
        local = anchor - Vector(pose["target"])
        size, scale = config["size"], pose["scale"]
        x, y = (0.5 + local.dot(right) / scale) * size, (0.5 - local.dot(up) / scale) * size
        crop = pose["crop"] or (0, 0, size, size)
        hit, hit_pt, normal, face, source, _ = scene.ray_cast(depsgraph, anchor + back * 3.0, -back)
        results[role] = {"full_pixel": [x, y], "crop_pixel": [x - crop[0], y - crop[1]],
                         "inside_crop": crop[0] <= x < crop[2] and crop[1] <= y < crop[3],
                         "render_width": crop[2] - crop[0], "render_height": crop[3] - crop[1],
                         "hit": hit, "same_object": hit and source.name == name,
                         "first_polygon": face if hit else None, "same_polygon": hit and row.polygon_index == face,
                         "first_hit_gap_mm": 1000 * units * (hit_pt - anchor).length if hit else None,
                         "incidence_cos": normal.dot(back) if hit else None,
                         "normal_offset_pixels_per_mm": (back.cross(Vector(proof["view_direction_outward"])).length
                                                         * size / (1000 * units * scale))}
    return {"triangle": int(row.index), "polygon": int(row.polygon_index), "anchor_world": list(anchor),
            "vertices": list(row.vertices), "views": results}


def save(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write(chr(10))


def main(request):
    args = json.loads(request.read_bytes())
    package = types.ModuleType("_dent023_archive_smoke")
    package.__path__ = [str(Path(args["source"]) / "human_eye_plugin")]
    sys.modules[package.__name__] = package
    native = importlib.import_module(package.__name__ + ".local_refine_native")

    current = Path(bpy.data.filepath).resolve(strict=True)
    assert current == Path(args["preview"]).resolve(strict=True)
    before = Path(args["before"]).resolve(strict=True)
    config = json.loads(Path(args["visual"]).read_bytes())
    config["first_view_set"] = "complete"
    proof = json.loads(Path(args["registration"]).read_bytes())
    name = proof["object_name"]
    folder = request.parent
    obj = bpy.context.scene.objects.get(name)
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    bpy.context.view_layer.update()
    start = perf_counter_ns()
    state = {}
    spec = {"op": "view_preview", "preview_ref": "current", "session_id": "probe",
            "registration": proof, "visual": config, "output_root": str(folder),
            "deadline_ns": perf_counter_ns() + 60_000_000_000,
            "review_file": {"path": str(before), "sha256": sha(before)},
            "expected_input_sha256": sha(current)}
    initial = native.saved_review(spec, state, current)
    assert initial["view_set"] == "complete" and initial["initial_view"] and len(initial["images"]) == 6
    save(folder / "NATIVE_INITIAL.json", initial)
    again = native.saved_review({**spec, "view_set": "complete"}, state, current)
    assert again["work"]["image_reuses"] == 6 and not again["initial_view"]
    save(folder / "NATIVE_REPEAT.json", again)
    save(folder / "NATIVE_RECEIPT.json", native.saved_review({**spec, "op": "review"}, state, current))
    recovered = witness(config, name, proof)
    bpy.ops.wm.open_mainfile(filepath=str(before))
    source = witness(config, name, proof)
    save(folder / "NATIVE_CAMERA_WITNESS.json", {"before": source, "current": recovered,
                                                "elapsed_ns": perf_counter_ns() - start})


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
