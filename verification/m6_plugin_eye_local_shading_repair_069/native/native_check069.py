"""Verify the actual native shading helper in a writer and a fresh Blender process."""
import importlib.util
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def load_helper(path):
    spec = importlib.util.spec_from_file_location("native_overlay", path)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


def put(path, property):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(property, stream, indent=2)


def writer(args, helper, obj, shape, folder):
    triangle = args["anchor"]
    auth = args["authority"]
    active_key = obj.data.shape_keys.key_blocks[shape] if shape else None
    baseline = helper.snapshot(obj)
    approved = set(auth["allowed_vertices"])
    hard = set(auth["protected_vertices"])
    slots = set(auth["skin_slots"])
    selected = np.flatnonzero(np.isin(baseline["loops"], baseline["triangles"][triangle])).tolist()
    assert len(selected) == args["loop_count"]
    if "guide" in args:
        guide = json.loads(Path(args["guide"]).read_bytes())
        directions = {row["loop"]: row["normal"] for row in guide["guide"]}
        assert set(selected) == set(guide["allowed_loops"]) == set(directions)
    else:
        with np.load(args["prior_normal"]) as source:
            directions = {row: source["normal"][row].tolist() for row in selected}
    plan = helper.plan(obj, triangle, directions, approved, hard, slots, allowed_loops=set(selected))
    layers_before = set(bpy.data.meshes.keys()), set(bpy.data.objects.keys()), set(bpy.data.node_groups.keys())
    mod = helper.install(obj, plan)
    applied = helper.verify(obj, baseline, plan)
    closed = helper.signature(obj)
    name = mod.name
    if "scene_objects" in args:
        assert len(bpy.context.scene.objects) == args["scene_objects"]
    helper.toggle(obj, name, False)
    restored = helper.verify(obj, baseline, plan, active=False)
    raw_open = helper.signature(obj)
    geometric_states = []
    if active_key is not None:
        active_key.value = 0.
        off_base = helper.snapshot(obj)
        helper.toggle(obj, name, True)
        off_trial = helper.snapshot(obj)
        assert off_base["static_sha256"] == off_trial["static_sha256"]
        other = np.ones(len(off_base["normals"]), dtype=np.bool_)
        other[selected] = False
        assert np.array_equal(off_base["raw"][other], off_trial["raw"][other])
        assert np.array_equal(off_base["normals"][other], off_trial["normals"][other])
        assert np.any(off_trial["normals"][selected] != off_base["normals"][selected])
        geometric_states += [off_base["state_sha256"], off_trial["state_sha256"]]
        active_key.value = 1.
    helper.toggle(obj, name, True)
    assert helper.signature(obj) == closed
    helper.remove(obj, name)
    assert layers_before == (set(bpy.data.meshes.keys()), set(bpy.data.objects.keys()), set(bpy.data.node_groups.keys()))
    assert helper.signature(obj) == raw_open
    mod = helper.install(obj, plan)
    assert helper.signature(obj) == closed
    # Protected-face change and a personally unapproved row must be refused.
    protected_reason = None
    try:
        helper.toggle(obj, mod, False)
        helper.remove(obj, mod)
        helper.plan(obj, triangle, directions, approved, hard | set(baseline["triangles"][triangle]),
                    slots, allowed_loops=set(selected))
    except ValueError as exc:
        protected_reason = str(exc)
    assert protected_reason == "shading_corner_permission_or_native_layer_mismatch"
    mod = helper.install(obj, plan)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / "draft.blend"))
    result = {"plan": plan, "layer": mod.name, "applied": applied, "restored": restored,
              "sealed": closed, "uncorrected_signature": raw_open, "geometry_key_disabled_states": geometric_states,
              "protected_scope": protected_reason, "native_data_resources_restored": True}
    put(folder / "WRITE_RESULT.json", result)


def reader(args, helper, obj, shape, folder):
    written = json.loads((folder / "WRITE_RESULT.json").read_text(encoding="utf-8"))
    layer = written["layer"]
    if "scene_objects" in args:
        assert len(bpy.context.scene.objects) == args["scene_objects"]
    assert helper.signature(obj) == written["sealed"]
    helper.toggle(obj, layer, False)
    assert helper.signature(obj) == written["uncorrected_signature"]
    helper.toggle(obj, layer, True)
    assert helper.signature(obj) == written["sealed"]
    if shape:
        key = obj.data.shape_keys.key_blocks[shape]
        key.value = 0.
        helper.toggle(obj, layer, False)
        assert helper.signature(obj)["state_sha256"] == written["geometry_key_disabled_states"][0]
        helper.toggle(obj, layer, True)
        assert helper.signature(obj)["state_sha256"] == written["geometry_key_disabled_states"][1]
        key.value = 1.
        assert helper.signature(obj) == written["sealed"]
    put(folder / "READ_RESULT.json", {"opened": "draft.blend", "viewport_toggle_roundtrip_exact": True,
        "independent_geometry_toggle_roundtrip_exact": bool(shape), "actual_reopen_signature": helper.signature(obj)})


mode, request = sys.argv[sys.argv.index("--") + 1:]
job = json.loads(Path(request).read_bytes())
module = load_helper(job["source"])
subject = bpy.context.scene.objects[job["object"]]
output = Path(job["output"])
if mode == "write":
    output.mkdir(exist_ok=False)
    writer(job, module, subject, job["shape"], output)
else:
    reader(job, module, subject, job["shape"], output)
