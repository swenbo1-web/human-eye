"""Fresh, source-bound neutral inputs for both 077 arms.

No task point or historical answer is shown on the images. Eye corner metadata
from the existing fixture sets the framing of the two optional neighbourhood views.
"""
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns
import types

import numpy as np


HERE = Path(__file__).resolve().parent
WORKTREE = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_local_profile_037"))
from native037 import BLENDER, _run_blender, load, receipt, write

RUNS = Path("D:/HumanEye/runs")
PREVIOUS = RUNS / "M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076"
ROOT = RUNS / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077"
ORIGIN = "top-left continuous pixel coordinates; x right, y down"


def _require_file(pin):
    if receipt(pin["path"]) != pin:
        raise ValueError("registered gallery source changed")
    return pin


def _config():
    artec_path = PREVIOUS / "artec_input" / "INPUT.json"
    artec = load(artec_path)
    archive_path = PREVIOUS / "wind" / "construct_001" / "SOURCES.json"
    wind = load(archive_path)
    wind_config_path = PREVIOUS / "wind" / "WIND_READ_CONFIG.json"
    wind_config = load(wind_config_path)
    return {
        "artec": {
            "observation": artec["expression_repair"]["observation"],
            "registered_source": receipt(artec_path),
            "sources": {
                "current": {"source": artec["asset"], "origin": "Current scan; both eyes are present.",
                    "readback": load(_require_file(artec["input_details"])["path"])["real_arrays"],
                    "array_fields": ["current_mesh_xyz", "current_faces"], "millimetre_arrays": False},
                "historical": {"source": artec["history_blend"],
                    "origin": "Same scan in the same pose before the local test deformation.",
                    "readback": receipt(PREVIOUS / "artec_input" / "HISTORY_WORLD.npz"),
                    "array_fields": ["world_mm", "faces"], "millimetre_arrays": True}},
        },
        "wind": {
            "observation": wind_config["observation"],
            "registered_source": receipt(wind_config_path), "archive_record": receipt(archive_path),
            "sources": {
                "current": {"source": wind["source"], "origin": "Current V21 eye design; both eyes are present.",
                    "readback": wind["native_current"], "array_fields": ["world", "triangles"],
                    "millimetre_arrays": False},
                "historical": {"source": wind["historical_reconstruction"],
                    "origin": "Reconstruction of the author's same-side polygon and UV archive before the eye was replaced; source topology and material coverage differ.",
                    "readback": wind["native_archive"], "array_fields": ["world", "triangles"],
                    "millimetre_arrays": False, "materials_unregistered": True}},
        },
    }


def _modules():
    name = "_m6_gallery_077_native"
    package = types.ModuleType(name)
    package.__path__ = [str(WORKTREE / "human_eye_plugin")]
    sys.modules[name] = package
    return [importlib.import_module(name + "." + module) for module in
            ("local_refine_native", "local_refine_visual", "local_refine_coarse_eye_native")]


def _view_frames(observation, source, obj, coarse):
    from mathutils import Vector
    import bpy

    camera = observation["cameras"]
    views = dict(camera)
    front = coarse.Camera(camera["front"])
    graph = bpy.context.evaluated_depsgraph_get()
    oblique = np.asarray(camera["oblique"]["world_camera"], dtype=float)
    for side, landmarks in observation["eyes"].items():
        eyes = np.asarray(landmarks, dtype=float)
        spread = abs(eyes[0, 0] - eyes[1, 0]) * front.world_per_pixel
        query = eyes.mean(axis=0)
        hit, point, _normal, _polygon, owner, _world = front.ray(source, graph, query)
        if not hit or owner.original != obj:
            # Fall back to the same screen-framed image with no invented ray.
            views["left_near" if side.endswith("left") else "right_near"] = dict(camera["oblique"])
            continue
        center = np.asarray(point - Vector(.38 * spread * front.up), dtype=float)
        nearby = oblique.copy()
        nearby[:3, 3] = center + np.sum((oblique[:3, 3] - center) * oblique[:3, 2]) * oblique[:3, 2]
        views["left_near" if side.endswith("left") else "right_near"] = {
            "world_camera": nearby.tolist(), "scale": 1.75 * spread,
            "full_resolution": camera["oblique"]["full_resolution"],
        }
    return views


def _images(folder, scene, meshes, views, snapshot, geometry, visual):
    import bpy
    from mathutils import Matrix

    frames = {}
    size = views["front"]["full_resolution"][0]
    settings = {"size": size, "views": {"front": {"target": [0., 0., 0.]}}, "neutral_studio": True}
    with visual._studio(settings, scene, meshes) as (studio, camera):
        for role, registered in views.items():
            path = folder / (role + ".png")
            if path.exists():
                raise FileExistsError(path)
            if registered["full_resolution"] != [size, size]:
                raise ValueError("unexpected gallery canvas size")
            start = perf_counter_ns()
            camera.matrix_world = Matrix(registered["world_camera"])
            camera.data.ortho_scale = registered["scale"]
            studio.view_layers[0].update()
            camera_receipt = {"world_camera": [list(row) for row in camera.matrix_world],
                "scale": camera.data.ortho_scale, "full_resolution": [size, size], "crop": None}
            if not np.allclose(camera_receipt["world_camera"], registered["world_camera"], rtol=0., atol=2e-6):
                raise ValueError("render frame changed from the requested registered optics")
            studio.render.filepath = str(path)
            if bpy.ops.render.render(write_still=True, scene=studio.name) != {"FINISHED"}:
                raise ValueError("neutral gallery render failed")
            image = visual.image_pin(path)
            if [image["width"], image["height"]] != [size, size]:
                raise ValueError("rendered gallery canvas mismatch")
            png = receipt(path)
            identity = json.dumps([snapshot["sha256"], geometry, role, camera_receipt, png["sha256"]],
                                  sort_keys=True, separators=(",", ":")).encode()
            frames[role] = {**camera_receipt, "file": png, "image_ref": "reference-image:" + sha256(identity).hexdigest(),
                            "coordinates": ORIGIN, "wall_ns": perf_counter_ns()-start}
    return frames


def _source(job, folder, common_views):
    import bpy

    began = perf_counter_ns()
    native, visual, coarse = job["modules"]
    observation = job["observation"]
    spec = job["part"]
    pin = _require_file(spec["source"])
    if bpy.ops.wm.open_mainfile(filepath=pin["path"], load_ui=False, use_scripts=False) != {"FINISHED"}:
        raise ValueError("cannot open gallery Blender source")
    source = bpy.context.scene
    frame = [source.frame_current, source.frame_subframe]
    units = source.unit_settings.scale_length
    if frame != observation["frame"] or units != observation["units_m"]:
        raise ValueError("gallery source pose or units differ")
    obj = source.objects[observation["object_name"]]
    if obj.mode == "SCULPT" and bpy.context.view_layer.objects.active == obj:
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    mesh = native.mesh_read(obj)
    geometry = mesh.geometry()
    world = mesh.world
    with np.load(_require_file(spec["readback"])["path"], allow_pickle=False) as independent:
        points_key, faces_key = spec["array_fields"]
        compared_world = world * units * 1000. if spec["millimetre_arrays"] else world
        if (not np.array_equal(independent[points_key], compared_world)
                or not np.array_equal(independent[faces_key], mesh.faces)):
            raise ValueError("fresh Blender gallery differs from independently read document")
    data = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    material = native.coordinates(data.polygons, "material_index", 1, np.int32)[mesh.polygons]
    array_path = folder / "NATIVE.npz"
    with array_path.open("xb") as stream:
        np.savez_compressed(stream, world=world, triangles=mesh.faces, polygons=mesh.polygons,
                            triangle_loops=mesh.loops, material_slots=material)
    meshes, appearance, _stamp = visual.context(source, obj, geometry)
    view_frames = _view_frames(observation, source, obj, coarse) if common_views is None else common_views
    result = {
        "source": pin, "object_name": obj.name, "frame": frame, "units_m": units, "origin": spec["origin"],
        "geometry_sha256": geometry, "appearance_sha256": appearance, "native": receipt(array_path),
        "independent_native": spec["readback"], "same_native_coordinates_and_faces": True,
        "rendered_meshes": [item.name for item in meshes],
        "skin_material_slots": None if spec.get("materials_unregistered") else observation["skin_material_slots"],
        "views": _images(folder, source, meshes, view_frames, pin, geometry, visual),
        "render_native_digest_unchanged": native.mesh_read(obj).geometry() == geometry,
        "wall_ns": perf_counter_ns()-began,
    }
    _require_file(pin)
    if not result["render_native_digest_unchanged"]:
        raise ValueError("render unexpectedly changed evaluated geometry")
    write(folder / "RENDERED.json", result)
    return result, view_frames


def worker(job_path, folder):
    group = load(job_path)
    modules = _modules()
    common_views = None
    sources = {}
    for role in ("current", "historical"):
        part = folder / role
        part.mkdir()
        sources[role], common_views = _source(
            {"modules": modules, "observation": group["observation"], "part": group["sources"][role]},
            part, common_views)
    write(folder / "CASES.json", {"pid": os.getpid(), "sources": sources,
        "registered_source": group["registered_source"]})


def render(output):
    output.mkdir(exist_ok=False)
    cases = {}
    for name, group in _config().items():
        folder = output / name
        folder.mkdir()
        process = _run_blender(BLENDER, {"source": group["sources"]["current"]["source"], **group},
                               folder, 110, worker=HERE / "render077.py", required_result="CASES.json")
        cases[name] = {**load(folder / "CASES.json"), "process": process}
    write(output / "GALLERY.json", {"cases": cases, "coordinates": ORIGIN,
        "display": "identical native neutral Workbench, original 1440 pixels",
        "renderer": receipt(__file__), "trusted_visual_module": receipt(WORKTREE/"human_eye_plugin"/"local_refine_visual.py")})
    print(receipt(output / "GALLERY.json"), flush=True)


if __name__ == "__main__":
    if "--" in sys.argv:
        worker(*map(Path, sys.argv[sys.argv.index("--") + 1:]))
    else:
        ROOT.mkdir(exist_ok=True)
        render(ROOT / (sys.argv[1] if len(sys.argv) > 1 else "gallery"))
