"""Create optional Human Eye viewing copies and independently test their Blender sliders."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np


RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-KEEP-CENTER-030")
OUT = Path("D:/HumanEye/runs/M6-PLANNING-030-LAST-STROKE-REVIEW")
LAYER = "周边补笔（0 上一稿，1 补后）"


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def coords(items):
    values = np.empty((len(items), 3), np.float32)
    items.foreach_get("co", values.ravel())
    return values


def blender_step(case, stage, out):
    import bpy

    baseline = read(RAW / "intake/ACCEPTED_BASELINES.json")[case]
    original = read(RAW / "intake" / (case + ".json"))["old_original_native"]
    final = read(RAW / "scoring/model_selected_001/READBACK.json")["per_case"][case]
    proof = read(final["new_native"]["proof"]["path"])
    obj = bpy.data.objects[proof["object_name"]]
    arrays = {}
    for name, record in (("source", original), ("accepted", baseline["native"]), ("final", final["new_native"])):
        pin = record["arrays"]
        assert digest(pin["path"]) == pin["sha256"]
        with np.load(pin["path"], allow_pickle=False) as saved:
            arrays[name] = np.ascontiguousarray(saved["local"], dtype=np.float32)
    assert digest(final["delivery"]["path"]) == final["delivery"]["sha256"]
    current = Path(bpy.data.filepath).resolve()
    output = out / (case + "-last-stroke.blend")
    assert current == (Path(final["delivery"]["path"]).resolve() if stage == "make" else output.resolve())
    keys = obj.data.shape_keys
    assert keys.use_relative and keys.animation_data is None
    basis = keys.reference_key
    accepted = keys.key_blocks["Human Eye · Local Lift"]

    def evaluated():
        bpy.context.view_layer.update()
        native = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return coords(native.data.vertices)

    states = {}

    def verify(file_state, wanted):
        value = evaluated()
        assert value.tobytes() == arrays[wanted].tobytes(), (case, file_state, wanted)
        states[file_state] = hashlib.sha256(value.tobytes()).hexdigest()

    assert accepted.relative_key == basis and accepted.value == 1.0 and not accepted.mute
    assert coords(basis.data).tobytes() == arrays["source"].tobytes()
    verify("opened", "final")
    if stage == "make":
        assert len(keys.key_blocks) == 2 and not output.exists()
        accepted.value = 0
        verify("delivered_key_off", "source")
        accepted.value = 1
        verify("delivered_key_on", "final")
        layer = obj.shape_key_add(name=LAYER, from_mix=False)
        layer.relative_key = accepted
        accepted.data.foreach_set("co", arrays["accepted"].ravel())
        layer.data.foreach_set("co", arrays["final"].ravel())
        obj.active_shape_key_index = keys.key_blocks.find(LAYER)
    else:
        assert len(keys.key_blocks) == 3
        layer = keys.key_blocks[LAYER]
    assert layer.relative_key == accepted and coords(accepted.data).tobytes() == arrays["accepted"].tobytes()
    assert coords(layer.data).tobytes() == arrays["final"].tobytes()
    for parent_weight, stroke_weight, target in ((1, 0, "accepted"), (1, 1, "final"), (0, 0, "source"), (1, 1, "final")):
        accepted.value = parent_weight
        layer.value = stroke_weight
        verify(f"weights_{parent_weight}_{stroke_weight}", target)
    if stage == "make":
        bpy.ops.wm.save_as_mainfile(filepath=str(output), copy=True, relative_remap=True, compress=True)
    result = {"case": case, "stage": stage, "pid": os.getpid(), "blender": bpy.app.version_string,
              "file_sha256": digest(output), "model_delivery_sha256": digest(final["delivery"]["path"]),
              "object": obj.name, "vertex_count": len(obj.data.vertices), "tested_evaluated_f32": states,
              "layer": layer.name, "relative_to": layer.relative_key.name}
    (out / f"{case}-{stage}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")


def main(out):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for case in ("face", "richie"):
        native = RAW / "scoring" / (case + "_baseline") / "PROCESS.json"
        blender = read(native)["argv"][0]
        info = read(RAW / "scoring/model_selected_001/READBACK.json")["per_case"][case]
        model = Path(info["delivery"]["path"])
        copy = out / (case + "-last-stroke.blend")
        for stage, file in (("make", model), ("reopen", copy)):
            command = [blender, "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
                       str(file), "--python-exit-code", "43", "--python", str(Path(__file__).resolve()),
                       "--", case, stage, str(out)]
            with (out / f"{case}-{stage}.log").open("wb") as log:
                subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=60)
            results.append(read(out / f"{case}-{stage}.json"))
        assert digest(model) == info["delivery"]["sha256"] and results[-2]["file_sha256"] == digest(copy)
        assert results[-2]["pid"] != results[-1]["pid"]
    return results


if __name__ == "__main__":
    if "--" in sys.argv:
        case, stage, root = sys.argv[sys.argv.index("--") + 1:]
        blender_step(case, stage, Path(root))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("--out", type=Path, default=OUT, help="A new private directory for the comparison files")
        print(json.dumps(main(parser.parse_args().out), ensure_ascii=False, indent=2))
