"""Stage native test scenes and publicly register the two surface components."""
from hashlib import file_digest, sha256
import json
from pathlib import Path
import shutil
import sys
import time

import bpy
from mathutils import Matrix, Vector
import numpy as np


RAW = Path("D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/fixture")
sys.path.insert(0, str(RAW / "frozen"))
sys.dont_write_bytecode = True
from qualify_source import SOURCE, registered_source
from midpose_control import add_native_key, fixture_target, posed


SCHEDULE = (1, 25, 49, 49.5, 50, 75, 101)
SHORT = (49, 49.5, 50)
VIEWS = ("front", "oblique")
BASENAME = "INPUT.blend"


def save(path, data):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")


def pin(path):
    with path.open("rb") as stream:
        return {"path": str(path.resolve()), "sha256": file_digest(stream, "sha256").hexdigest(),
                "bytes": path.stat().st_size}


def mesh_rows(mesh):
    mesh.calc_loop_triangles()
    triangles = np.empty(len(mesh.loop_triangles) * 3, np.int32)
    polygons = np.empty(len(mesh.loop_triangles), np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles)
    mesh.loop_triangles.foreach_get("polygon_index", polygons)
    return triangles.reshape(-1, 3), polygons


def flags(scene, skin):
    subject = scene.objects[skin]
    return {"object_name": skin, "mesh_name": subject.data.name, "vertex_count": len(subject.data.vertices),
            "scene_name": scene.name, "units_m": scene.unit_settings.scale_length,
            "fps": scene.render.fps / scene.render.fps_base}


def register(path, skin, triangles, polygons, groups, source, provenance):
    def rows(as_ids):
        return [{"polygon": int(polygons[i]), "vertices": triangles[i].tolist(), "triangle": int(i)}
                for i in sorted(map(int, as_ids))]
    data = {**flags(bpy.context.scene, skin), "source": source, "provenance": provenance,
            "parts": {name: rows(ids) for name, ids in groups.items()},
            "triangle_topology_sha256": sha256(triangles.astype("<i4").tobytes()).hexdigest(),
            "polygon_order_sha256": sha256(polygons.astype("<i4").tobytes()).hexdigest()}
    save(path, data)
    target = path.with_suffix(".npz")
    with target.open("xb") as stream:
        arrays = {}
        for label, values in groups.items():
            ids = np.array(sorted(map(int, values)), dtype=np.int32)
            arrays[label + "_rows"] = ids
            arrays[label + "_triangles"] = triangles[ids]
            arrays[label + "_polygons"] = polygons[ids]
        np.savez_compressed(stream, **arrays)
    return pin(target), pin(path)


def camera(anchor, back, width, resolution):
    back = Vector(back).normalized()
    right = Vector((0, 0, 1)).cross(back).normalized()
    up = back.cross(right).normalized()
    orientation = Matrix((right, up, back)).transposed().to_4x4()
    orientation.translation = Vector(anchor) + back * .54
    return {"world_camera": [list(row) for row in orientation], "scale": width,
            "full_resolution": [resolution, resolution], "crop": None}


def view_set(anchor):
    return {
        "front": camera(anchor, (0, -1, .08), .245, 1024),
        "oblique": camera(anchor, (.65, -1, .30), .245, 1024),
    }


def write_case(root, name, payload, rig, scene, skin, registration, cameras, samples):
    folder = root / name
    assert folder.is_dir()
    path = folder / BASENAME
    if payload is None:
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, compress=True) == {"FINISHED"}
    else:
        shutil.copyfile(payload, path)
        assert pin(path)["sha256"] == pin(payload)["sha256"]
    owner = rig.name if rig else None
    action = rig.animation_data.action.name if rig else None
    return {**flags(scene, skin), "rig_name": owner, "rig": owner, "action_name": action, "action": action,
            "objects": {"sleeve": skin, "arm": skin}, "scene": scene.name,
            "blend": pin(path), "registration": registration[0], "registration_explanation": registration[1],
            "views": cameras, "samples": list(samples), "schedule": list(samples),
            "replay_range": [samples[0], samples[-1]]}


def add_foreground(skin_center, cameras, depth=.048):
    world = Matrix(cameras["front"]["world_camera"])
    right, up, back = [world.col[i].xyz for i in range(3)]
    center = Vector(skin_center) + depth * back
    offsets = ((-.020, -.019), (.020, -.019), (.020, .019), (-.020, .019))
    verts = [center + a * right + b * up for a, b in offsets]
    mesh = bpy.data.meshes.new("First-layer foreground test")
    mesh.from_pydata(verts, [], [(0, 1, 2), (0, 2, 3)])
    mesh.update()
    actor = bpy.data.objects.new("Foreground", mesh)
    bpy.context.scene.collection.objects.link(actor)


def sheet_control(root, kind, anchor):
    # Real native triangles in the same world pose and metre units, with a
    # dyadic point-plane equality at the apex and a positive min-gap control.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Registration"
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 101, 30
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.
    h = 2 ** -10
    origin = np.round(np.asarray(anchor) / h) * h
    height = 0. if kind == "touch" else 2 ** -12
    local = np.array([[-29*h, 0., -26*h], [29*h, 0., -26*h], [0., 0., 33*h],
                      [0., -height, 0.], [-8*h, -9*h, 10*h], [8*h, -9*h, 10*h]])
    mesh = bpy.data.meshes.new("Native surface")
    mesh.from_pydata(origin + local, [], [(3, 4, 5), (0, 1, 2)])
    mesh.update()
    actor = bpy.data.objects.new("Surface calibration", mesh)
    scene.collection.objects.link(actor)
    scene.frame_set(49)
    ids = {"sleeve": [0], "arm": [1]}
    source = {"kind": "actual_native_open_triangle_contact_control", "coordinates": "dyadic world metres"}
    reg = register(root / kind / "PARTS.json", actor.name, *mesh_rows(mesh), ids, source, {})
    return write_case(root, kind, None, None, scene, actor.name, reg, view_set(origin), SHORT)


def stage(root):
    since = time.perf_counter_ns()
    root.mkdir(parents=True, exist_ok=False)
    for name in ("original", "midpose", "occluded", "touch", "gap", "private"):
        (root / name).mkdir()
    scene, skin, rig, _, native_triangles, sleeve, arms, provenance, original_sha = registered_source()
    original_geometry = {sample: posed(scene, skin, sample) for sample in SCHEDULE}
    start, vertex, peer, sleeve_face, arm_face, target = fixture_target(
        original_geometry[49.5], native_triangles, sleeve, arms)
    control = json.loads((RAW / "frozen/MIDPOSE_CONTROL.json").read_bytes())
    assert (vertex, peer, sleeve_face, arm_face) == tuple(control[key] for key in
           ("native_sleeve_vertex", "edge_peer", "sleeve_face", "bare_arm_face"))
    part_faces = {"sleeve": sleeve.tolist(), "arm": arms.tolist()}
    triangles, polygons = mesh_rows(skin.data)
    assert np.array_equal(triangles, native_triangles)
    source = {**pin(SOURCE), "kind": "archived_component_vertex_correspondence"}
    reg = register(root / "PARTS.json", skin.name, triangles, polygons, part_faces, source,
                   {"archived_input_pins": provenance.get("inputs", [])})
    sleeve_world = original_geometry[49][np.unique(triangles[sleeve])]
    anchor = (sleeve_world.min(axis=0) + sleeve_world.max(axis=0)) * .5
    cameras = view_set(anchor)
    scene.frame_set(49)
    initial = write_case(root, "original", SOURCE, rig, scene, skin.name, reg, cameras, SCHEDULE)
    poised = posed(scene, skin, 49.5)
    actual = add_native_key(skin, vertex, target, poised)
    assert np.max(np.abs(actual - np.array(control["native_key_offset"]))) <= 1.e-6
    candidate = {sample: posed(scene, skin, sample) for sample in SCHEDULE}
    assert all(np.array_equal(candidate[i], original_geometry[i]) for i in SCHEDULE if i != 49.5)
    assert np.flatnonzero(np.any(candidate[49.5] != original_geometry[49.5], axis=1)).tolist() == [vertex]
    assert all(sha256(candidate[f].tobytes()).hexdigest() == control["states"][str(f)]["pose_geometry_sha256"]
               for f in SHORT)
    scene.frame_set(49)
    middle = write_case(root, "midpose", None, rig, scene, skin.name, reg, cameras, SCHEDULE)
    add_foreground(np.array(control["states"]["49.5"]["classified_witness"]["world_m"]), cameras)
    behind = write_case(root, "occluded", None, rig, scene, skin.name, reg, cameras, SHORT)
    own_source = pin(SOURCE)
    assert own_source["sha256"] == original_sha
    save(root / "private" / "POSE_GENERATOR.json",
         {"variant": "fixture only", "internal_control_vertices": [vertex, peer],
          "frozen": control, "sleeve_component_center": anchor.tolist(), "world_target": target.tolist(),
          "absolute_displacement_mm": start * 1000,
          "source_sha256_unchanged": own_source["sha256"]})
    cases = {"original": initial, "midpose": middle, "occluded": behind}
    cases.update({kind: sheet_control(root, kind, anchor) for kind in ("touch", "gap")})
    save(root / "BASE.json", {"cases": cases, "public_provenance": own_source,
                             "process_wall_ns": time.perf_counter_ns() - since,
                             "scope": "Only the sampled poses and registered open sheets."})


if __name__ == "__main__":
    folder = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    assert folder.parent == RAW.resolve()
    stage(folder)
