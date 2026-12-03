"""Reopen the sealed mesh; audit the unchanged 065 sampling rules against held-back truth."""

import json
import sys
import time
from collections import Counter
from pathlib import Path
from types import ModuleType

import bpy
import numpy as np


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run():
    inputs = sys.argv[sys.argv.index("--") + 1:]
    runs, case, output = Path(inputs[0]), inputs[1], Path(inputs[2])
    root = runs / "M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065"
    slot = root / "ordinary/diagnosis_002" / case / "B"
    plan = read(slot / "PLAN.json")
    original = read(slot / "ACTUAL_DIAGNOSIS.json")["body"]
    options = plan["case"]["settings"]
    source = root / "candidate_B_003/src/human_eye_plugin/regional_face065.py"
    solver = ModuleType("frozen_face_065")
    exec(compile(source.read_bytes(), str(source), "exec"), solver.__dict__)
    active = bpy.context.active_object
    if active is not None and active.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    subject = bpy.context.scene.objects[plan["case"]["object_name"]]
    matrix, size, crop = solver.validate(options)
    spec = {"case": plan["case"], "deadline_ns": time.perf_counter_ns() + 120_000_000_000}
    scale = bpy.context.scene.unit_settings.scale_length
    data = solver.sample_blender(spec, subject, options, matrix, size, crop, scale)
    actual, coverage, _ = solver.rank(spec, subject, options, data, matrix)
    assert coverage == original["ranking_coverage"]
    assert [a["source"]["native_triangle"] for a in actual] == [
        a["source"]["native_triangle"] for a in original["candidates"]]
    for a, b in zip(actual, original["candidates"]):
        assert np.linalg.norm(np.array(a["world_xyz"]) - b["world_xyz"]) < 1e-6

    # Only after reproducing the ranking, find which of its actual seed samples lie on the target.
    if case == "fengchi_v21_face":
        grid = read(runs / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/BASE_POINTS.json")
        world = np.array([p["front"]["world"] for row in grid["target"] for p in row
                          if p["status"] == "measured" and p["front"]["owner"] == "subject"])
        projected = size / 2 + ((world - matrix[:3, 3]) @ matrix[:3, :2]
                                 * [1, -1] * max(size) / options["orthographic_scale"])

        def on_target(row, col):
            position = [data["x"][col], data["y"][row]]
            distance = np.linalg.norm(projected - position, axis=1).min()
            return distance * options["orthographic_scale"] * scale * 1000 / max(size) <= 0.5

        truth_definition = "within_0.5_mm_of_archived_286_points_in_frontal_projection"
    else:
        fixture = runs / "M6-PLUGIN-DENT-REPAIR-022/fixture_face/private_scoring"
        with np.load(fixture / "PRIVATE_NATIVE_TARGETS.npz") as truth:
            displacement = truth["ideal_world_displacement"]
        with np.load(fixture / "before_damaged/GEOMETRY.npz") as archive:
            faces = archive["faces"]
        related = np.any(np.linalg.norm(displacement[faces], axis=-1) > .000003, axis=-1)

        def on_target(row, col):
            polygon = int(data["polys"][row, col])
            if polygon < 0 or not related[polygon]:
                return False
            loc = solver.native_locator(data, subject, row, col)
            if loc["status"] != "verified":
                return False
            vertices = list(data["mesh"].loop_triangles[loc["native_triangle"]].vertices)
            assert vertices == list(faces[polygon])
            delta = np.asarray(loc["barycentric"]) @ displacement[vertices]
            return np.linalg.norm(delta) * 1000 > .003

        truth_definition = "actually_first_hit_skin_with_true_barycentric_displacement_over_0.003_mm"
    increment = max(1, round(solver.SEED_SPACING_MM / data["pitch_mm"]))
    protected = data["mask"] != ""
    annuli = solver.rings(data["pitch_mm"])
    codes = Counter()
    records = []
    for row in range(0, data["depth"].shape[0], increment):
        for col in range(0, data["depth"].shape[1], increment):
            if not on_target(row, col):
                continue
            fits = []
            if protected[row, col]:
                stage = "inside_anatomical_rectangle"
            elif not np.isfinite(data["depth"][row, col]):
                stage = "center_unverified"
            else:
                fits = [solver.fit(data["depth"], data["components"], protected, row, col, a) for a in annuli]
                valid = [f for f in fits if f["status"] == "estimated_from_current_only"]
                signal = [f for f in valid if f["center_inward_mm"] >= max(
                    solver.MIN_SIGNAL_MM, 2 * f["residual_mad_mm"])]
                if len(valid) < 2:
                    stage = "fewer_than_two_valid_rings"
                elif len(signal) < 2:
                    stage = "fewer_than_two_inward_rings"
                else:
                    stage = "passed_first_scoring_stage"
            codes[stage] += 1
            records.append({"xy": [float(data["x"][col]), float(data["y"][row])],
                            "stage": stage, "rings": fits})
    output.write_text(json.dumps({"case": case, "reproduced_native_candidates": len(actual),
                                  "ranking_coverage": coverage, "actual_seed_pitch_mm": increment * data["pitch_mm"],
                                  "scoring_definition": truth_definition, "target_seed_counts": dict(codes),
                                  "target_seeds": records}, indent=2, allow_nan=False), encoding="utf8", newline="\n")


run()
