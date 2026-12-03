"""Independent native proof for the 051 Fengchi center/nasal tradeoff."""
from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import combinations
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_live_opposite_eye_050"))
from audit050 import LOCKED, PRIOR, Wire, capture, pin, read, require, same_fields
from registration048 import Registration

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051")
LIVE050 = ROOT.with_name("M6-PLUGIN-REFINE-LIVE-OPPOSITE-EYE-050") / "ordinary/candidate_001"
LABELS = ("base", "subtle", "light")
ORDINARY_STRENGTHS = ("subtle", "light", "moderate")
TOLERANCE_MM = .008
PARALLEL_DOWN_MM = .5
EDGE_SLOPE_CAP = .55


def put(path, value):
    with path.open("x", encoding="utf-8") as target:
        json.dump(value, target, ensure_ascii=False, indent=2, allow_nan=False)
        target.write("\n")


def archive_states():
    return {stage: capture(LIVE050 / "states" / stage / "before_read") for stage in LABELS}


def ortho_registration():
    return Registration(PRIOR)


def sample_witness(registration, scene, side, center_yz, offset_mm, rays=None):
    if rays is None:
        rays = registration.ray_pair(scene, side)
    point_yz = center_yz + [(1 if side == "target" else -1) * offset_mm / registration.scale, 0]
    point = registration.sample(point_yz, side, rays)
    if point["status"] != "measured":
        return point
    witness = point["front"]
    triangles = scene["subject"]["triangles"]
    return {"status": "measured", "world_mm_outward": witness["depth"] * registration.scale,
            "world": witness["world"], "source_triangle": witness["row"], "source_polygon": witness["polygon"],
            "source_vertices": triangles[witness["row"]].tolist(), "material_slot": witness["material"],
            "barycentric": witness["barycentric"], "angled_triangle": point["angled"]["row"]}


def paired_line(registration, scene, *, below_mm=0., nominal=None):
    endpoints = {}
    for side in ("target", "reference"):
        rays = registration.ray_pair(scene, side)
        center = registration.centers[side].copy()
        center[1] -= below_mm / registration.scale
        hit = sample_witness(registration, scene, side, center, 0, rays)
        if hit["status"] != "measured":
            endpoints[side] = hit
            continue
        original_seed = registration.reg["source_triangle"]
        original_center = registration.centers[side]
        if nominal is not None:
            if hit["source_triangle"] != nominal[side]["center"]["source_triangle"]:
                endpoints[side] = {"status": "unknown", "reason": "fixed_center_source_changed", "actual": hit}
                continue
        try:
            registration.reg["source_triangle"] = hit["source_triangle"]
            registration.centers[side] = center
            proof = registration.exact(scene, side, rays)
        finally:
            registration.reg["source_triangle"] = original_seed
            registration.centers[side] = original_center
        if proof["status"] != "measured":
            endpoints[side] = proof
            continue
        raw = proof["continuous_front"]
        sign = 1 if side == "target" else -1
        curve = sorted([[x*sign, y] for x, y in raw["profile_vs_own_chord_mm"]])
        def landmark(offset, value):
            return {**sample_witness(registration, scene, side, center, offset, rays),
                    "offset_mm": offset, "relative_height_mm": value}
        def raw_point(raw_mark, local_offset):
            row = raw_mark["native_triangles"][0]
            triangles = scene["subject"]["triangles"]
            angle_check = sample_witness(registration, scene, side, center, local_offset, rays)
            angle_error = (float(np.linalg.norm(np.asarray(raw_mark["world"]) - angle_check["world"]) * registration.scale)
                           if angle_check["status"] == "measured" else None)
            return {"status": "measured", "world": raw_mark["world"],
                    "world_mm_outward": raw_mark["world"][0] * registration.scale,
                    "source_triangle": row, "source_polygon": raw_mark["native_polygons"][0],
                    "source_vertices": triangles[row].tolist(), "material_slot": int(scene["subject"]["material_slots"][row]),
                    "barycentric": raw_mark["barycentric"][0], "offset_mm": local_offset,
                    "own_angle_evidence": angle_check, "compared_native_world_error_mm": angle_error}
        endpoints[side] = {"status": "measured", "center_sag_mm": raw["distance_centre_to_own_chord_mm"],
                           "center": {**hit, "offset_mm": 0.},
                           "nose_endpoint": raw_point(raw["landmarks"]["left" if sign > 0 else "right"], -3.5),
                           "temple_endpoint": raw_point(raw["landmarks"]["right" if sign > 0 else "left"], 3.5),
                           "nasal_peak": landmark(*max((xy for xy in curve if xy[0] < 0), key=lambda row: (row[1], row[0]))),
                           "entire_peak": landmark(*max(curve, key=lambda row: (row[1], -abs(row[0])))),
                           "trough": landmark(*min(curve, key=lambda row: (row[1], abs(row[0])))),
                           "profile": curve, "source_faces": raw["native_faces_in_order"], "spans": raw["span_witnesses"]}
    if all(row["status"] == "measured" for row in endpoints.values()):
        endpoints["status"] = "measured"
        endpoints["excess_sag_mm"] = endpoints["target"]["center_sag_mm"] - endpoints["reference"]["center_sag_mm"]
    else:
        endpoints["status"] = "unknown"
    return endpoints


def neighbors(triangles, vertices):
    active = np.isin(triangles, vertices).any(axis=1)
    entries = defaultdict(list)
    for face, (a, b, c) in enumerate(triangles.tolist()):
        for u, v in ((a, b), (b, c), (c, a)):
            entries[(min(u, v), max(u, v))].append((face, u, v))
    pairs, excluded = [], []
    for edge, hits in entries.items():
        if not any(active[row] for row, _, _ in hits):
            continue
        if len(hits) != 2 or hits[0][1:] != hits[1][1:][::-1]:
            excluded.append({"edge": edge, "faces": [row for row, _, _ in hits], "reason": "boundary_or_nonmanifold"})
            continue
        pairs.append((*edge, hits[0][0], hits[1][0]))
    return np.asarray(sorted(pairs)), excluded, np.flatnonzero(active)


def normal_geometry(arrays):
    points = arrays["world"]
    faces = arrays["triangles"]
    vertices = points[faces]
    u, v = vertices[:, 1] - vertices[:, 0], vertices[:, 2] - vertices[:, 0]
    cross = np.cross(u, v)
    area = np.linalg.norm(cross, axis=1)
    # The archived evaluated Blender coordinates are binary32. Use half the
    # outward representable cell width per local coordinate as a perturbation
    # budget, transformed through the fixed object matrix.
    local = arrays["local"]
    step = np.maximum(np.abs(np.nextafter(local, np.float32(np.inf)) - local),
                      np.abs(np.nextafter(local, np.float32(-np.inf)) - local)).astype(np.float64) / 2.
    delta = np.linalg.norm(step @ np.abs(arrays["matrix"][:3, :3].T), axis=1)[faces]
    du, dv = delta[:, 0] + delta[:, 1], delta[:, 0] + delta[:, 2]
    normal_dist = (du * np.linalg.norm(v, axis=1) + dv * np.linalg.norm(u, axis=1) + du * dv)
    ratios = np.divide(normal_dist, area, out=np.full_like(normal_dist, np.inf), where=area > 0)
    angular_bound_deg = np.degrees(np.arcsin(np.clip(ratios, 0, 1)))
    normals = np.divide(cross, area[:, None], out=np.zeros_like(cross), where=area[:, None] > 0)
    return normals, area, angular_bound_deg


def edge_angles(arrays, pairs):
    normals, area, error = normal_geometry(arrays)
    a, b = pairs[:, 2], pairs[:, 3]
    require(np.all((area[a] > 0.) & (area[b] > 0.)), "neighbor angular witness degeneracy")
    p, q = normals[a], normals[b]
    theta = np.degrees(np.arctan2(np.linalg.norm(np.cross(p, q), axis=1), np.sum(p*q, axis=1)))
    return theta, error[a] + error[b]


def angular_freeze(states, pairs):
    baseline, base_error = edge_angles(states["base"][1], pairs)
    observed = {}
    for stage in ("subtle", "light"):
        current, error = edge_angles(states[stage][1], pairs)
        diff = np.abs(current - baseline)
        at = int(diff.argmax())
        observed[stage] = {"maximum_absolute_change_degrees": float(diff[at]), "worst": pairs[at].tolist(),
                           "before_degrees": float(baseline[at]), "after_degrees": float(current[at]),
                           "maximum_float32_cell_error_degrees": float(np.max(base_error + error))}
    ceiling = max(row["maximum_absolute_change_degrees"] for row in observed.values())
    # Comparison between a candidate and the reference ceiling involves both
    # endpoints. Twice the largest endpoint-pair pose bound covers the first
    # independent remeasurement while excluding render-derived normal changes.
    tolerance = 2. * max(row["maximum_float32_cell_error_degrees"] for row in observed.values()) + 1e-6
    return {"static_pair_count": len(pairs), "existing": observed, "reference_limit_degrees": ceiling,
            "geometric_discretization_tolerance_degrees": tolerance, "accept_limit_degrees": ceiling + tolerance,
            "rule": "maximum absolute change from base over native oriented edge neighbors touching the original moving faces"}



def ordinary_range(lines, frozen_peak):
    original, light = (lines[stage] for stage in ("base", "light"))
    center_difference = original["excess_sag_mm"] - light["excess_sag_mm"]
    peak0 = frozen_peak["base"]["relative_height_mm"]
    peak1 = frozen_peak["light"]["relative_height_mm"]
    crest = lines["subtle"]["target"]["nasal_peak"]["relative_height_mm"]
    # Away from visibility changes, uniform +X movement leaves YZ projection
    # and native barycentric weights fixed. Checking the old peak provides a
    # necessary bound on the true maximum, even if its maximizer moves.
    min_t = (center_difference - 2 * TOLERANCE_MM) / center_difference
    max_t = (crest + 2 * TOLERANCE_MM - peak0) / (peak1 - peak0)
    return {"status": "infeasible_uniform_stroke" if min_t > max_t else "unresolved",
            "amount_fraction_of_light_allowed": [0., 1.],
            "center_necessary_fraction_at_least": min_t,
            "nasal_peak_necessary_fraction_at_most": max_t,
            "guard_mm": 2 * TOLERANCE_MM,
            "basis": "same verified visible native support and one common scalar on the same outward field; no optimization or candidate output",
            "strength_controls": {
                "subtle": "attains old crest but misses center", "light": "attains light center but exceeds old crest",
                "moderate": "greater scalar not authorized by original light dose and can only increase old nasal crest at this locus",
                "ordinary_target_driven_and_reference_transition": "not available under this ordinary fixed visible-only directional scope; no additional references or write grant"
            }}


def freeze(destination):
    registration = ortho_registration()
    states = archive_states()
    base = states["base"][1]
    light = states["light"][1]
    moving = np.flatnonzero(np.any(light["world"] != base["world"], axis=1))
    require(len(moving) == 57, "old light did not identify exactly the frozen 57 native points")
    require(np.array_equal(moving, np.flatnonzero(np.any(states["subtle"][1]["world"] != base["world"], axis=1))),
            "existing light and subtle allowed support differ")
    pairs, excluded, neighbor_faces = neighbors(base["triangles"], moving)
    lines, lower = {}, {}
    for name, (scene, _, _, _) in states.items():
        lines[name] = paired_line(registration, scene, nominal=lines.get("base"))
        lower[name] = paired_line(registration, scene, below_mm=PARALLEL_DOWN_MM, nominal=lower.get("base"))
        require(lines[name]["status"] == "measured", f"failed original locked line {name}")
    nose = lines["base"]["target"]["nasal_peak"]
    nose0 = np.asarray(nose["world"])
    offset = nose["offset_mm"]
    peak = {}
    for name, (scene, values, _, _) in states.items():
        point = np.asarray(nose["barycentric"]) @ values["world"][nose["source_vertices"]]
        witness = sample_witness(registration, scene, "target", registration.centers["target"], offset)
        relevant = lines[name]["target"]
        a, b = [relevant[key]["world_mm_outward"] for key in ("nose_endpoint", "temple_endpoint")]
        chord = a + (b-a) * (offset+3.5)/7
        peak[name] = {"on_original_material": point.tolist(), "original_material_motion_outward_mm":
                      float((point[0]-nose0[0])*registration.scale), "original_ray_sample": witness,
                      "relative_height_mm": witness["world_mm_outward"] - chord}
    directions = light["world"] - base["world"]
    cap_mm = np.linalg.norm(directions, axis=1) * registration.scale
    out = {"contract": "2b128b2e", "reading_source": "actual 050 Blender session native pre-read NPZs",
           "frozen_only_prior_cases": True, "tolerance_mm": TOLERANCE_MM,
           "registration": pin(PRIOR/"registration/FROZEN.json"),
           "source": {name: pin(LIVE050 / "states" / name / "before_read" / "NATIVE.npz") for name in LABELS},
           "moving_native_vertices": moving.tolist(), "locked_vertices": list(LOCKED),
           "moving_face_count": len(neighbor_faces), "neighbor_face_indices": neighbor_faces.tolist(),
           "neighbor_pairs": pairs.tolist(), "excluded_neighbor_edges": excluded,
           "edge_slope_cap": EDGE_SLOPE_CAP,
           "light_native_displacement_limits": {"total_mm": float(cap_mm.sum()), "max_mm": float(cap_mm.max()),
                                                "per_allowed_vertex_mm": cap_mm[moving].tolist(),
                                                "max_existing_tangent_mm": float(np.linalg.norm(directions[:, 1:],axis=1).max()*registration.scale)},
           "normal_angle_gate": angular_freeze(states, pairs),
           "primary": lines, "parallel_minus_0p5mm": lower, "original_nasal_peak": {"point": nose, "states": peak},
           "ordinary": ordinary_range(lines, peak)}
    destination.parent.mkdir(parents=True, exist_ok=True)
    put(destination, out)
    return out



def fixed_material_point(point, arrays, scale_mm):
    return float(material_world(point, arrays)[0] * scale_mm)


def material_world(point, arrays):
    return np.asarray(point["barycentric"]) @ arrays["world"][point["source_vertices"]]


def _published_side_profile(reported, own):
    if reported is None:
        return None
    shell = read(reported)
    packet = shell["body"]["opposite_eye_comparison"]
    section = packet["section"]
    checks = {
        "center_difference_abs_error_mm": abs(section["target_excess_sag_mm"] - own["excess_sag_mm"]),
        "target_sag_abs_error_mm": abs(section["target"]["center_sag_mm"] - own["target"]["center_sag_mm"]),
        "reference_sag_abs_error_mm": abs(section["reference"]["center_sag_mm"] - own["reference"]["center_sag_mm"]),
        "nasal_peak_abs_error_mm": abs(section["target"]["nasal_crest"]["outward_above_own_chord_mm"]
                                       - own["target"]["nasal_peak"]["relative_height_mm"]),
        "nasal_location_abs_error_mm": abs(section["target"]["nasal_crest"]["offset_from_center_mm"]
                                           - own["target"]["nasal_peak"]["offset_mm"]),
    }
    require(not shell["is_error"] and packet["writes"] == 0 and all(x <= TOLERANCE_MM for x in checks.values()),
            "ordinary candidate comparison disagrees with independent native profile")
    return {"receipt": pin(reported), "errors_mm": checks, "patch": packet["patch"]}


def movement_report(registration, before, light, after, frozen):
    current = after[1]
    base = before[1]
    pose = ("scene", "view_layer", "object", "mesh", "frame", "units_m", "material_binding",
            "registered_triangle", "registered_polygon", "registered_material_slot")
    fixed_fields = ("triangles", "triangle_loops", "polygons", "material_slots", "matrix", "native_base")
    pointwise = []
    if not same_fields(base, current, fixed_fields) or not all(after[2][key] == before[2][key] for key in pose):
        pointwise.append("source_mesh_pose_or_controls_changed")
    if before[0]["occluders"].keys() != after[0]["occluders"].keys() or not all(
            same_fields(block, after[0]["occluders"][key], block) for key, block in before[0]["occluders"].items()):
        pointwise.append("source_foreground_context_changed")
    if not np.array_equal(base.get("authored_normals"), current.get("authored_normals")):
        pointwise.append("authored_custom_normals_changed")
    old_keys = before[2]["shape_keys"]
    new_keys = {key["name"]: key for key in after[2]["shape_keys"]}
    if any(new_keys.get(key["name"]) != key for key in old_keys):
        pointwise.append("old_shape_keys_changed")
    scale = registration.scale
    delta = current["world"] - base["world"]
    light_delta = light[1]["world"] - base["world"]
    lengths = np.linalg.norm(delta, axis=1) * scale
    old_lengths = np.linalg.norm(light_delta, axis=1) * scale
    moving = np.flatnonzero(np.any(delta != 0., axis=1))
    permitted = set(frozen["moving_native_vertices"])
    hard = registration.reg["hard_regions"]
    reference_side = base["world"][:, 1] <= registration.inputs["reference_side_motion_only_world_y_cut"]
    # The one-point allowance is derived from the binary32 cells of the
    # actual native read and old light. Add 0.02 µm for floating transforms.
    step = np.abs(np.spacing(np.maximum(np.abs(current["local"]), np.abs(light[1]["local"]))))
    errors = np.linalg.norm(step.astype(np.float64) @ np.abs(base["matrix"][:3, :3].T), axis=1) * scale + .00002
    along = delta[:, 0] * scale
    tangent = np.linalg.norm(delta[:, 1:], axis=1) * scale
    tangential_max = frozen["light_native_displacement_limits"]["max_existing_tangent_mm"]
    all_edges = np.unique(np.sort(base["triangles"][:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    a, b = all_edges.T
    rest_lengths = np.linalg.norm(base["world"][b] - base["world"][a], axis=1) * scale
    gain = np.linalg.norm(delta[b] - delta[a], axis=1) * scale
    gradient = gain / np.maximum(rest_lengths, 1.e-9)
    largest = int(gradient.argmax())
    grad_error = float((errors[a[largest]] + errors[b[largest]]) / max(rest_lengths[largest], 1e-9))
    normals, areas, _ = normal_geometry(current)
    old_normals, _, _ = normal_geometry(base)
    affected_faces = np.asarray(frozen["neighbor_face_indices"])
    flips = affected_faces[((normals * old_normals).sum(axis=1) <= 0.)[affected_faces]]
    face_pairs = np.array(frozen["neighbor_pairs"], dtype=np.intp)
    base_angle, old_angle_error = edge_angles(base, face_pairs)
    new_angle, new_angle_error = edge_angles(current, face_pairs)
    angular_change = np.abs(new_angle - base_angle)
    i = int(angular_change.argmax())
    angle_gate = frozen["normal_angle_gate"]
    angle_ok = float(angular_change[i]) <= angle_gate["accept_limit_degrees"]
    fixed_normal_stats = {}
    if "corner_normals" in base and "corner_normals" in current:
        # A single native corner belongs to a single source vertex. Fixed
        # points may have changed evaluated normals without changing position.
        src_loops = base["triangle_loops"].ravel()
        src_vertices = base["triangles"].ravel()
        static_loops = np.unique(src_loops[~np.isin(src_vertices, moving)])
        before_normals = base["corner_normals"][static_loops]
        after_normals = current["corner_normals"][static_loops]
        normal_delta = np.degrees(np.arctan2(np.linalg.norm(np.cross(before_normals, after_normals), axis=1),
                                            np.sum(before_normals*after_normals, axis=1)))
        moved_normals = np.any(before_normals != after_normals, axis=1)
        fixed_normal_stats = {"evaluated_static_coordinate_corner_count": int(len(static_loops)),
                              "changed_eval_corner_count": int(moved_normals.sum()),
                              "changed_eval_corners": static_loops[moved_normals].tolist(),
                              "max_change_degrees": float(normal_delta.max(initial=0.))}
    guards = {
        "nonzero_shape_change": bool(len(moving)),
        "within_old_57_support": set(map(int, moving)) <= permitted,
        "no_motion_left_or_hard_or_locked": not (reference_side[moving].any() or set(map(int, moving)).intersection(
            set().union(*map(set, hard.values()), set(LOCKED)))),
        "same_pose_native_source_original_layers": not pointwise,
        "pointwise_no_more_than_light": bool(np.all(lengths <= old_lengths + errors)),
        "same_outward_motion_direction": bool(np.all(along >= -errors) and np.all(tangent <= tangential_max + errors)),
        "total_no_more_than_light": bool(lengths.sum() <= old_lengths.sum() + errors[moving].sum()),
        "original_edge_slope_limit": bool(gradient[largest] <= frozen["edge_slope_cap"] + grad_error),
        "native_neighbor_angle_limit": bool(angle_ok),
        "no_facing_flips_at_native_trial": len(flips) == 0 and bool(np.all(areas[affected_faces] > 0)),
    }
    return {"pass": all(guards.values()), "gates": guards, "identity_or_source_errors": pointwise,
            "moved_native_vertices": moving.tolist(), "total_mm": float(lengths.sum()), "max_mm": float(lengths.max()),
            "pointwise_max_displacement_cell_allowance_mm": float(errors[moving].max(initial=0.)),
            "right_locked_vertices": list(LOCKED), "existing_key_count": len(old_keys),
            "current_shape_keys": after[2]["shape_keys"], "gradient": float(gradient[largest]),
            "worst_displacement_edge": all_edges[largest].tolist(), "gradient_raw_float32_allowance": grad_error,
            "angular": {"included_edges": len(face_pairs), "max_abs_deg": float(angular_change[i]),
                        "current_bound_deg": float(np.max(old_angle_error + new_angle_error)),
                        "limit_deg": angle_gate["accept_limit_degrees"], "worst_edge_and_faces": face_pairs[i].tolist(),
                        "base_angle_deg": float(base_angle[i]), "candidate_angle_deg": float(new_angle[i])},
            "potential_flips_native_faces": flips.tolist(), "fixed_point_normals": fixed_normal_stats}


def candidate_geometry(registration, history, actual, frozen, ordinary=None):
    line = paired_line(registration, actual[0], nominal=frozen["primary"]["base"])
    lower = paired_line(registration, actual[0], below_mm=PARALLEL_DOWN_MM,
                        nominal=frozen["parallel_minus_0p5mm"]["base"])
    protection = movement_report(registration, history["base"], history["light"], actual, frozen)
    if line["status"] != "measured":
        return {"status": "fail", "reason": "candidate_primary_native_profile_unknown", "line": line,
                "lower_parallel": lower, "protection": protection}
    recorded = frozen["primary"]
    side = line["target"]
    light, subtle = (recorded[name]["target"] for name in ("light", "subtle"))
    original_peak = frozen["original_nasal_peak"]["point"]
    reference_center = recorded["base"]["target"]["center"]
    center = fixed_material_point(reference_center, actual[1], registration.scale)
    old_center = fixed_material_point(reference_center, history["light"][1], registration.scale)
    original_center = fixed_material_point(reference_center, history["base"][1], registration.scale)
    origin_nose = fixed_material_point(original_peak, history["base"][1], registration.scale)
    new_nose = fixed_material_point(original_peak, actual[1], registration.scale)
    deformed_original_point = material_world(original_peak, actual[1])
    locus = sample_witness(registration, actual[0], "target", deformed_original_point[1:], 0.)
    locus_error = (float(np.linalg.norm(np.asarray(locus["world"]) - deformed_original_point) * registration.scale)
                   if locus["status"] == "measured" else None)
    original_corners = set(original_peak["source_vertices"])
    locus_confirmed = (locus_error is not None and locus_error <= .020
                       and (locus["source_triangle"] == original_peak["source_triangle"]
                            or len(original_corners.intersection(locus["source_vertices"])) == 2))
    nose_point = sample_witness(registration, actual[0], "target", registration.centers["target"], original_peak["offset_mm"])
    if nose_point["status"] == "measured":
        neg, pos = [side[name]["world_mm_outward"] for name in ("nose_endpoint", "temple_endpoint")]
        chord = neg + (pos - neg) * (original_peak["offset_mm"] + 3.5) / 7
        nose_point["relative_own_chord_mm"] = nose_point["world_mm_outward"] - chord
    numbers = {
        "center_excess_mm": (line["excess_sag_mm"], recorded["light"]["excess_sag_mm"]),
        "nasal_half_maximum_mm": (side["nasal_peak"]["relative_height_mm"], subtle["nasal_peak"]["relative_height_mm"]),
        "actual_center_material_outward_mm": (center - original_center, old_center - original_center),
        **{f"{limit}_depth_mm": (side[limit]["world_mm_outward"], light[limit]["world_mm_outward"])
           for limit in ("nose_endpoint", "temple_endpoint")},
        "whole_line_deepest_mm": (-side["trough"]["relative_height_mm"], -light["trough"]["relative_height_mm"]),
        "whole_line_highest_mm": (side["entire_peak"]["relative_height_mm"], light["entire_peak"]["relative_height_mm"]),
    }
    upper = {"whole_line_deepest_mm", "whole_line_highest_mm"}
    gated = {label: {"actual": current, "reference": desired, "difference": current - desired,
                      "pass": bool((current - desired if label in upper else abs(current - desired)) <= TOLERANCE_MM)}
             for label, (current, desired) in numbers.items()}
    parallel = {"status": lower["status"], "line": lower}
    if lower["status"] == "measured":
        expected = frozen["parallel_minus_0p5mm"]
        parallel.update({"improved_from_base_mm": expected["base"]["excess_sag_mm"] - lower["excess_sag_mm"],
                         "improved_from_subtle_mm": expected["subtle"]["excess_sag_mm"] - lower["excess_sag_mm"],
                         "improved_from_light_mm": expected["light"]["excess_sag_mm"] - lower["excess_sag_mm"]})
    common = np.ones((len(registration.offsets[1]), len(registration.offsets[0])), dtype=bool)
    for eye in ("reference", "target"):
        common &= np.isfinite(registration.patch(eye, registration.ray_pair(actual[0], eye))[0])
    inspection = _published_side_profile(ordinary, line)
    if inspection:
        require(inspection["patch"]["valid"] == int(common.sum()) and inspection["patch"]["total"] == common.size,
                "ordinary patch coverage or provenance differs from actual independent cells")
    witnesses = {key: side[key]["status"] == "measured" for key in ("center", "nasal_peak", "entire_peak", "trough")}
    for key in ("nose_endpoint", "temple_endpoint"):
        error = side[key]["compared_native_world_error_mm"]
        witnesses[key] = error is not None and error <= .020
    witnesses["original_saved_nasal_material_point"] = locus_confirmed
    ok = all(row["pass"] for row in gated.values()) and protection["pass"] and all(witnesses.values())
    return {"status": "pass" if ok else "fail", "tested_comparison_thresholds_mm": TOLERANCE_MM,
            "candidate": line, "lower_parallel": parallel, "fields": gated, "protection": protection,
            "independent_front_and_own_angle_witnesses": witnesses,
            "original_nasal_locus": {**nose_point, "rest_source_triangle": original_peak["source_triangle"],
                                    "outward_motion_at_same_material_mm": new_nose - origin_nose,
                                    "actual_same_material_point_world": deformed_original_point.tolist(),
                                    "actual_same_material_point_first_surface": locus,
                                    "actual_same_material_point_first_surface_error_mm": locus_error},
            "actual_common_patch": {"valid": int(common.sum()), "total": int(common.size),
                                    "status": "unknown" if common.mean() < .8 else "covered_samples"},
            "ordinary_comparison": inspection}



def score_case(case, frozen_path):
    frozen = read(frozen_path)
    registration = ortho_registration()
    history = archive_states()
    native = {}
    observed_stages = ("base", "subtle", "light", "balanced")
    for stage in observed_stages:
        where = case / "states" / stage
        before = capture(where / "before_read")
        after = capture(where / "after_read")
        require(before[1].keys() == after[1].keys() and same_fields(before[1], after[1], before[1])
                and before[2]["shape_keys"] == after[2]["shape_keys"],
                f"{stage} ordinary read modified native data or shape keys")
        if stage in history:
            old = history[stage][1]
            require(before[1].keys() == old.keys() and same_fields(before[1], old, old),
                    f"{stage} comparison geometry differs from original persisted 050")
        native[stage] = before
    candidate = native["balanced"]
    ordinary = case / "BALANCED_OPPOSITE_EYE.json"
    result = candidate_geometry(registration, native, candidate, frozen, ordinary)
    result["geometry_digest"] = candidate[3]
    result["source"] = pin(case / "states/balanced/before_read/NATIVE.npz")
    result["frozen"] = pin(frozen_path)
    return result


def compare_reopened(case, opened, frozen_path):
    original = score_case(case, frozen_path)
    require(original["status"] == "pass", "ordinary candidate did not pass independent pre-save geometry")
    prior = capture(case / "states/balanced/after_read")
    new = capture(opened)
    require(prior[2]["pid"] != new[2]["pid"], "saved file was not reopened by an independent Blender process")
    a, b = prior[1], new[1]
    names = [key for key in a if not key.startswith("shape_key_")]
    require(same_fields(a, b, names), "independently reopened native coordinates or normal mapping changed")
    recorded = {key["name"]: key for key in prior[2]["shape_keys"]}
    saved = {key["name"]: key for key in new[2]["shape_keys"]}
    require(recorded == saved and all(key["value_editable"] for key in saved.values()),
            "saved shape keys, weights or editing state differ")
    require(prior[2]["active_shape_key_index"] == new[2]["active_shape_key_index"]
            and prior[2]["shape_keys_relative"] == new[2]["shape_keys_relative"],
            "saved active editable layer is different")
    return {"status": "pass", "independent_reopen": pin(opened / "NATIVE.json"), "native_arrays": pin(opened / "NATIVE.npz"),
            "selected_native_geometry_sha256": prior[3], "reopened_native_geometry_sha256": new[3],
            "evaluated_coordinates_bitwise_equal": True, "saved_keys": list(saved.values())}


def rollback_case(case, frozen_path):
    wire = Wire(case)
    result = read(case / "RESULT.json")
    plan, plan_cost = wire.match("BALANCE_PLAN")
    preview, preview_cost = wire.match("BALANCED_PREVIEW")
    require(result["status"] == "refused_or_rolled_back_preview" and result["actual_product"]["commit"].startswith("b1083ba0"),
            "rollback did not use the fixed realized-support candidate")
    support = plan["body"]["visible_support"]
    forecast = support["center_nose_balance"]["rounded_forecast"]
    require(not plan["is_error"] and plan["body"]["writes"] == 0 and forecast["status"] == "pass"
            and all(forecast["checks"].values()) and support["forecast"]["status"] == "clear"
            and preview["args"]["visible_lift_plan_ref"] == support["plan_ref"],
            "actual ordinary preview not linked to the same explicit rounded forecast")
    source = result["actual_product"]["identity"]["source_sha256"]
    b = preview["body"]
    endpoints = b["deformation_visibility"]
    actual_pre = endpoints["before"]
    actual_after = endpoints["after"]
    require(b["status"] == "no_repair" and b["reason"] == "local_refine_deformation_visibility_unknown"
            and b["transiently_written"] is True and b["selected_draft_restored_exactly"] is True
            and b["wrote_shape_key"] is False and endpoints["phase"] == "actual_endpoints"
            and endpoints["moved_vertex_count"] == 57 and actual_pre["status"] == "clear"
            and actual_after["status"] == "unknown" and actual_after["reason"] == "occlusion_broad_phase_work_limit"
            and actual_after["work"]["box_rows"] == 0,
            "actual unknown did not establish an exact post-write rollback at the stated gate")
    native = case / "states"
    paths = [native / "subtle/after_read", native / "restored_subtle/before_balance_plan",
             native / "restored_subtle/after_balance_plan", native / "restored_subtle/after_refused_preview"]
    saved = [capture(p) for p in paths]
    expected = saved[0][1]
    require(all(expected.keys() == row[1].keys() and same_fields(expected, row[1], expected)
                and row[2]["shape_keys"] == saved[0][2]["shape_keys"] for row in saved[1:]),
            "actual earlier subtle was not returned exactly after write rollback")
    refs = [read(p / "STATE.json")["scope"] for p in paths]
    require(all(row["preview_ref"] == b["existing_preview_ref"] == support["basis_preview_ref"]
                and row["geometry"] == saved[0][3] for row in refs), "safe rollback lost earlier live identity")
    require([row["ordinary_attempts"] for row in refs] == [1, 2, 2, 3], "trial quota was repeated or reset")
    required = actual_after["coverage"]["changed_faces"] * actual_after["coverage"]["evaluated_triangles"]
    rows = [support["before"]["work"]["source_enumeration_faces"],
            support["before"]["work"]["source_enumeration_faces"], support["forecast"]["coverage"]["changed_faces"],
            support["forecast"]["coverage"]["changed_faces"]]
    total = actual_after["coverage"]["evaluated_triangles"]
    used = sum(rows) * total
    cap = actual_after["work"]["box_rows_cap"]
    require(rows == [138, 138, 132, 132] and used == 27_565_920 and required == 6_738_336 and cap == 30_000_000
            and used <= cap < used + required, "broad-phase exhaustion independent arithmetic differs")
    calls = [value[0].get("params", {}).get("arguments", {}).get("op") for value in wire.tx.values()]
    require(calls.count("preview") == 3 and "commit" not in calls and "view_preview" not in calls
            and not list((case / "delivery").glob("*.blend*")), "unexpected delivery, extra trial, or candidate review")
    closed = read(case / "production/CLOSED.json")
    owner = read(case / "OWNER_EXIT.json")
    require(closed["reader_closed"] and closed["exit_code"] == 0 and owner["process_reaped"]
            and not owner["released_port"]["any_listener"], "ordinary task did not release its host")
    return {"status": "pass", "source_product_sha256": source, "frozen": pin(frozen_path),
            "actual_ordinary_plan": plan_cost, "actual_ordinary_preview": preview_cost,
            "candidate_fit": "rounded_forecast_verified_then_transient_native_write_matched_forecast_by_product_guard",
            "forecast_geometry_sha256": support["support_geometry_sha256"],
            "actual_current_prior_exact": {"preview_ref": b["existing_preview_ref"], "geometry_sha256": saved[0][3],
                                           "evidence": [pin(p / "NATIVE.json") for p in paths]},
            "actual_attempts": [row["ordinary_attempts"] for row in refs], "candidate_readback_or_delivery": "not_run",
            "work": {"before_unmasked_rows": rows[0] * total, "forecast_unmasked_rows": rows[1] * total,
                     "forecast_masked_original_light_rows": rows[2] * total, "forecast_balanced_rows": rows[3] * total,
                     "cumulative_before_actual": used, "post_write_required": required,
                     "available_after_forecast": cap - used, "post_write_rows_executed": 0, "unchanged_cap": cap,
                     "basis_cached_receipt_not_recharged": actual_pre["work"]["box_rows"]},
            "product_forecast_native_center_and_crest": forecast["actual"],
            "ordinary_services_closed": [pin(case / "production/CLOSED.json"), pin(case / "OWNER_EXIT.json")]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "score", "reopen", "rollback"))
    parser.add_argument("--frozen", type=Path, default=ROOT / "audit/FROZEN.json")
    parser.add_argument("--case", type=Path)
    parser.add_argument("--opened", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.phase == "freeze":
        freeze(args.frozen)
        return
    if args.case is None or args.out is None:
        parser.error("score or reopen requires --case and --out")
    began = perf_counter_ns()
    try:
        if args.phase == "score":
            report = score_case(args.case, args.frozen)
        elif args.phase == "rollback":
            report = rollback_case(args.case, args.frozen)
        else:
            if args.opened is None:
                parser.error("reopen requires --opened")
            report = compare_reopened(args.case, args.opened, args.frozen)
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        report = {"status": "fail", "reason": str(error)}
    report["wall_ns"] = perf_counter_ns() - began
    put(args.out, report)
    if report["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

