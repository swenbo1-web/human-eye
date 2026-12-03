"""Prove the ordinary bilateral read fails closed behind an actual foreground."""
from __future__ import annotations

import argparse
from pathlib import Path

import run049 as run
from registration048 import map_pixel, xyz_to_pixel


def native_script(proof, registration, side, outcome):
    camera = proof["camera"]
    center = xyz_to_pixel(registration["point_world"], camera)
    pairs = {eye: [row[point]["pixel"] for point in ("nasal", "temporal")]
             for eye, row in proof["anchors"].items()}
    reflected = map_pixel(pairs["target"], pairs["reference"], center)
    facts = {"camera": camera, "points": {"target": center.tolist(), "reference": reflected.tolist()},
             "name": registration["object_name"], "side": side, "scale_m": registration["units_m"],
             "outcome": str(outcome)}
    return "case = " + repr(facts) + "\n" + '''
import math
import json
import bpy
from mathutils import Vector

scene = bpy.context.scene
camera = case["camera"]
matrix = camera["world_camera"]
right, up, outward, origin = [Vector([matrix[row][column] for row in range(3)]) for column in range(4)]
size = camera["scale"] / camera["resolution"][0]
direction = -outward.normalized()

def ray(pixel):
    origin_pixel = origin + right * (pixel[0] - camera["resolution"][0] / 2) * size
    origin_pixel -= up * (pixel[1] - camera["resolution"][1] / 2) * size
    hit, location, _, polygon, node, _ = scene.ray_cast(
        bpy.context.evaluated_depsgraph_get(), origin_pixel, direction, distance=4 / case["scale_m"])
    return {"origin": list(origin_pixel), "direction": list(direction), "hit": hit,
            "location": list(location) if hit else None, "face": int(polygon) if hit else None,
            "object": node.original.name if hit else None}

before = {eye: ray(pixel) for eye, pixel in case["points"].items()}
assert all(row["object"] == case["name"] for row in before.values())
selected = case["side"]
control = next(eye for eye in before if eye != selected)
separation = 0.003 / case["scale_m"]
radius = 0.00018 / case["scale_m"]
center = Vector(before[selected]["location"]) + outward * separation
points = [center + radius * (right * math.cos(i * math.tau / 12) + up * math.sin(i * math.tau / 12))
          for i in range(12)]
name = "049 QA temporary foreground " + selected
assert name not in scene.objects
mesh = bpy.data.meshes.new(name)
mesh.from_pydata(points, [], [list(range(len(points)))])
mesh.update()
obj = bpy.data.objects.new(name, mesh)
scene.collection.objects.link(obj)
bpy.context.view_layer.update()
after = {eye: ray(pixel) for eye, pixel in case["points"].items()}
assert after[selected]["object"] == name
assert after[control] == before[control]
assert abs((Vector(after[selected]["location"]) - Vector(before[selected]["location"])).length
           * case["scale_m"] - 0.003) < 1e-6
with open(case["outcome"], "x", encoding="utf8") as output:
    json.dump({"status": "pass", "controlled_side": selected, "other_side": control,
               "foregound": name, "world_vertices": [list(p) for p in points],
               "initial": before, "with_foreground": after, "images": 0, "disk_saved": False}, output, indent=2)
print("049_FOREGROUND_VERIFIED")
'''


def execute(leaf, row, registration, endpoints, side, source, dossier):
    original_make_config = run.product.make_config
    witness_path = leaf / "PHYSICAL_WITNESS.json"
    prechanged = {}

    def make_config(folder, owner, new_row, new_source, support):
        # This temporarily adds only the test foreground to an owned copy. The ordinary
        # measurement process has no access to this controller or any expected answer.
        info = {"leaf": leaf, "owner": owner, "registration": registration, "row": row, "session": run.SESSION}
        clean = run.ordinary.snapshot(info, "before_fixture")
        code = native_script(run.read(dossier), registration, side, witness_path)
        result = run.product.BASE.gui_qa(owner, "OCCLUSION_" + side.upper(), code, leaf)
        run.need("049_FOREGROUND_VERIFIED" in result, "Native foreground witness did not verify")
        prechanged.update(clean)
        return original_make_config(folder, owner, new_row, new_source, support)

    def masked_profile(packet, saved_row, stage):
        body, error, timer = packet
        return {"timer": timer, "status": body.get("status"), "is_error": error,
                "reason": body.get("error") or body.get("reason")}

    original_single = run.verify_single
    try:
        run.product.make_config, run.verify_single = make_config, masked_profile
        report = run.execute(leaf, row, registration, endpoints, "base", arm="B", source=source, dossier=dossier)
    finally:
        run.product.make_config, run.verify_single = original_make_config, original_single

    answer = report["business"].get("opposite_eye", {}).get("query", {}).get("body", {})
    compare = answer.get("opposite_eye_comparison", {})
    section = compare.get("section", {})
    covered = section.get(side, {})
    other = section.get("reference" if side == "target" else "target", {})
    compatible = (report["status"] == "readback_complete" and run.read(witness_path)["status"] == "pass"
                  and prechanged["probe"] == report["unchanged_before"]["probe"]
                  and prechanged["delivery_files"] == []
                  and answer.get("status") == compare.get("status") == section.get("status") == "unknown"
                  and covered.get("status") == "unknown" and other.get("status") == "measured"
                  and answer.get("writes") == compare.get("writes") == 0
                  and answer.get("read_only") is True)
    record = {"status": "pass" if compatible else "failed", "controlled_side": side,
              "result": run.pin(leaf / "RESULT.json"), "reason": covered.get("reason"),
              "answer_status": answer.get("status"), "other_side": other.get("status"),
              "witness": run.pin(witness_path) if witness_path.exists() else None,
              "ordinary_wall_ns": report["business"].get("opposite_eye", {}).get("query", {}).get("returned", {}).get("wall_ns"),
              "total_ns": report["total_ns"], "new_models": 0, "product_writes": answer.get("writes"),
              "control_fixture_disk_saved": False}
    run.put(leaf / "FOREGROUND_RESULT.json", record)
    return record


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generation", required=True)
    cli.add_argument("--source-dir", type=Path, required=True)
    cli.add_argument("--commit", required=True)
    cli.add_argument("--dossier", type=Path, required=True)
    options = cli.parse_args()
    source = run.select(options.source_dir, options.commit)
    directory, reg, stages = run.setup_directory(options.generation, "B", source, options.dossier)
    _, row, endpoints = stages["base"]
    cases = {}
    for side in ("target", "reference"):
        leaf = directory / side
        cases[side] = execute(leaf, row, reg, endpoints, side, source, options.dossier)
        if run.read(leaf / "RESULT.json")["status"] == "failed_custody":
            break
    passed = len(cases) == 2 and all(case["status"] == "pass" for case in cases.values())
    run.put(directory / "FOREGROUND_RESULT.json",
            {"status": "pass" if passed else "failed", "cases": cases, "runner": run.pin(Path(__file__))})
    return passed


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
