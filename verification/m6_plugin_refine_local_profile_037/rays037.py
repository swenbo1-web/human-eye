"""Check certified continuous-cut span witnesses with real Blender scene rays."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native037 import BLENDER, _run_blender, load, receipt, write


def blender_rays(path, destination):
    import bpy
    from mathutils import Vector

    begin = perf_counter_ns()
    plan = load(path)
    source = plan["source"]
    assert receipt(bpy.data.filepath) == source
    case = plan["case"]
    proof = case["registration"]
    subject = bpy.context.scene.objects[proof["object_name"]]
    if subject.mode != "OBJECT":
        bpy.context.view_layer.objects.active = subject
        bpy.ops.object.mode_set(mode="OBJECT")
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    outward = np.asarray(case["outward"])
    observed = []
    for row in plan["queries"]:
        expected = np.asarray(row["world"])
        front = expected + (case["ray_front_coordinate"] - expected @ outward) * outward
        assert 0 < float((front - expected) @ outward) < case["ray_range_world"]
        hit, position, normal, polygon, owner, _ = scene.ray_cast(
            graph, Vector(front), Vector(-outward), distance=case["ray_range_world"])
        error = float(np.linalg.norm(np.asarray(position) - expected)) * proof["units_m"] * 1000 if hit else None
        actual_source = owner.original if hit else None
        observed.append({**row, "ray_origin_world": front.tolist(), "hit": bool(hit),
                         "actual_object": actual_source.name if actual_source else None,
                         "actual_polygon": int(polygon) if hit else None,
                         "delta_position_mm": error, "actual_world": list(position) if hit else None,
                         "agrees": bool(hit and actual_source == subject and polygon in row["native_polygons"]
                                        and error <= case["limits"]["position_uncertainty_mm"])})
    write(destination / "RAYS.json", {"source": source, "pid": os.getpid(),
          "status": "pass" if all(r["agrees"] for r in observed) else "source_ray_disagreed",
          "rays": observed, "native_wall_ns": perf_counter_ns() - begin})


def run(root, analytic, out, *, private):
    config = load(root / "independent_freeze_001/CANDIDATE_INPUTS.json")["cases"]
    truth = load(analytic)
    out.mkdir(exist_ok=False, parents=True)
    results = {}
    families = ("face",) if private else ("wind", "face")
    for case in families:
        cfg = config[case]
        stage_list = ["held_out_healthy"] if private else list(cfg["stages"])
        for stage in stage_list:
            destination = out / (case + "_" + stage)
            destination.mkdir()
            if private:
                source = load(root / "independent_freeze_001/PRIVATE_SCORING_INPUTS.json")["blend"]
            else:
                source = cfg["stages"][stage]["blend"]
            probes = []
            for cut, row in truth["cases"][case]["stages"][stage]["profiles"].items():
                if row["status"] != "measured":
                    continue
                for role, mark in row["landmarks"].items():
                    probes.append({"cut": cut, "role": role, "world": mark["world"],
                                   "native_polygons": mark["native_polygons"]})
                for step, native in enumerate(row["span_witnesses"]):
                    probes.append({"cut": cut, "role": f"foremost_span_midpoint_{step}", "world": native["midpoint_world"],
                                   "native_polygons": [native["native_polygon"]]})
            job = {"source": source, "case": cfg, "queries": probes}
            closed = _run_blender(BLENDER, job, destination, 35, worker=__file__, required_result="RAYS.json")
            result = load(destination / "RAYS.json")
            failures = [row for row in result["rays"] if not row["agrees"]]
            results[destination.name] = {**closed, "rays": len(probes), "failed_rays": len(failures),
                "max_position_disagreement_mm": max((r["delta_position_mm"] or 0 for r in result["rays"]), default=0)}
    ok = not any(row["failed_rays"] for row in results.values())
    write(out / "RESULT.json", {"status": "pass" if ok else "a_native_scene_ray_disagreed",
          "private_scoring_only": private, "cases": results})


if __name__ == "__main__":
    if "--" in sys.argv:
        job, output = map(Path, sys.argv[sys.argv.index("--") + 1:])
        blender_rays(job, output)
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("root", type=Path)
        parser.add_argument("analytic", type=Path)
        parser.add_argument("output", type=Path)
        parser.add_argument("--private", action="store_true")
        arguments = parser.parse_args()
        run(arguments.root, arguments.analytic, arguments.output, private=arguments.private)
