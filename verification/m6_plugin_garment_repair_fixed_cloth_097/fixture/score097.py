"""Seal 097 independent acceptance frames before B and record repeated source accuracy."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
import re

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_pose_local_garment_repair_096" / "fixture"))
from score096 import (open_asset, original_structure, digest_array, snapshot, check_parts,
                      contacts_delta, patch_shape, signed_normal_range, set_frame, LAYER, min_distances, EPS_METRES)
from stage096 import pin, save

MID_SHA = "08fd6dabec24c314a235181f6ee2e97a0cb21d736b3de456832e4b464eaed8c4"
OLD_WIRE = Path("D:/HumanEye/runs/M6-PLUGIN-POSE-LOCAL-GARMENT-REPAIR-096/engineering/b_trial_001/midpose/TRIAL_PREVIEW.json")
OLD_WIRE_SHA = "9b0fba5e02e253d1aaa7d42431d66d4abf54db28d9095f7d2efa95865686b950"
WINDOW = (49., 50.)
OUTSIDE = (1., 25., 48., 51., 75., 101.)
NEAR = (49.34375, 49.65625)
MM_PER_M = 1000.


def freeze(path):
    assert pin(OLD_WIRE)["sha256"] == OLD_WIRE_SHA
    wire = json.loads(OLD_WIRE.read_bytes())
    old_times = [row["frame"] for row in wire["value"]["baseline_samples"]]
    assert len(old_times) == len(set(old_times)) == 38
    grid = [49. + tick / 256. for tick in range(257)]
    # Half-step positions belong to the independent replay. Assessing novel execution
    # excludes every value observed in the actual producer receipt, including late refinements.
    half_steps = [49. + tick / 512. for tick in range(1, 512, 2)]
    reserve = [49. + (7 + tick * 124) / 8192. for tick in range(65)]
    assert min(reserve) > WINDOW[0] and max(reserve) < WINDOW[1] and not set(reserve) & set(grid)
    save(path, {"source_sha256": MID_SHA, "old_ordinary_actual_frames": old_times,
                "old_wire": pin(OLD_WIRE), "dense_frames": grid, "interleaved_half_steps": half_steps,
                "additional_interleaved_reserve": reserve, "outside_frames": list(OUTSIDE),
                "near_frames": list(NEAR), "window_closed": list(WINDOW), "created_ns": time.time_ns(),
                "velocity_reference": "Repeat exact same source/dependency state in reverse frame order after a fresh open. At each uniform grid, observed_original maximum over every sleeve vertex plus maximum same-state recomputation velocity error at that same spacing.",
                "unchanged_gate": "Every originally strictly positive-gap registered sample remains bit-identical. Protected root/cuff/arm/other vertices and outside frames remain bit-identical.",
                "strict_contact": {"signed_edge_margin_m": 1.e-7, "barycentric_margin": 1.e-5,
                                   "new_contact_policy": "No new strict crossing and no new zero-gap or unresolved sheet contact admitted; candidate and source use same exact axes, finite triangles and raw native source points."},
                "cost_bounds": {"per_point_mm": 4., "aggregate_mm": 8.},
                "limits": "No assertion for unsampled times, real open-sheet depth, unrelated objects or aesthetic result."})


def frame_groups(spec):
    groups = {key: spec[key] for key in ("old_ordinary_actual_frames", "dense_frames",
                                        "interleaved_half_steps", "additional_interleaved_reserve",
                                        "outside_frames", "near_frames")}
    frames = sorted({x for values in groups.values() for x in values})
    return groups, frames


def uniform_indices(frames, intervals):
    requested = {49. + tick / intervals for tick in range(intervals + 1)}
    return [index for index, frame in enumerate(frames) if frame in requested]


def velocities(points, interval_s):
    return np.diff(points, axis=0) / interval_s


def acceleration(velocity, interval_s):
    return np.diff(velocity, axis=0) / interval_s


def extreme(vectors, frames, vertices, quantity):
    lengths = np.linalg.norm(vectors, axis=2)
    i, j = np.unravel_index(int(np.argmax(lengths)), lengths.shape)
    return {quantity: float(lengths[i, j]), "vertex": int(vertices[j]),
            "interval_frames": frames[i:i + 1 + len(frames) - len(vectors)],
            "vector": vectors[i, j].tolist()}


def motion_grid(frames, original, native_repeat, registry, fps, intervals):
    subset = uniform_indices(frames, intervals)
    physical_dt = 1. / (intervals * fps)
    points = np.unique(registry["sleeve_triangles"])
    before = original[np.ix_(subset, points)]
    second = native_repeat[np.ix_(subset, points)]
    dates = [frames[i] for i in subset]
    first_speed, second_speed = [velocities(state, physical_dt) for state in (before, second)]
    measured = extreme(first_speed, dates, points, "m_per_s")
    error = extreme(second_speed - first_speed, dates, points, "m_per_s")
    prior_acc = extreme(acceleration(first_speed, physical_dt), dates, points, "m_per_s2")
    row = {"elapsed_between_samples_s": physical_dt, "sleeve_vertices": len(points),
           "measurements": len(subset), "peak_old_velocity": measured,
           "same_state_recompute_velocity_error": error, "velocity_upper_m_per_s": measured["m_per_s"] + error["m_per_s"],
           "peak_old_acceleration": prior_acc,
           "same_state_recompute_spatial_error": extreme(second - before, dates, points, "m")}
    return row


def baseline(public, oracle_plan, output):
    started = time.perf_counter()
    frozen = json.loads(oracle_plan.read_bytes())
    groups, frames = frame_groups(frozen)
    entry = json.loads(public.read_bytes())["cases"]["midpose"]
    source = Path(entry["blend"]["path"])
    assert pin(source) == entry["blend"] and entry["blend"]["sha256"] == frozen["source_sha256"]
    assert pin(Path(entry["registration"]["path"])) == entry["registration"]
    with np.load(entry["registration"]["path"], allow_pickle=False) as npz:
        registry = {key: npz[key] for key in npz.files}
    scene, actor, rig, _ = open_asset(source, entry, registry)
    before_structure = original_structure(actor, rig)
    output.mkdir()
    cache = output / "NATIVE_BEFORE.npy"
    points = np.lib.format.open_memmap(cache, mode="w+", dtype=np.float64,
                                         shape=(len(frames), len(actor.data.vertices), 3))
    role_photos = {float(k): v for k, v in entry["photos"].items()}
    rows = []
    for i, frame in enumerate(frames):
        actual = snapshot(scene, actor, frame)
        points[i] = actual
        details = check_parts(actual, registry)
        row = {"frame": frame, "memberships": [key for key, values in groups.items() if frame in values],
               "world_sha256": digest_array(actual), **details}
        if frame in role_photos:
            from render095 import pose_hash
            actors = {actor.name: actor.evaluated_get(bpy.context.evaluated_depsgraph_get())}
            signed = pose_hash(entry, actors)
            assert all(value["pose_sha256"] == signed for value in role_photos[frame].values())
            row["photo_pose_sha256"] = signed
        rows.append(row)
    points.flush()
    sky = np.unique(registry["sleeve_triangles"])
    repeat = np.empty((len(frames), len(sky), 3), dtype=np.float64)
    scene, actor, rig, _ = open_asset(source, entry, registry)
    repeat_hash_match = 0
    for i in reversed(range(len(frames))):
        actual = snapshot(scene, actor, frames[i])
        repeat[i] = actual[sky]
        repeat_hash_match += digest_array(actual) == rows[i]["world_sha256"]
    assert original_structure(actor, rig) == before_structure and pin(source) == entry["blend"]
    remap = np.searchsorted(sky, registry["sleeve_triangles"])
    speed = {str(n): motion_grid(frames, points[:, sky], repeat,
                                {"sleeve_triangles": remap}, entry["fps"], n) for n in (256, 512)}
    for values in speed.values():
        for field in ("peak_old_velocity", "same_state_recompute_velocity_error",
                      "peak_old_acceleration", "same_state_recompute_spatial_error"):
            values[field]["vertex"] = int(sky[values[field]["vertex"]])
    totals = {label: {"sampled": len(values), "strict_crossing": sum(
        bool(r["strict_crossing_pairs"]) for r in rows if label in r["memberships"])}
        for label, values in groups.items()}
    save(output / "BASELINE.json", {"source": entry["blend"], "baseline_archive": pin(cache),
                                     "plan": pin(oracle_plan), "source_native_structure": before_structure,
                                     "totals": totals, "motion": speed, "round_trip_exact_frame_hash": repeat_hash_match,
                                     "fps": entry["fps"], "results": rows, "pid": os.getpid(),
                                     "elapsed_s": time.perf_counter() - started})


def read_runtime_frames(path):
    """Use only timings exposed by the frozen ordinary run, never imply extra holdouts."""
    data = json.loads(path.read_bytes())
    hits = set()

    def walk(value):
        if isinstance(value, dict):
            f = value.get("frame")
            if isinstance(f, (float, int)) and WINDOW[0] <= f <= WINDOW[1]:
                hits.add(float(f))
            if isinstance(value.get("origin_frame"), (float, int)) and value.get("driver_scale"):
                for x, _weight in value.get("points", []):
                    hits.add(value["origin_frame"] + x / value["driver_scale"])
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(data)
    assert hits
    return hits


def interpolation_at(knots, frame):
    from bisect import bisect_left
    i = bisect_left(knots, (frame, -1.))
    if i < len(knots) and knots[i][0] == frame:
        return knots[i][1]
    if not i or i == len(knots):
        return 0.
    lo, a = knots[i - 1]
    hi, b = knots[i]
    return a + (b - a) * (frame - lo) / (hi - lo)


def read_driver(actor, layer):
    animation = actor.data.shape_keys.animation_data
    path = layer.path_from_id("value")
    curves = [curve for curve in animation.drivers if curve.data_path == path]
    assert len(curves) == 1
    curve, = curves
    expr = re.fullmatch(r"[(]frame - ([0-9.]+)[)] [*] ([1-9][0-9]*)", curve.driver.expression)
    assert expr and not curve.modifiers and curve.extrapolation == "CONSTANT"
    assert all(p.interpolation == "LINEAR" for p in curve.keyframe_points)
    origin, scale = float(expr.group(1)), int(expr.group(2))
    knots = [(origin + float(point.co.x) / scale, float(point.co.y)) for point in curve.keyframe_points]
    assert len(knots) >= 2 and knots == sorted(set(knots)) and knots[0][1] == knots[-1][1] == 0.
    assert len(knots) == len({frame for frame, _ in knots}) and all(0 <= value <= 1. for _, value in knots)
    return curve.driver.expression, knots


def cold_score(manifest, oracle_plan, baseline_dir, final_file, ordinary_wire, output):
    started = time.perf_counter()
    frozen = json.loads(oracle_plan.read_bytes())
    groups, frames = frame_groups(frozen)
    ordinary_seen = read_runtime_frames(ordinary_wire)
    windows = {"interleaved_half_steps", "additional_interleaved_reserve"}
    novel_frames = {t for label in windows for t in groups[label]} - ordinary_seen
    source = json.loads(manifest.read_bytes())["cases"]["midpose"]
    comparison = json.loads((baseline_dir / "BASELINE.json").read_bytes())
    assert comparison["source"] == source["blend"] and pin(oracle_plan) == comparison["plan"]
    baseline_pin = comparison["baseline_archive"]
    assert pin(Path(baseline_pin["path"])) == baseline_pin
    original = np.load(baseline_pin["path"], mmap_mode="r", allow_pickle=False)
    assert frames == [r["frame"] for r in comparison["results"]]
    with np.load(source["registration"]["path"], allow_pickle=False) as npz:
        registry = {key: npz[key] for key in npz.files}
    scope = json.loads(Path(source["edit_scope"]["path"]).read_bytes())
    assert pin(Path(source["edit_scope"]["path"])) == source["edit_scope"]
    output.mkdir()
    stored = pin(final_file)
    scene, actor, rig, triangles = open_asset(final_file, source, registry)
    keys = actor.data.shape_keys
    layer = keys.key_blocks.get(LAYER) if keys else None
    if not layer or layer.mute:
        save(output / "COLD_READBACK.json", {"status": "original_selected_layer_missing_or_inactive",
                                            "actual_saved_file": stored, "pid": os.getpid()})
        return
    driver, knots = read_driver(actor, layer)
    if layer.relative_key != keys.reference_key:
        raise ValueError("The enabled correction is not on the actual original Basis")
    landed = original_structure(actor, rig, layer.name)
    preserved = {k: landed[k] == value for k, value in comparison["source_native_structure"].items()}
    local_export = np.empty((len(layer.data), 3), dtype="<f4")
    local_basis = np.empty_like(local_export)
    layer.data.foreach_get("co", local_export.ravel())
    layer.relative_key.data.foreach_get("co", local_basis.ravel())
    persisted_indices = np.flatnonzero(np.any(local_export != local_basis, axis=1)).tolist()
    allowed = set(scope["sleeve_interior_vertices"])
    sleeve = np.unique(registry["sleeve_triangles"])
    arm = set(np.unique(registry["arm_triangles"]))
    rows, guards = [], {"remaining_crossing": [], "new_skin_arm_contact": [],
                        "changed_clear_or_protected_pose": [], "scope_or_displacement": [],
                        "new_nonincident_mesh_contact": [], "missing_weight_or_wrong_pose": [],
                        "source_face_flipped_or_flattened": [], "cold_toggle_different": []}
    active_sha = []
    selected_sleeve = np.empty((len(frames), len(sleeve), 3), dtype=np.float64)
    for i, frame in enumerate(frames):
        actual = snapshot(scene, actor, frame)
        active_sha.append(digest_array(actual))
        selected_sleeve[i] = actual[sleeve]
        expected_w, actual_w = interpolation_at(knots, frame), float(layer.value)
        baseline_fact = comparison["results"][i]
        initial = original[i]
        assert digest_array(initial) == baseline_fact["world_sha256"]
        delta = actual - initial
        changed = np.flatnonzero(np.any(delta != 0., axis=1))
        receiving = check_parts(actual, registry) if len(changed) else baseline_fact
        origin_pairs = baseline_fact["strict_crossing_pairs"]
        new_pairs = receiving["strict_crossing_pairs"]
        new_touch_unknown = (receiving["classification"] == "near_zero_touch_or_ambiguous"
                             and baseline_fact["classification"] != "near_zero_touch_or_ambiguous")
        incident = np.flatnonzero(np.isin(triangles, changed).any(axis=1)) if len(changed) else []
        fold = patch_shape(initial, actual, triangles, incident) if len(incident) else None
        if fold is not None:
            fold["edges_without_exactly_two_incident_faces"] = [
                [int(v) for v in edge] for edge in fold["edges_without_exactly_two_incident_faces"]]
        extra = contacts_delta(initial, actual, triangles, incident) if len(incident) else None
        positive_before = baseline_fact["gap_mm"] >= EPS_METRES * MM_PER_M and not origin_pairs
        protected = bool(set(changed) - allowed or arm & set(changed))
        mags_mm = np.linalg.norm(delta[changed], axis=1) * MM_PER_M
        total = float(sum(mags_mm))
        peak = float(max(mags_mm)) if len(changed) else 0.
        violation = [condition for condition, present in (
            ("remaining_crossing", bool(new_pairs)),
            ("new_skin_arm_contact", new_touch_unknown),
            ("changed_clear_or_protected_pose", bool(len(changed) and (positive_before or frame in NEAR or frame in OUTSIDE))),
            ("scope_or_displacement", protected or peak > scope["per_point_mm"] or total > scope["sum_mm"]),
            ("new_nonincident_mesh_contact", bool(extra and extra["added_pairs"])),
            ("missing_weight_or_wrong_pose", abs(actual_w - expected_w) > 1.e-5),
            ("source_face_flipped_or_flattened", bool(fold and (fold["new_degenerate_faces"] or fold["flipped_tangent_faces"]))),
        ) if present]
        for reason in violation:
            guards[reason].append(frame)
        rows.append({"frame": frame, "independent_novel_holdout": frame in novel_frames,
                     "membership": baseline_fact["memberships"], "weight_expected": expected_w, "weight_native": actual_w,
                     "before_gap_mm": baseline_fact["gap_mm"], "after_gap_mm": receiving["gap_mm"],
                     "original_strict_pairs": origin_pairs,
                     "after_strict_pairs": new_pairs, "after_classification": receiving["classification"],
                     "crossing_contacts_changed": extra, "affected_face_shape": fold,
                     "signed_prior_local_normal_excursion_mm": signed_normal_range(initial, triangles, changed, delta),
                     "after_pose_witness_sha256": active_sha[-1],
                     "changed_vertices": [{"id": int(v), "displacement_mm": (delta[v] * MM_PER_M).tolist()}
                                          for v in changed], "peak_displacement_mm": peak, "total_displacement_mm": total,
                     "violations": violation})
    toggle = {}
    for state, expected in (("muted", [x["world_sha256"] for x in comparison["results"]]),
                            ("enabled_again", active_sha)):
        layer.mute = state == "muted"
        keys.update_tag()
        actor.update_tag()
        mismatched = [frame for i, frame in enumerate(frames) if digest_array(snapshot(scene, actor, frame)) != expected[i]]
        guards["cold_toggle_different"].extend(mismatched)
        toggle[state] = {"matched_exact": len(frames) - len(mismatched), "mismatched": mismatched}
    motion = {}
    for n in (256, 512):
        ids = uniform_indices(frames, n)
        clock = 1. / (n * source["fps"])
        current = selected_sleeve[ids]
        original_skin = original[np.ix_(ids, sleeve)]
        current_speed = velocities(current, clock)
        old_speed = velocities(original_skin, clock)
        times = [frames[k] for k in ids]
        previous = comparison["motion"][str(n)]
        peak = extreme(current_speed, times, sleeve, "m_per_s")
        motion[str(n)] = {"original": previous,
                          "trial_peak_velocity": peak,
                          "trial_peak_acceleration": extreme(acceleration(current_speed, clock), times, sleeve, "m_per_s2"),
                          "old_peak_step": extreme(np.diff(original_skin, axis=0) * MM_PER_M, times, sleeve, "mm"),
                          "trial_peak_step": extreme(np.diff(current, axis=0) * MM_PER_M, times, sleeve, "mm"),
                          "largest_velocity_change": extreme(current_speed - old_speed, times, sleeve, "m_per_s"),
                          "largest_acceleration_change": extreme(acceleration(current_speed - old_speed, clock),
                                                                 times, sleeve, "m_per_s2"),
                          "sampled_velocity_gate": peak["m_per_s"] <= previous["velocity_upper_m_per_s"]}
    assert pin(final_file) == stored
    achieved = bool(novel_frames) and set(persisted_indices) <= allowed and persisted_indices and all(preserved.values())
    passed = bool(achieved and not any(guards.values()) and all(x["sampled_velocity_gate"] for x in motion.values()))
    save(output / "COLD_READBACK.json", {"status": "qualified" if passed else "engineering_gate_failed",
                                       "ordinary_save": stored, "ordinary_live_wire": pin(ordinary_wire),
                                       "source": source["blend"], "plan": pin(oracle_plan),
                                       "frame_count": len(frames), "producer_seen_poses": len(ordinary_seen),
                                       "independent_novel_holdout_sample_count": len(novel_frames),
                                       "old_structure_equal": preserved, "persisted_shape_key_deltas": persisted_indices,
                                       "driver_expression": driver, "actual_native_knots": knots, "toggle": toggle,
                                       "violations": guards, "motion_by_divisions": motion,
                                       "source_frame_receipts": rows, "pid": os.getpid(),
                                       "elapsed_s": time.perf_counter() - started})

def main():
    mode, *files = sys.argv[sys.argv.index("--") + 1:]
    paths = [Path(value).resolve() for value in files]
    if mode == "freeze":
        freeze(*paths)
    elif mode == "baseline":
        baseline(*paths)
    else:
        cold_score(*paths)


if __name__ == "__main__":
    main()
