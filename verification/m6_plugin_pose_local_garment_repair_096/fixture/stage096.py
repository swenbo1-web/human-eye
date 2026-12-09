"""Create the ordinary replay identity without importing any private shape or score."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import os
import shutil
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_posed_garment_contact_095" / "fixture"))
from render095 import one_frame, arrays, pose_hash
from stage095 import mesh_rows, pin, save

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/fixture")
PRIOR = Path("D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095/fixture/release_001/PUBLIC.json")
MIDPOSE_SHA = "08fd6dabec24c314a235181f6ee2e97a0cb21d736b3de456832e4b464eaed8c4"
NEAR = (49.34375, 49.65625)
MAIN_SCHEDULE = (49, 49.5, 50)


def copy_checked(row, destination):
    origin = Path(row["path"])
    assert pin(origin) == row and not destination.exists()
    shutil.copyfile(origin, destination)
    actual = pin(destination)
    assert actual["sha256"] == row["sha256"] and actual["bytes"] == row["bytes"]
    return actual


def scope_indices(mesh, registry):
    """Find authorized interior independently of any contact, displacement, or healthy mesh."""
    polys = {int(index) for index in registry["sleeve_polygons"]}
    inside, outside = set(), set()
    incidence = Counter()
    for polygon in mesh.polygons:
        vertices = tuple(polygon.vertices)
        if polygon.index in polys:
            inside.update(vertices)
            incidence.update(tuple(sorted(pair)) for pair in polygon.edge_keys)
        else:
            outside.update(vertices)
    boundary_edges = [edge for edge, count in incidence.items() if count != 2]
    boundary_vertices = {vertex for pair in boundary_edges for vertex in pair}
    arm_vertices = set(map(int, registry["arm_triangles"].flat))
    writable = sorted(inside - outside - boundary_vertices - arm_vertices)
    assert writable and not inside & arm_vertices
    return {
        "vertex_count": len(mesh.vertices),
        "sleeve_interior_vertices": writable,
        "sleeve_boundary_edges": sorted(boundary_edges),
        "sleeve_boundary_vertices": sorted(boundary_vertices),
        "sleeve_join_vertices": sorted(inside & outside),
        "authority": "only native vertices internal to the registered left-sleeve polygon set",
        "per_point_mm": 4.,
        "sum_mm": 8.,
        "closed_edit_window": [49., 50.],
    }


def native(scene, entry):
    selected = {n: scene.objects[n].evaluated_get(bpy.context.evaluated_depsgraph_get())
                for n in set(entry["objects"].values())}
    return pose_hash(entry, selected)


def live_signature(scene, entry, registry):
    subject = scene.objects[entry["objects"]["sleeve"]]
    mesh = subject.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    tri, poly = mesh_rows(mesh)
    for role in ("sleeve", "arm"):
        rows = registry[role + "_rows"]
        assert np.array_equal(tri[rows], registry[role + "_triangles"])
        assert np.array_equal(poly[rows], registry[role + "_polygons"])
    return native(scene, entry)


def stage(directory):
    directory.mkdir()
    t0 = time.perf_counter()
    old = json.loads(PRIOR.read_bytes())["cases"]["midpose"]
    assert old["blend"]["sha256"] == MIDPOSE_SHA
    assert (Path(old["blend"]["path"]).parent.parent / "PUBLIC.json").resolve() == PRIOR.resolve()
    parts = copy_checked(old["registration"], directory / "PARTS.npz")
    explanation = copy_checked(old["registration_explanation"], directory / "PARTS.json")
    with np.load(parts["path"], allow_pickle=False) as npz:
        registry = {key: npz[key] for key in npz.files}
    mid = directory / "midpose"
    mid.mkdir()
    copy = copy_checked(old["blend"], mid / "INPUT.blend")
    bpy.ops.wm.open_mainfile(filepath=copy["path"], load_ui=False)
    scene = bpy.context.scene
    frame_loaded = float(scene.frame_current_final)
    scope = scope_indices(scene.objects[old["objects"]["sleeve"]].data, registry)
    save(directory / "EDIT_SCOPE.json", scope)
    scope_pin = pin(directory / "EDIT_SCOPE.json")
    common = {key: old[key] for key in ("objects", "scene", "rig", "action", "fps", "units_m",
                                           "object_name", "mesh_name", "vertex_count", "views")}
    common.update(registration=parts, registration_explanation=explanation, edit_scope=scope_pin)
    cases = {"midpose": {**common, "blend": copy, "initial_frame": frame_loaded,
                         "schedule": list(MAIN_SCHEDULE), "samples": list(MAIN_SCHEDULE),
                         "replay_range": [49, 50], "photos": {}}}
    for f, images in old["photos"].items():
        frame = float(f)
        scene.frame_set(int(frame), subframe=frame - int(frame))
        bpy.context.view_layer.update()
        evaluated_sha = live_signature(scene, old, registry)
        cases["midpose"]["photos"][f] = {}
        for view, row in images.items():
            assert row["pose_sha256"] == evaluated_sha
            p = mid / (f.replace(".", "_") + "_" + view + ".png")
            photo = copy_checked({key: row[key] for key in ("path", "sha256", "bytes")}, p)
            cases["midpose"]["photos"][f][view] = {**row, **photo}
    native_faces = {role: np.unique(registry[role + "_polygons"]).tolist() for role in ("sleeve", "arm")}
    for name, frame in zip(("near", "reverse_near"), NEAR, strict=True):
        leaf = directory / name
        leaf.mkdir()
        bpy.ops.wm.open_mainfile(filepath=copy["path"], load_ui=False)
        scene = bpy.context.scene
        scene.frame_set(int(frame), subframe=frame - int(frame))
        bpy.context.view_layer.update()
        before = live_signature(scene, old, registry)
        asset = leaf / "INPUT.blend"
        assert bpy.ops.wm.save_as_mainfile(filepath=str(asset), compress=False) == {"FINISHED"}
        bpy.ops.wm.open_mainfile(filepath=str(asset), load_ui=False)
        scene = bpy.context.scene
        assert float(scene.frame_current_final) == frame
        assert live_signature(scene, old, registry) == before
        signed = one_frame(leaf, scene, old, frame, native_faces)
        assert all(row["pose_sha256"] == before for row in signed.values())
        cases[name] = {**common, "blend": pin(asset), "initial_frame": frame,
                       "schedule": [frame], "samples": [frame], "replay_range": [frame, frame],
                       "photos": {str(frame): signed}}
    assert pin(Path(old["blend"]["path"])) == old["blend"] and pin(mid / "INPUT.blend") == copy
    save(directory / "PUBLIC.json", {"cases": cases, "public_provenance": pin(PRIOR),
                                     "pid": os.getpid(), "blender_version": bpy.app.version_string,
                                     "elapsed_s": time.perf_counter() - t0})


if __name__ == "__main__":
    (release,) = [Path(arg).resolve() for arg in sys.argv[sys.argv.index("--") + 1:]]
    assert release.parent == RAW.resolve()
    stage(release)
