"""Score 098 actual native trials with a separately frozen source and time grid."""
from pathlib import Path
import json
import os
import re
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from boundary098 import (at, exhaustive_finite, certify_crossing, open_asset, pin, save,
                         check_parts, digest_array)
from score097 import (read_runtime_frames, interpolation_at, read_driver, motion_grid, acceleration,
                      velocities, patch_shape, contacts_delta, signed_normal_range, original_structure, LAYER)


def coordinates(scene, actor, time_frame):
    local, matrix = at(scene, actor, time_frame)
    return local, matrix, local @ matrix[:3, :3].T + matrix[:3, 3]


def registry(entry):
    assert pin(Path(entry["registration"]["path"])) == entry["registration"]
    assert pin(Path(entry["blend"]["path"])) == entry["blend"]
    with np.load(entry["registration"]["path"], allow_pickle=False) as npz:
        return {name: npz[name] for name in npz.files}


def nearby_finite(points, world, reg, exact_proof):
    strict, n = exhaustive_finite(points, reg)
    ambiguous = []
    certificate = []
    if strict and exact_proof:
        memo = {}
        for pair in strict:
            row = certify_crossing(points, pair, memo)
            if row["full_finite_edge_certified_under_rounding"]:
                certificate.append(pair["triangle_rows"])
            else:
                ambiguous.append(pair["triangle_rows"])
    else:
        certificate = [pair["triangle_rows"] for pair in strict]
    observable_distance = 0. if strict else check_parts(world, reg)["gap_mm"]
    return {"encoded": strict, "cross_count_strict": len(strict), "finite_certified_pair_ids": certificate,
            "finite_uncertified_near_boundary": ambiguous, "gap_mm_if_no_exact_strict_pair": observable_distance,
            "aabb_candidate_pairs": n}


def quantization_radius_m(local, matrix):
    l = local.astype("<f4")
    hi = np.nextafter(l, np.float32(np.inf)).astype(float)
    lo = np.nextafter(l, np.float32(-np.inf)).astype(float)
    half_bin = np.maximum(hi - l, l - lo) * .5
    return np.linalg.norm(half_bin @ np.abs(matrix[:3, :3]).T, axis=1)


def baseline(manifest, translated, frozen_dir, out):
    start = time.perf_counter()
    entry = json.loads(manifest.read_bytes())["cases"]["midpose"]
    shifted = json.loads(translated.read_bytes())["cases"]["shifted"]
    freeze = json.loads((frozen_dir / "FREEZE.json").read_bytes())
    assert entry["blend"] == freeze["original"] and shifted["blend"] == freeze["shifted"]
    reg = registry(entry)
    assert all(np.array_equal(data, registry(shifted)[k]) for k, data in reg.items())
    tr = freeze["sequences"]["source_independent_frames"]
    fr_shift = freeze["sequences"]["shifted_case_all_frames"]
    boundary_stations = {x for v in freeze["sequences"]["native_boundary_windows"].values() for x in v["station_frames"]}
    out.mkdir()
    world_file = out / "NATIVE_BEFORE.npy"
    points = np.lib.format.open_memmap(world_file, mode="w+", dtype=np.float64,
                                         shape=(len(tr), entry["vertex_count"], 3))
    sleeve = np.unique(reg["sleeve_triangles"])
    timing_bounds = np.empty((len(tr), len(sleeve)), np.float64)
    records = []
    scene, actor, rig, _ = open_asset(Path(entry["blend"]["path"]), entry, reg)
    metadata = original_structure(actor, rig)
    for i, frame in enumerate(tr):
        local, mat, world = coordinates(scene, actor, frame)
        points[i] = world
        timing_bounds[i] = quantization_radius_m(local[sleeve], mat)
        finite = nearby_finite(local, world, reg, frame in boundary_stations)
        records.append({"frame": frame, "world_sha256": digest_array(world), "local_sha256": digest_array(local),
                        "scope": "full_binary32_rounding_cell" if frame in boundary_stations else "exact_encoded_coordinates",
                        **finite})
    points.flush()
    with (out / "BASELINE_BOUNDS.npz").open("xb") as stream:
        np.savez(stream, measured_spatial_half_bin_radius_m=timing_bounds, sleeve_vertex_ids=sleeve)
    scene, actor, rig, _ = open_asset(Path(shifted["blend"]["path"]), shifted, reg)
    shifted_meta = original_structure(actor, rig)
    repeat = 0
    for i, frame in reversed(list(enumerate(fr_shift))):
        l, m, w = coordinates(scene, actor, frame)
        assert digest_array(l) == records[i]["local_sha256"] and digest_array(w) == records[i]["world_sha256"]
        assert np.array_equal(timing_bounds[i], quantization_radius_m(l[sleeve], m))
        repeat += 1
    assert pin(Path(entry["blend"]["path"])) == entry["blend"]
    assert pin(Path(shifted["blend"]["path"])) == shifted["blend"]
    save(out / "BASELINE.json", {"freeze": pin(frozen_dir / "FREEZE.json"), "public_source": pin(manifest),
          "public_shifted": pin(translated), "native_sidepoint_bound": pin(out / "BASELINE_BOUNDS.npz"),
          "source_baseline_points": pin(world_file), "source_full_metadata": metadata, "shifted_full_metadata": shifted_meta,
          "original_action_and_translated_action_actual_equal_per_station": repeat,
          "samples_by_native_source": records, "fine_window_pairs_requiring_rounding": sum(
              len(row["finite_uncertified_near_boundary"]) for row in records),
          "elapsed_s": time.perf_counter() - start, "pid": os.getpid()})


def extreme_row(grid, vertices, velocities_now, radius, interval_s):
    nominal = np.linalg.norm(velocities_now, axis=-1)
    x, y = np.unravel_index(int(np.argmax(nominal)), nominal.shape)
    interval_uncertainty = (radius[1:] + radius[:-1]) / np.asarray(interval_s)[:, None]
    uppers = nominal + interval_uncertainty
    lowers = np.maximum(nominal - interval_uncertainty, 0.)
    xu, yu = np.unravel_index(int(np.argmax(uppers)), uppers.shape)
    xl, yl = np.unravel_index(int(np.argmax(lowers)), lowers.shape)
    return {"nominal_peak_m_s": float(nominal[x, y]), "face_point_index": int(vertices[y]),
            "peak_adjacent_frames": grid[x:x+2], "peak_time_s": float(interval_s[x]),
            "max_speed_interval_lower_m_s": float(lowers[xl, yl]),
            "max_speed_interval_upper_m_s": float(uppers[xu, yu]),
            "coordinate_half_cell_speed_max_error_m_s": float(interval_uncertainty.max()),
            "motion_lower_bound_peak_frames": grid[xl:xl+2], "actual_world_velocity_at_nominal_peak": velocities_now[x, y].tolist()}


def motion_at(grid, frames, before, after, before_radius, after_radius, sleeve, fps):
    place = {t: i for i, t in enumerate(frames)}
    positions = [place[t] for t in grid]
    times = np.diff(grid) / fps
    by_case = []
    for p, r in ((before, before_radius), (after, after_radius)):
        v = p[positions]
        step = np.diff(v, axis=0)
        velocity = step / times[:, None, None]
        acceleration = np.diff(velocity, axis=0) / (.5 * (times[1:] + times[:-1]))[:, None, None]
        magnitudes = np.linalg.norm(acceleration, axis=2)
        x,y = np.unravel_index(int(np.argmax(magnitudes)), magnitudes.shape)
        movement = np.linalg.norm(step, axis=2)
        i,j = np.unravel_index(int(np.argmax(movement)), movement.shape)
        facts = extreme_row(grid, sleeve, velocity, r[positions], times)
        facts.update({"peak_measured_acceleration_m_s2": float(magnitudes[x,y]),
                      "peak_accel_frames": grid[x:x+3], "peak_step_mm": float(movement[i,j] * 1000),
                      "peak_step_frames": grid[i:i+2], "measured_difference_intervals": len(times)})
        by_case.append(facts)
    a,b = by_case
    return {"source":a, "trial": b,
            "speed_increase_beyond_coordinate_error_bound": bool(
                b["max_speed_interval_lower_m_s"] > a["max_speed_interval_upper_m_s"]),
            "nominal_peak_speed_change_m_s": b["nominal_peak_m_s"] - a["nominal_peak_m_s"],
            "exact_time_proof": "Each requested dyadic pose equaled Blender frame_current_final. Difference times are these exactly observed ticks divided by configured FPS."}


def ordinary_frames(path, shift):
    data = json.loads(path.read_bytes())
    listed = set()

    def inspect(value):
        if isinstance(value, dict):
            t = value.get("frame")
            if isinstance(t, (float, int)) and 49.+shift <= t <= 50.+shift:
                listed.add(float(t))
            if isinstance(value.get("origin_frame"), (float, int)) and value.get("driver_scale"):
                for x, _ in value.get("points", []):
                    listed.add(value["origin_frame"] + x/value["driver_scale"])
            for item in value.values():
                inspect(item)
        elif isinstance(value, list):
            for item in value:
                inspect(item)
    inspect(data)
    assert listed
    return listed

def verify_actual_driver(actor, layer):
    # The source of truth is the frozen ordinary run's saved state, not plugin-side expected numbers.
    return read_driver(actor, layer)


def cold(public, frozen_dir, source_baseline, actual_output, ordinary_wire, out, mode="midpose"):
    begin = time.perf_counter()
    freeze = json.loads((frozen_dir / "FREEZE.json").read_bytes())
    off = freeze["offset"] if mode == "shifted" else 0.
    registration = json.loads(public.read_bytes())["cases"][mode]
    reg = registry(registration)
    raw_source_sha = registration["blend"]["sha256"]
    assert raw_source_sha == freeze["shifted" if off else "original"]["sha256"]
    source = json.loads((source_baseline / "BASELINE.json").read_bytes())
    assert source["freeze"] == pin(frozen_dir / "FREEZE.json")
    all_frames = freeze["sequences"]["source_independent_frames"]
    measurement_frames = [t + off for t in all_frames]
    assert len(source["samples_by_native_source"]) == len(all_frames)
    original_path = Path(source["source_baseline_points"]["path"])
    assert pin(original_path) == source["source_baseline_points"]
    source_xyz = np.load(original_path, mmap_mode="r", allow_pickle=False)
    bp = out
    bp.mkdir()
    with np.load(source["native_sidepoint_bound"]["path"], allow_pickle=False) as bounds:
        sleeve = bounds["sleeve_vertex_ids"]
        old_bin = bounds["measured_spatial_half_bin_radius_m"]
    assert np.array_equal(sleeve, np.unique(reg["sleeve_triangles"]))
    cert_window = {t for w in freeze["sequences"]["native_boundary_windows"].values() for t in w["station_frames"]}
    scope = json.loads(Path(registration["edit_scope"]["path"]).read_bytes())
    assert pin(Path(registration["edit_scope"]["path"])) == registration["edit_scope"]
    allowed = set(scope["sleeve_interior_vertices"])
    known = ordinary_frames(ordinary_wire, off)
    sheet_hash_before = pin(actual_output)
    scene, actor, rig, tris = open_asset(actual_output, registration, reg)
    layer = actor.data.shape_keys.key_blocks.get(LAYER)
    assert layer is not None and not layer.mute
    driver_expr, knots = verify_actual_driver(actor, layer)
    actual_metadata = original_structure(actor, rig, layer.name)
    preserved = actual_metadata == source["shifted_full_metadata" if off else "source_full_metadata"]
    new_sleeve = np.empty((len(all_frames), len(sleeve), 3), np.float64)
    new_bin = np.empty_like(old_bin)
    rows = []
    gates = {"protected_or_exterior_moved": [], "clear_or_ambiguous_moved": [],
             "certified_crossing_left": [], "new_exact_sheet_crossing": [], "dose_or_shape_invalid": [],
             "new_nonadjacent_mesh_crossing": [], "driver_weight_wrong": []}
    for ix, (frame, mapped) in enumerate(zip(all_frames, measurement_frames, strict=True)):
        local, transform, new = coordinates(scene, actor, mapped)
        old = source_xyz[ix]
        previous = source["samples_by_native_source"][ix]
        assert digest_array(old) == previous["world_sha256"] and previous["frame"] == frame
        new_sleeve[ix] = new[sleeve]
        new_bin[ix] = quantization_radius_m(local[sleeve], transform)
        change = new - old
        moved = np.flatnonzero(np.any(change != 0., axis=1))
        lengths = np.linalg.norm(change[moved], axis=1) * 1000
        peak_mm = max(lengths, default=0.)
        after = nearby_finite(local, new, reg, frame in cert_window) if len(moved) else previous
        prev_pairs = {tuple(w["triangle_rows"]) for w in previous["encoded"]}
        curr_pairs = {tuple(w["triangle_rows"]) for w in after["encoded"]}
        old_definite = {tuple(p) for p in previous["finite_certified_pair_ids"]}
        after_definite = {tuple(p) for p in after["finite_certified_pair_ids"]}
        actual_w = float(layer.value)
        chosen_w = interpolation_at(knots, mapped)
        incident = np.flatnonzero(np.isin(tris, moved).any(axis=1)) if len(moved) else []
        contact_delta = contacts_delta(old, new, tris, incident) if len(incident) else None
        fold = patch_shape(old, new, tris, incident) if len(incident) else None
        if fold:
            fold["edges_without_exactly_two_incident_faces"] = [
                [int(v) for v in edge] for edge in fold["edges_without_exactly_two_incident_faces"]]
        flags = []
        for gate, fail in (
            ("protected_or_exterior_moved", bool(set(moved) - allowed or
                len(moved) and (frame in freeze["sequences"]["exterior"] or frame in freeze["sequences"]["registered_near"]))),
            ("clear_or_ambiguous_moved", bool(len(moved) and not old_definite)),
            ("certified_crossing_left", bool(after_definite)),
            ("new_exact_sheet_crossing", bool(curr_pairs - prev_pairs)),
            ("dose_or_shape_invalid", bool(peak_mm > scope["per_point_mm"] or
                sum(lengths) > scope["sum_mm"] or fold and (fold["new_degenerate_faces"] or fold["flipped_tangent_faces"]))),
            ("new_nonadjacent_mesh_crossing", bool(contact_delta and contact_delta["added_pairs"])),
            ("driver_weight_wrong", abs(chosen_w - actual_w) > 1.e-5)):
            if fail:
                gates[gate].append(mapped)
                flags.append(gate)
        rows.append({"frame": mapped, "source_reference_frame": frame, "not_run_by_current_producer": mapped not in known,
                     "actual_trial_native_sha256": digest_array(new),
                     "native_weight": actual_w, "driver_prediction": chosen_w,
                     "prior_pair_ids": sorted(prev_pairs), "after_pair_ids": sorted(curr_pairs),
                     "prior_certified_pairs": sorted(old_definite), "after_certified_pairs": sorted(after_definite),
                     "prior_clearance_mm_if_strictly_positive": previous["gap_mm_if_no_exact_strict_pair"],
                     "new_clearance_mm_if_strictly_positive": after["gap_mm_if_no_exact_strict_pair"],
                     "yes_finite_but_rounding_uncertain_pair_details": after["finite_uncertified_near_boundary"],
                     "changed": [{"source_native_vertex": int(v), "delta_mm": (change[v]*1000).tolist()} for v in moved],
                     "max_mm": float(peak_mm), "total_mm": float(sum(lengths)),
                     "local_signed_mm": signed_normal_range(old, tris, moved, change),
                     "local_surface_shapes": fold, "nonadjacent_native_crossing_comparison": contact_delta,
                     "gates": flags})
    proof_toggle = {}
    for enabled in (False, True):
        layer.mute = not enabled
        actor.data.shape_keys.update_tag()
        actor.update_tag()
        readbacks = [digest_array(coordinates(scene, actor, t)[2]) for t in measurement_frames]
        expected = ([r["actual_trial_native_sha256"] for r in rows] if enabled else
                    [b["world_sha256"] for b in source["samples_by_native_source"]])
        proof_toggle["on_again" if enabled else "off"] = all(a==b for a,b in zip(readbacks,expected,strict=True))
    windows = {"1/256": freeze["sequences"]["source_core_256"], "1/512": freeze["sequences"]["source_core_512"],
               **{name: data["station_frames"] for name, data in freeze["sequences"]["native_boundary_windows"].items()}}
    speed_reports = {name: motion_at([t+off for t in grid], measurement_frames, source_xyz[:,sleeve],
                     new_sleeve, old_bin, new_bin, sleeve, freeze["fps"]) for name, grid in windows.items()}
    speed_fail = [name for name,value in speed_reports.items() if value["speed_increase_beyond_coordinate_error_bound"]]
    exact_residual = [r["frame"] for r in rows if r["after_pair_ids"]]
    qualifies = all(proof_toggle.values()) and not any(gates.values()) and not speed_fail and preserved
    assert pin(actual_output) == sheet_hash_before
    save(bp / "COLD.json", {"outcome": ("full" if not exact_residual else "certified_crossings_only") if qualifies else "no_go",
                "source": registration["blend"], "actual_cold_file": sheet_hash_before,
                "producer_live_wire": pin(ordinary_wire), "independent_tabs": source["freeze"],
                "separate_recovered_source_axes": preserved, "actual_driver": driver_expr, "native_knots": knots,
                "ordinary_seen_sample_frames_count": len(known), "independent_frame_count": len(rows),
                "genuine_new_independent_times_count": sum(row["not_run_by_current_producer"] for row in rows),
                "all_gates": gates,"speed_gates_failed": speed_fail,"source_relative_toggle": proof_toggle,
                "motion": speed_reports, "exact_remaining_after": exact_residual, "native_pose_rows": rows,
                "pid": os.getpid(), "wall_s": time.perf_counter() - begin})

def main():
    method, *argv = sys.argv[sys.argv.index("--") + 1:]
    paths = [Path(p).resolve() for p in argv]
    if method == "baseline":
        baseline(*paths)
    elif method in ("midpose", "shifted"):
        cold(*paths, mode=method)
    else:
        raise ValueError("Unsupported verification method")


if __name__ == "__main__":
    main()
