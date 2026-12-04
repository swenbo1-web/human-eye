"""Evaluate the two retrospective scalar fields in a separate, unsaved Blender scene."""
import hashlib
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from surface_probe import (GEOMETRY, LIVE, OUTPUT, angles, current_only_options, hinges,
                           native_masks, record, scoring)


def world_points(obj):
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    local = np.empty(3 * len(mesh.vertices), np.float32)
    mesh.vertices.foreach_get("co", local)
    mat = np.asarray(obj.matrix_world, dtype=float)
    return (local.reshape(-1, 3).astype(float) @ mat[:3, :3].T + mat[:3, 3]) * 1000.


def asset_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify():
    case = record(GEOMETRY / "fixture_001/public/CURRENT.json")
    path = Path(bpy.data.filepath)
    assert path.resolve() == Path(case["asset"]["path"]).resolve()
    input_sha = asset_sha(path)
    assert input_sha == case["asset"]["sha256"]
    obj = bpy.data.objects[case["object_name"]]
    before = world_points(obj)
    with np.load(GEOMETRY / "current_native_001/NATIVE.npz") as current, np.load(LIVE / "ACTUAL_NATIVE_PREVIEW.npz") as preview:
        assert np.array_equal(before, current["world_mm"])
        faces = current["faces"]
        delta = preview["world_mm"] - before
    bound = record(LIVE / "BIND.json")["value"]
    estimate = record(LIVE / "ACTUAL_TRIAL.json")["value"]["surface_estimate"]
    axis = np.array(bound["outward_world"])
    permit, movable, edges = native_masks(before, faces, bound, estimate)
    edge, pairs = hinges(faces, permit)
    fields, _ = current_only_options(before, faces, axis, delta @ axis, movable, edges, pairs, estimate)
    assert obj.data.shape_keys is None
    basis = obj.shape_key_add(name="Basis")
    original_local = np.empty(3 * len(basis.data), np.float32)
    basis.data.foreach_get("co", original_local)
    local_axis = np.linalg.solve(np.asarray(obj.matrix_world, dtype=float)[:3, :3], axis)
    actual = {}
    for name in ("distributed_equal_total", "distributed_equal_peak"):
        key = obj.shape_key_add(name=name, from_mix=False)
        coordinates = original_local.reshape(-1, 3).astype(float) + fields[name][:, None] * local_axis / 1000.
        key.data.foreach_set("co", coordinates.astype(np.float32).reshape(-1))
        key.value = 1.
        obj.data.update()
        bpy.context.view_layer.update()
        displaced = world_points(obj) - before
        assert np.all(displaced[~movable] == 0) and np.abs(displaced - fields[name][:,None]*axis).max()<.00002
        actual[name] = displaced @ axis
        key.value = 0.
        bpy.context.view_layer.update()
        assert np.array_equal(world_points(obj), before)
        obj.shape_key_remove(key)
    obj.shape_key_remove(basis)
    bpy.context.view_layer.update()
    assert np.array_equal(world_points(obj), before) and obj.data.shape_keys is None and asset_sha(path) == input_sha
    result = {"blender":bpy.app.version_string, "process_id":os.getpid(), "input_sha256":input_sha,
              "test":"Isolated in-memory Blender evaluation only. No ordinary plugin trial, render or saved output.",
              "returned_to_original": True, "scores":scoring(before,faces,axis,permit,edge,pairs,actual)}
    (OUTPUT / "NATIVE_PROBE.json").write_text(json.dumps(result, indent=2)+"\n",encoding="utf8", newline="\n")
    print("NATIVE_PROBE_OK", [(k, v["rms_mm"]) for k,v in result["scores"].items() if isinstance(v,dict)])


if __name__ == "__main__":
    verify()
