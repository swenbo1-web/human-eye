"""Audit the actual candidate's captured displacement in a separate native replay."""
from pathlib import Path
import json
import os
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from score097 import (cold_score, interpolation_at, open_asset, set_frame, LAYER)
from stage096 import pin, save


def author_native_control(source, entry, registry, offsets, knots, target):
    scene, actor, _, _ = open_asset(source, entry, registry)
    blocks = actor.data.shape_keys
    basis = blocks.reference_key
    layer = actor.shape_key_add(name=LAYER, from_mix=False)
    layer.relative_key = basis
    for v, delta in offsets.items():
        layer.data[v].co = [a + b for a, b in zip(basis.data[v].co, delta, strict=True)]
    curve = layer.driver_add("value")
    origin = knots[0][0]
    resolution = 1024
    curve.driver.expression = f"(frame - {origin!r}) * {resolution}"
    curve.keyframe_points.clear()
    for modifier in list(curve.modifiers):
        curve.modifiers.remove(modifier)
    curve.extrapolation = "CONSTANT"
    for f, w in knots:
        point = curve.keyframe_points.insert((float(f)-origin) * resolution, w, options={"FAST"})
        point.interpolation = "LINEAR"
    curve.update()
    assert len(curve.keyframe_points) == len(knots)
    set_frame(scene, entry["initial_frame"])
    assert not target.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True) == {"FINISHED"}


def main(manifest, oracle, baseline, ordinary_wire, output):
    initial = time.perf_counter()
    wire = json.loads(ordinary_wire.read_bytes())["value"]
    if (not wire.get("layer_created_temporarily") or wire.get("proposal", {}).get("status") != "ready"
            or not wire.get("conditioned_knots")):
        raise ValueError("No actual written candidate layer and marked 097 dose to reconstruct")
    source = json.loads(manifest.read_bytes())["cases"]["midpose"]
    original = Path(source["blend"]["path"])
    assert pin(original) == source["blend"]
    with np.load(source["registration"]["path"], allow_pickle=False) as npz:
        registry = {key: npz[key] for key in npz.files}
    dose = {int(k): v for k, v in wire["proposal"]["displacements"].items()}
    actual = [tuple(knot) for knot in wire["conditioned_knots"]]
    peak = max(w for _, w in actual)
    # The legacy platform times come only from the same actual ordinary wire.
    plateau = [(t, w * peak) for t, w in wire["temporal_support"]["knots"]]
    assert plateau[0][1] == plateau[-1][1] == 0.
    output.mkdir(exist_ok=True)
    receipts = {}
    for name, knots in [("captured_profile_replay", actual), ("same_peak_legacy_plateau", plateau)]:
        at = time.perf_counter()
        control = output / (name + ".blend")
        prior_path = output / name / "COLD_READBACK.json"
        if prior_path.is_file():
            prior = json.loads(prior_path.read_bytes())
            assert prior["ordinary_save"] == pin(control) and prior["ordinary_live_wire"] == pin(ordinary_wire)
        else:
            author_native_control(original, source, registry, dose, knots, control)
            cold_score(manifest, oracle, baseline, control, ordinary_wire, output / name)
        receipts[name] = {"independent_program_created_file": pin(control), "cold": pin(output / name / "COLD_READBACK.json"),
                          "weight_at_midpoint": interpolation_at(knots, 49.5), "elapsed_s": time.perf_counter() - at}
    assert pin(original) == source["blend"]
    save(output / "INDEPENDENT_ONLY.json",
         {"basis": "No file is authored, selected, retained or delivered by the ordinary runner in this replay; actual ordinary measures unchanged.",
          "original": source["blend"], "ordinary_untouched_wire": pin(ordinary_wire),
          "same_proposal_deltas": True, "shared_peak_weight": peak, "replays": receipts,
          "pid": os.getpid(), "elapsed_s": time.perf_counter() - initial})


if __name__ == "__main__":
    main(*[Path(x).resolve() for x in sys.argv[sys.argv.index("--") + 1:]])
