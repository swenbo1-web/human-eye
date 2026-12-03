"""Score independently reopened native geometry against a withheld healthy Face."""
from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from fixture066 import ROOT, PAST, BASE, need, pin, put, read, worker


def world_report(path, completed, obj):
    snapshot, process = worker(path, completed, "capture", object_name=obj)
    return {"arrays": snapshot["native"], "snapshot": snapshot, "process": process}


def open_arrays(reference):
    path = Path(reference["path"])
    need(pin(path) == reference, "Independent coordinates changed")
    with np.load(path, allow_pickle=False) as opened:
        return {key: opened[key] for key in opened.files}


def fraction(values, cut):
    """Exact linear-edge interpolation of a half-plane on the unit triangle."""
    vertices = [(0., 0., values[0]), (1., 0., values[1]), (0., 1., values[2])]
    kept = []
    for start, end in zip(vertices, vertices[1:] + vertices[:1], strict=True):
        crosses = (start[2] >= cut) != (end[2] >= cut)
        if start[2] >= cut:
            kept.append(start[:2])
        if crosses:
            scale = (cut - start[2]) / (end[2] - start[2])
            kept.append(tuple(start[i] + scale * (end[i] - start[i]) for i in (0, 1)))
    if len(kept) < 3:
        return 0.
    return abs(sum(a[0]*b[1] - a[1]*b[0] for a, b in zip(kept, kept[1:] + kept[:1], strict=True)))


def residual_stats(areas, values, threshold):
    if not len(areas) or areas.sum() <= 0:
        return {"surface_area_mm2": 0., "faces": 0, "status": "empty"}
    moment = np.sum(values*values, axis=1) + np.sum(values*np.roll(values, 1, axis=1), axis=1)
    above = np.asarray([fraction(value, threshold) if value.max() > threshold else 0. for value in values])
    below = np.asarray([fraction(-value, threshold) if value.min() < -threshold else 0. for value in values])
    return {"faces": int(len(areas)), "surface_area_mm2": float(areas.sum()),
            "depth_rms_mm": float(np.sqrt((moment @ areas) / (6 * areas.sum()))),
            "worst_abs_depth_mm": float(np.max(np.abs(values))),
            "still_inward_area_mm2": float(below @ areas), "outward_overshoot_area_mm2": float(above @ areas)}


def normals_at(world, triangles):
    points = world[triangles]
    normals = np.cross(points[:, 1]-points[:, 0], points[:, 2]-points[:, 0])
    return normals / np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-18)


def angles(normals):
    a, b = normals[:, 0], normals[:, 1]
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=1), np.einsum("ij,ij->i", a, b)))


def seams(base, current, faces, allowed, moved, front, truth=None):
    rows = np.repeat(np.arange(len(faces)), 3)
    edge_list = np.sort(faces[:, ((0, 1), (1, 2), (2, 0))].reshape(-1, 2), axis=1)
    _, edge_index, counts = np.unique(edge_list, axis=0, return_inverse=True, return_counts=True)
    positions = np.argsort(edge_index, kind="stable")
    heads = np.r_[0, np.cumsum(counts)[:-1]]
    pair_rows = heads[counts == 2]
    pair_pos = positions[pair_rows]
    face_pairs = np.column_stack((rows[pair_pos], rows[positions[pair_rows + 1]]))
    edge_points = edge_list[pair_pos]
    touched = moved[faces].any(axis=1)
    areas = allowed[faces].all(axis=1)
    seam = (touched[face_pairs].any(axis=1)
            & ((areas[face_pairs[:, 0]] != areas[face_pairs[:, 1]])
               | (touched[face_pairs[:, 0]] != touched[face_pairs[:, 1]])
               | (~moved[edge_points]).all(axis=1)))
    face_pairs = face_pairs[seam]
    if not len(face_pairs):
        return {"status": "no_moving_edge_interface", "edges": 0}
    native_before, native_after = (normals_at(w, faces)[face_pairs] for w in (base, current))
    old, changed = angles(native_before), angles(native_after)
    change = changed - old
    result = {"edges": len(old), "before_max_adjacent_dihedral_deg": float(old.max()),
              "after_max_adjacent_dihedral_deg": float(changed.max()),
              "dihedral_delta_abs_p95_deg": float(np.percentile(np.abs(change), 95)),
              "largest_dihedral_increase_deg": float(change.max(initial=0))}
    edges = base[edge_points[seam, 1]] - base[edge_points[seam, 0]]
    across = np.cross(front, edges)
    lengths = np.linalg.norm(across, axis=1)
    across /= np.maximum(lengths[:, None], 1e-18)
    norm0, norm1 = native_before @ front, native_after @ front
    readable = (lengths > 1e-7) & (np.abs(norm0) > .25).all(axis=1) & (np.abs(norm1) > .25).all(axis=1)
    result["cross_edge_slopes_measured"] = int(readable.sum())
    if np.any(readable):
        flank0 = -(native_before[readable] * across[readable, None]).sum(axis=2)/norm0[readable]
        flank1 = -(native_after[readable] * across[readable, None]).sum(axis=2)/norm1[readable]
        result.update(cross_edge_slope_change_rms=float(np.sqrt(np.mean((flank1-flank0)**2))),
                      cross_edge_slope_jump_before_rms=float(np.sqrt(np.mean(np.diff(flank0, axis=1)**2))),
                      cross_edge_slope_jump_after_rms=float(np.sqrt(np.mean(np.diff(flank1, axis=1)**2))))
    if truth is not None:
        known = angles(normals_at(truth, faces)[face_pairs])
        result.update(seam_healthy_dihedral_rms_before_deg=float(np.sqrt(np.mean((old-known)**2))),
                      seam_healthy_dihedral_rms_after_deg=float(np.sqrt(np.mean((changed-known)**2))))
    return result


def face_score(first, final, healthy, reg, geometry, limit):
    triangles = first["faces"]
    need(np.array_equal(triangles, final["faces"]) and np.array_equal(triangles, healthy["faces"])
         and np.array_equal(first["loops"], final["loops"]) and np.array_equal(first["loops"], healthy["loops"]),
         "No independent common native face correspondence")
    old, now, known = first["world"], final["world"], healthy["world"]
    front = np.asarray(reg["view_direction_outward"])
    units = reg["units_m"] * 1000
    changed = np.any(first["points"] != final["points"], axis=1)
    damage = np.linalg.norm(old-known, axis=1) * units > .001
    eligible = np.isin(np.arange(len(old)), reg["transition_vertices"])
    hard = {key: int(changed[vertices].sum()) for key, vertices in reg["hard_regions"].items()}
    frozen = old-np.asarray(geometry["target"]["center_world"])
    axes = np.array([geometry["target"]["outer_axis"], geometry["target"]["down_axis"]])
    radius = np.array([geometry["target"]["width_mm"], geometry["target"]["height_mm"]]) * .5
    xy = frozen @ axes.T * units / radius
    patch = np.linalg.norm(xy, axis=1) <= 1.
    anchor_excluded = ~np.isin(np.arange(len(old)), reg["source_vertices"])
    areas = .5 * units*units * np.linalg.norm(np.cross(known[triangles[:, 1]]-known[triangles[:, 0]],
                                                        known[triangles[:, 2]]-known[triangles[:, 0]]), axis=1)
    before_error, after_error = (old-known) @ front * units, (now-known) @ front * units
    split = {"all_damage_incident_unmarked": damage[triangles].any(axis=1) & anchor_excluded[triangles].all(axis=1),
             "fixed_local_polygon_every_corner_unmarked": patch[triangles].all(axis=1) & anchor_excluded[triangles].all(axis=1),
             "local_previously_healthy": (patch & ~damage & anchor_excluded)[triangles].all(axis=1)}
    score = {}
    for label, faces in split.items():
        index = triangles[faces]
        q_before, q_after = before_error[index], after_error[index]
        score[label] = {"before": residual_stats(areas[faces], q_before, limit),
                        "after": residual_stats(areas[faces], q_after, limit)}
        if len(index):
            edge = index[np.unravel_index(np.argmax(np.abs(q_after)), q_after.shape)]
            score[label].update(worst_after_vertex=int(edge), worst_after_world=now[edge].tolist(),
                                signed_error_at_worst_mm=float(after_error[edge]))
    gain = np.abs(before_error) - np.abs(after_error)
    displacement = np.linalg.norm(now-old, axis=1) * units
    return {"measured_healthy_truth": True, "threshold_mm": limit, "private_damage_vertices": int(damage.sum()),
            "actual_moved": int(changed.sum()), "actual_previously_healthy_moved": int((changed & ~damage).sum()),
            "healthy_moved_more_than_tolerance": int((~damage & (displacement > limit)).sum()),
            "protected_and_outside": {"hard_exact_changes": hard, "outside_exact_changes": int((changed & ~eligible).sum())},
            "damage_vertices_improved_over_repeat_tolerance": int((damage & (gain > .003)).sum()),
            "damage_vertices_worsened_over_repeat_tolerance": int((damage & (gain < -.003)).sum()),
            "dose_mm_sum": float(displacement.sum()), "step_peak_mm": float(displacement.max()),
            "area_score": score, "seam": seams(old, now, triangles, eligible, changed, front, known)}


def wind_score(first, final, reg):
    need(np.array_equal(first["faces"], final["faces"]) and np.array_equal(first["loops"], final["loops"]),
         "Wind triangles changed")
    old, now = first["world"], final["world"]
    units = reg["units_m"] * 1000
    direction = np.asarray(reg["view_direction_outward"])
    moved = np.any(first["points"] != final["points"], axis=1)
    eligible = np.isin(np.arange(len(old)), reg["transition_vertices"])
    distance = np.linalg.norm(now-old, axis=1) * units
    control = np.asarray(reg["source_vertices"])
    focal = (np.asarray(reg["barycentric"]) @ (now-old)[control]) @ direction * units
    return {"measured_healthy_truth": False, "intended_shape_unknown": True, "actual_moved": int(moved.sum()),
            "outward_center_movement_mm": float(focal), "total_dose_mm": float(distance.sum()),
            "peak_dose_mm": float(distance.max()),
            "protected_and_outside": {"hard_exact_changes": {key: int(moved[v].sum()) for key, v in reg["hard_regions"].items()},
                                      "outside_exact_changes": int((moved & ~eligible).sum())},
            "seam": seams(old, now, first["faces"], eligible, moved, direction)}


def compare(output, manifest, settings_file, results):
    at = perf_counter_ns()
    manifest, settings = read(manifest), read(settings_file)
    output.mkdir(parents=True, exist_ok=False)
    sources = {}
    face_name = "Subject"
    private_healthy = world_report(output / "private_healthy", PAST / "fixture_face/normal/input.blend", face_name)
    truth = open_arrays(private_healthy["arrays"])
    rows = []
    for result_file in results:
        result = read(result_file)
        case = result["case"]
        lane = manifest["lanes"][case]
        reg = read(Path(lane["registration"]["path"]))
        if case not in sources:
            sources[case] = world_report(output / ("before_" + case), lane["asset"]["path"], reg["object_name"])
        base = open_arrays(sources[case]["arrays"])
        row = {"ordinary": pin(result_file), "case": case, "variant": result["variant"], "status": result["status"]}
        if result["status"] == "saved_verified":
            final = open_arrays(result["reopen"]["native"]["native"])
            need(np.array_equal(base["points"], final["off_points"]), "Independent before and shape-key-off differ")
            row["score"] = wind_score(base, final, reg) if case == "wind" else face_score(
                base, final, truth, reg, settings["face"], .15)
        elif result["status"] == "safe_refusal":
            row["score"] = wind_score(base, base, reg) if case == "wind" else face_score(
                base, base, truth, reg, settings["face"], .15)
        rows.append(row)
    if "wind" in sources:
        wind = read(Path(manifest["lanes"]["wind"]["registration"]["path"]))
        old_draft = world_report(output / "existing_052", BASE / "ordinary/candidate_001/delivery/lift-bounded-visibility-052.blend",
                                 wind["object_name"])
        base = open_arrays(sources["wind"]["arrays"])
        ref = open_arrays(old_draft["arrays"])
        rows.append({"case": "wind", "variant": "existing_052_presentation_reference", "ordinary": old_draft,
                     "status": "previous_verified_draft", "score": wind_score(base, ref, wind)})
    put(output / "SCORES.json", {"scores": rows, "inputs": sources, "private_truth": private_healthy,
                                "elapsed_ns": perf_counter_ns() - at})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("settings", type=Path)
    cli.add_argument("results", type=Path, nargs="+")
    arguments = cli.parse_args()
    compare(arguments.output, arguments.manifest, arguments.settings, arguments.results)
