"""Exercise the product driver authoring on a standalone native mesh and cold reopen."""

import importlib.util
import json
import math
import os
from pathlib import Path
import sys

import bpy


repo = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "conditioned", repo / "human_eye_plugin/posed_garment_repair_conditioned.py")
conditioned = importlib.util.module_from_spec(spec)
spec.loader.exec_module(conditioned)

case = [
    (18., 0.), (18.125, 0.), (18.1259765625, .1), (18.126953125, .2),
    (18.25, 1.), (18.5, .2), (18.501953125, .1), (18.5029296875, 0.), (19., 0.),
]


def collect(obj):
    keys = obj.data.shape_keys
    curve = next(row for row in keys.animation_data.drivers if row.data_path == 'key_blocks["Trial"].value')
    points = conditioned.verify_curve(curve, case)
    scene = bpy.context.scene
    rows = []
    physical = lambda vertex: float(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices[vertex].co.z)
    for frame in sorted({17., 20., *(frame for frame, _ in case),
                         *((a[0] + b[0]) * .5 for a, b in zip(case, case[1:]))}):
        integer = math.floor(frame)
        scene.frame_set(integer, subframe=frame - integer)
        bpy.context.view_layer.update()
        expected = conditioned.weight_at(case, frame)
        value = float(keys.key_blocks["Trial"].value)
        old, moved = physical(1), physical(0)
        assert abs(value - expected) <= 1e-6 and abs(moved - expected) <= 1e-6
        assert old == .125 and physical(2) == 0.
        rows.append({"frame": frame, "value": value, "moved_z": moved, "other_existing_z": old})
    keys.key_blocks["Trial"].mute = True
    scene.frame_set(18, subframe=.25)
    bpy.context.view_layer.update()
    assert physical(0) == 0. and physical(1) == .125
    keys.key_blocks["Trial"].mute = False
    bpy.context.view_layer.update()
    assert physical(0) == 1. and physical(1) == .125
    return {"curve": points, "evaluated": rows, "native_mute_and_restore": True, "pid": os.getpid()}


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mesh = bpy.data.meshes.new("CurveControl")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    obj = bpy.data.objects.new("CurveControl", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.shape_key_add(name="Basis")
    old = obj.shape_key_add(name="Existing")
    old.data[1].co.z = .125
    old.value = 1.
    key = obj.shape_key_add(name="Trial", from_mix=False)
    key.data[0].co.z = 1.
    curve = key.driver_add("value")
    try:
        conditioned.author_curve(curve, case)
    except ValueError:
        print(json.dumps({"expression": curve.driver.expression, "extrapolation": curve.extrapolation,
                          "modifiers": len(curve.modifiers), "points": [list(p.co) for p in curve.keyframe_points],
                          "interpolation": [p.interpolation for p in curve.keyframe_points]}), flush=True)
        raise
    return obj


def main():
    mode, folder = sys.argv[sys.argv.index("--") + 1:]
    root = Path(folder).resolve(strict=True)
    scene_path = root / "CURVE.blend"
    if mode == "write":
        assert not scene_path.exists()
        result = collect(build())
        assert bpy.ops.wm.save_as_mainfile(filepath=str(scene_path), check_existing=False) == {"FINISHED"}
    else:
        assert mode == "reopen" and Path(bpy.data.filepath).resolve(strict=True) == scene_path
        result = collect(bpy.data.objects["CurveControl"])
        previous = json.loads((root / "write.json").read_bytes())
        assert previous["pid"] != result["pid"]
        assert {k: v for k, v in previous.items() if k != "pid"} == json.loads(json.dumps({
            k: v for k, v in result.items() if k != "pid"}))
    with (root / f"{mode}.json").open("x", encoding="utf8") as out:
        json.dump(result, out, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
