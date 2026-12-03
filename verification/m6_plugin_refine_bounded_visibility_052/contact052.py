"""Export the preserved live post-write snapshot and confirm a fresh native read."""
from __future__ import annotations

import json
from pathlib import Path
import os
import sys
from time import perf_counter_ns

import numpy as np


def pack(job_path):
    import bpy

    job_path = Path(job_path)
    job = json.loads(job_path.read_bytes())
    location = job_path.parent
    started = perf_counter_ns()
    namespace = bpy.app.driver_namespace["_human_eye_local_refine_v1"]
    scope = namespace["scope"]
    preview = scope["deformation_visibility"]
    assert (scope["ref"], scope["active"], scope["evaluated"], scope["bounded_trial_attempts"]) == (
        job["scope_ref"], job["preview_ref"], job["geometry_sha256"], 3)
    assert preview["status"] == "clear" and preview["preview_ref"] == scope["active"]
    native_modules = [module for name, module in sys.modules.copy().items()
                      if name.endswith(".local_refine_native") and module and hasattr(module, "capture_contact")
                      and Path(module.__file__).resolve().is_relative_to(Path(job["product_root"]).resolve())]
    assert len(native_modules) == 1
    native = native_modules[0]
    stored = scope["deformation_contact_snapshot"]
    fresh = native.capture_contact()
    assert set(stored) == set(fresh) and not stored["issues"] and not fresh["issues"]
    assert all(stored[key] == fresh[key] for key in stored if key not in {"meshes", "wall_ns"})
    assert tuple(stored["meshes"]) == tuple(fresh["meshes"])
    for identity, expected in stored["meshes"].items():
        actual = fresh["meshes"][identity]
        assert expected.keys() == actual.keys()
        assert all(np.array_equal(arr, actual[key]) and arr.dtype == actual[key].dtype
                   for key, arr in expected.items())

    reg = job["registration"]
    subject = ("object", reg["object_name"])
    obj = bpy.context.scene.objects[subject[1]]
    mesh = native.mesh_read(obj)
    assert mesh.geometry() == job["geometry_sha256"]
    points = fresh["meshes"][subject]["points"]
    assert native.arrays_digest(mesh.points) == job["expected_support_sha256"] == native.arrays_digest(
        points.astype(mesh.points.dtype))
    moving = scope["deformation_mask"]
    assert moving.dtype == np.bool_ and moving.sum() == 57
    assert fresh["meshes"][subject]["triangles"].shape[1] == 3
    assert int(moving[fresh["meshes"][subject]["triangles"]].any(axis=1).sum()) == 132
    arrays = {"moving": moving}
    surfaces = []
    for i, (identity, geometry) in enumerate(fresh["meshes"].items()):
        prefix = f"mesh_{i:03}_"
        arrays.update({prefix + field: data for field, data in geometry.items()})
        surfaces.append({"identity": list(identity), "prefix": prefix, "fields": list(geometry)})
    with (location / "SNAPSHOT.npz").open("xb") as out:
        np.savez_compressed(out, **arrays)
    proof = {"snapshot": {key: val for key, val in fresh.items() if key != "meshes"},
             "meshes": surfaces, "subject": list(subject), "registration": reg, "frame": reg["frame"],
             "registered_ray": reg["visibility_ray"], "scope_ref": scope["ref"], "preview_ref": scope["active"],
             "geometry_sha256": scope["evaluated"], "coordinate_sha256": job["expected_support_sha256"],
             "work_already_spent_box_rows": job["work_already_spent_box_rows"],
             "fresh_capture_matches_product_endpoint": True, "actual_post_write_receipt": preview["after"],
             "product_endpoint_wall_ns": stored["wall_ns"], "export_pid": os.getpid(),
             "export_wall_ns": perf_counter_ns() - started}
    with (location / "SNAPSHOT.json").open("x", encoding="utf8") as out:
        json.dump(proof, out, ensure_ascii=False, indent=2)
    print("052_CONTACT_CAPTURED_AND_MATCHED")
