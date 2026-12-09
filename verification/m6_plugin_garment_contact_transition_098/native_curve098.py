"""Test native driver roundtrip at neighboring float32 scene times."""

import importlib.util
import json
import os
from pathlib import Path
import sys

import bpy


ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"human_eye_plugin/posed_garment_repair_{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


conditioned = load("conditioned")
transition = load("transition")
base = transition.tick(20.25)
nodes = [(20., 0.), (transition.frame_at(base), 0.), (transition.frame_at(base + 1), .125),
         (transition.frame_at(base + 2), .375), (20.5, .5), (20.75, 0.), (21., 0.)]
scale = transition.curve_scale(nodes)


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    data = bpy.data.meshes.new("Adjacent")
    data.from_pydata([(0., 0., 0.), (1., 0., 0.), (0., 1., 0.)], [], [(0, 1, 2)])
    subject = bpy.data.objects.new("Adjacent", data)
    bpy.context.scene.collection.objects.link(subject)
    subject.shape_key_add(name="Basis")
    key = subject.shape_key_add(name="Adjacent Trial", from_mix=False)
    key.data[0].co.z = 1.
    curve = key.driver_add("value")
    conditioned.author_curve(curve, nodes, scale=scale)
    return subject


def read(subject):
    keys = subject.data.shape_keys
    curve, = keys.animation_data.drivers
    data = conditioned.verify_curve(curve, nodes, scale=scale)
    checks = []
    scene = bpy.context.scene
    for frame in sorted({19., 22., *(row[0] for row in nodes), *(transition.frame_at(base + i) for i in (-2, -1, 3, 4))}):
        integer = int(frame)
        scene.frame_set(integer, subframe=frame - integer)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        actual = [float(row.co.z) for row in subject.evaluated_get(graph).data.vertices]
        weight = keys.key_blocks["Adjacent Trial"].value
        expected = conditioned.weight_at(nodes, frame)
        assert scene.frame_current_final == frame and abs(weight - expected) < 1e-7 and actual == [weight, 0., 0.]
        checks.append({"frame": frame, "weight": weight, "actual_z": actual})
    return {"driver": data, "poses": checks}


def main():
    op, output = sys.argv[sys.argv.index("--") + 1:]
    folder = Path(output).resolve(strict=True)
    blend = folder / "ADJACENT.blend"
    if op == "write":
        assert not blend.exists()
        data = read(setup())
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend), check_existing=False) == {"FINISHED"}
    else:
        assert op == "reopen" and Path(bpy.data.filepath).resolve(strict=True) == blend
        data = read(bpy.data.objects["Adjacent"])
        old = json.loads((folder / "write.json").read_bytes())
        assert old["pid"] != os.getpid() and old["data"] == json.loads(json.dumps(data))
    with (folder / f"{op}.json").open("x", encoding="utf8") as stream:
        json.dump({"pid": os.getpid(), "data": data}, stream, allow_nan=False, indent=2)


if __name__ == "__main__":
    main()
