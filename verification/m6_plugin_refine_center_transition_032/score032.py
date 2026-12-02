"""Independently score 032 native endpoints and produce verification-only controls."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_plugin_refine_keep_center_030"))
from score030 import checked, need, normal_weights, packet, pin, put, read, relax
from run030 import ROOT as PRIOR


CASES = ("face", "richie")
THRESHOLD_MM = .105
POSITION_MARGIN_MM = .002
TARGET = .5
SLOPE = .55


def native_matrix(packet_data):
    return packet_data["matrix"]


def world_of(local, matrix):
    return local.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]


def equal_native(a, b):
    return np.array_equal(a.view(np.uint32), b.view(np.uint32))


def validate_arrays(data, original):
    for key in ("triangles", "loops", "polygons", "matrix"):
        need(np.array_equal(data[key], original[key]), "Native indices, object matrix or source pose changed")
    need(data["local"].dtype == np.float32 and data["local"].shape == original["local"].shape
         and np.isfinite(data["local"]).all(), "Missing finite native float32 coordinates")
    need(np.allclose(data["world"], world_of(data["local"], native_matrix(data)), rtol=0, atol=1e-11),
         "Native world coordinates do not agree with the storage and original transform")


def case_data(case, permission=None, visibility=None):
    inputs_path = PRIOR / "intake" / (case + ".json")
    accepted_path = PRIOR / "intake/ACCEPTED_BASELINES.json"
    inputs = read(inputs_path)
    selected_record = read(accepted_path)[case]
    original = packet(inputs["old_original_native"]["arrays"])
    selected = packet(selected_record["native"]["arrays"])
    validate_arrays(original, original)
    validate_arrays(selected, original)
    registration = read(checked(inputs["registration"]))
    config = read(checked(inputs["measurement"]))
    reference_pin = pin(Path(config["reference"]["path"]))
    need(reference_pin["sha256"] == config["reference"]["sha256"], "Approved reference bytes changed")
    reference = read(checked(reference_pin))
    ref = np.asarray(reference["positions_world"], dtype=np.float64)
    need(ref.shape == selected["world"].shape and np.isfinite(ref).all(), "Reference vertex map changed")
    measurement = read(checked(selected_record["baseline_stage"]))["original_measure"]
    need(measurement["status"] == "measured"
         and abs(measurement["classification_threshold_mm"] - THRESHOLD_MM) < 1e-12
         and measurement["reference"]["reference_sha256"] == reference_pin["sha256"],
         "The frozen reference or observation threshold differs")
    origin, medium, tri = original["world"], selected["world"], original["triangles"]
    matrix = native_matrix(original)
    scale = registration["units_m"] * 1000
    edges, lengths, corners, registered, hard, outside, support = normal_weights(registration, origin, tri, scale)
    need(registration["source_vertices"] == corners.tolist(), "The center's native source triangle changed")
    direction = np.asarray(registration["view_direction_outward"], dtype=np.float64)
    direction /= np.linalg.norm(direction)
    bary = np.asarray(registration["barycentric"], dtype=np.float64)
    known, nominal, sampled = (np.zeros(len(origin), dtype=bool) for _ in range(3))
    for row in measurement["points"]:
        idx = row["vertex"]
        nominal[idx] = row["zone"] == "permitted_write_region"
        known[idx] = row["classification"] != "unmatched"
        sampled[idx] = True
    graded = nominal & known
    need(int(graded.sum()) == {"face": 210, "richie": 4}[case], "The frozen scoring denominator changed")
    support &= graded & ~hard & ~outside
    old_axis = (medium - origin) @ direction * scale
    remaining = (ref - medium) @ direction * scale
    can_move = support & (remaining > THRESHOLD_MM)
    if permission is not None:
        permission_mask = np.zeros(len(origin), dtype=bool)
        permission_mask[read(permission)["vertices"]] = True
        can_move &= permission_mask
    if visibility is not None:
        available = np.zeros(len(origin), dtype=bool)
        available[read(visibility)] = True
        can_move &= available
    need(can_move[corners].all(), "The independent center control does not have all three corners authorized")
    cap_mm = .12 * registration["max_radius_m"] * 1000
    return {"original": original, "selected": selected, "ref": ref, "tri": tri, "matrix": matrix, "scale": scale,
            "edges": edges, "lengths": lengths, "corners": corners, "hard": hard, "outside": outside,
            "graded": graded, "unknown": sampled & ~known, "support": support, "can_move": can_move,
            "axis": direction, "bary": bary, "old_axis": old_axis, "before_gap": remaining, "cap_mm": cap_mm,
            "extra_budget_mm": read(permission)["extra_total_mm"] if permission else {"face":29., "richie":.9}[case],
            "input_proof": {"case": pin(inputs_path), "accepted": pin(accepted_path),
                            "registration": inputs["registration"], "reference": reference_pin,
                            "permission": pin(permission) if permission else None,
                            "visibility_packet": pin(visibility) if visibility else None}}


def round_field(data, field):
    offset = ((field - data["old_axis"])[:, None] * data["axis"] / data["scale"]
              @ np.linalg.inv(data["matrix"][:3, :3]).T)
    return (data["selected"]["local"] + offset).astype(np.float32)


def controls(data, dose_mm=None):
    old, permit, gap, corners = (data[k] for k in ("old_axis", "can_move", "before_gap", "corners"))
    cap = data["cap_mm"]
    edge_ids = permit[data["edges"]].any(axis=1)
    edges = data["edges"][edge_ids]
    bounds = np.maximum(np.abs(old[edges[:, 0]] - old[edges[:, 1]]),
                        np.maximum(SLOPE * data["lengths"][edge_ids] - 2 * POSITION_MARGIN_MM, 0.))
    high = old.copy()
    high[permit] = np.minimum(old[permit] + np.minimum(gap[permit] - .005, cap - POSITION_MARGIN_MM),
                              2 * cap - POSITION_MARGIN_MM)
    direct = old.copy()
    direct[permit] += TARGET * gap[permit]
    target = old.copy()
    target[corners] = direct[corners]
    minimum = -relax(-target, edges, bounds)
    high[corners] = target[corners]
    upper = relax(high, edges, bounds)
    need(np.all(minimum <= upper + 1e-10), "Center-only control is infeasible with native edge bounds")
    candidate = relax(np.minimum(np.maximum(direct, minimum), high), edges, bounds)
    if dose_mm is None:
        dose_mm = float((candidate - old).sum())
    # Both endpoint fields already meet the center and edge constraints.
    # A common interpolation fraction splits the remaining allowable motion.
    available = float((upper - minimum).sum())
    base = float((minimum - old).sum())
    matching = (dose_mm - base) / available if available > 1e-9 else 0.
    need(-.001 <= matching <= 1.001 and (available > 1e-9 or abs(dose_mm - base) < .006),
         "Requested same-center comparison dose is outside the reachable interval")
    uniform = minimum + np.clip(matching, 0., 1.) * (upper - minimum)
    return {"center_only": round_field(data, minimum),
            "same_dose_uniform": round_field(data, uniform),
            "transition_arithmetic_only": round_field(data, candidate)}


def normals(world, tri):
    points = world[tri]
    areas = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    lengths = np.linalg.norm(areas, axis=1)
    return areas / np.maximum(lengths[:, None], np.finfo(float).tiny), lengths * .5


def surface_summary(data, final_world, changed):
    tri = data["tri"]
    chosen = data["support"][tri].all(axis=1)
    reference, ref_area = normals(data["ref"], tri[chosen])
    final, area = normals(final_world, tri)
    selected, _ = normals(data["selected"]["world"], tri)
    source, _ = normals(data["original"]["world"], tri)
    tested = changed[tri].any(axis=1)
    flopped = tested & ((np.einsum("ij,ij->i", source, final) <= 0)
                        | (np.einsum("ij,ij->i", selected, final) <= 0) | (area <= 0))
    need(ref_area.sum() > 0 and (area[chosen] > 0).all(), "The scoring domain lacks a nondegenerate native face")
    degrees = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", reference, final[chosen]), -1, 1)))
    graph = {}
    for index, (a, b, c) in enumerate(tri):
        for edge in ((a, b), (b, c), (c, a)):
            graph.setdefault(tuple(sorted(edge)), []).append(index)
    hinges = np.asarray([indices for indices in graph.values()
                        if len(indices) == 2 and tested[indices].any()], dtype=np.int32).reshape(-1, 2)
    i, j = hinges.T

    def hinge_angle(field):
        return np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", field[i], field[j]), -1, 1)))

    prior, current = hinge_angle(selected), hinge_angle(final)
    increase = current - prior
    k = int(np.argmax(increase)) if len(increase) else None
    return {"reference_triangles": int(chosen.sum()), "changed_incident_triangle_count": int(tested.sum()),
            "mean_reference_normal_angle_deg": float(np.average(degrees, weights=ref_area)),
            "flipped_or_degenerate": np.flatnonzero(flopped).tolist(),
            "largest_fold_increase": {"source_triangle_pair": hinges[k].tolist(), "prior_deg": float(prior[k]),
                "final_deg": float(current[k]), "increase_deg": float(increase[k])} if k is not None else None}


def statistics(data, local):
    origin = data["original"]["world"]
    medium = data["selected"]["world"]
    world = world_of(local, data["matrix"])
    mm = data["scale"]
    step = (world - medium) * mm
    total = (world - origin) * mm
    residual = (data["ref"] - world) * mm
    axial = residual @ data["axis"]
    start = data["before_gap"]
    lateral = np.linalg.norm(residual - axial[:, None] * data["axis"], axis=1)
    changed = np.any(local.view(np.uint32) != data["selected"]["local"].view(np.uint32), axis=1)
    sep = np.linalg.norm(step, axis=1)
    i, j = data["edges"].T
    slopes = np.linalg.norm(total[i] - total[j], axis=1) / np.maximum(data["lengths"], 1e-9)
    graded = data["graded"]
    cap = data["cap_mm"]

    def zone(mask):
        known = int(mask.sum())
        if not known:
            return {"count": 0}
        worst = np.flatnonzero(mask)[np.argmax(axial[mask])]
        return {"count": known, "remaining_over_105um": int(np.sum(axial[mask] > THRESHOLD_MM)),
                "overfill_beyond_105um": int(np.sum(axial[mask] < -THRESHOLD_MM)),
                "whole_rms_mm": float(np.sqrt(np.mean(np.sum(residual[mask]**2, axis=1)))),
                "lateral_rms_mm": float(np.sqrt(np.mean(lateral[mask]**2))),
                "deepest_vertex": int(worst), "deepest_remaining_mm": float(axial[worst])}

    zones = {"whole": zone(graded), "stroke_support": zone(data["support"]),
             "fixed_edge": zone(graded & data["outside"]), "remaining_outside_target": zone(graded & ~data["can_move"]),
             "unknown_count": int(data["unknown"].sum())}
    report = {"center_mm": float(data["bary"] @ axial[data["corners"]]), "zones": zones,
              "moved_vertices": np.flatnonzero(changed).tolist(), "sum_move_mm": float(sep.sum()),
              "peak_added_mm": float(sep.max()), "peak_total_mm": float(np.linalg.norm(total, axis=1).max()),
              "max_edge_slope": float(slopes.max()), "protected_vertices_changed": np.flatnonzero(
                  changed & data["hard"]).tolist(),
              "ordinary_or_overshot_changed": np.flatnonzero(changed & graded & (start <= THRESHOLD_MM)).tolist(),
              "outside_write_scope_changed": np.flatnonzero(changed & ~data["can_move"]).tolist(),
              "new_overshoot": np.flatnonzero(graded & (axial < -THRESHOLD_MM) & (start >= -THRESHOLD_MM)).tolist(),
              **surface_summary(data, world, changed)}
    report["geometry_limits_pass"] = (not any(report[key] for key in (
        "protected_vertices_changed", "ordinary_or_overshot_changed", "outside_write_scope_changed",
        "new_overshoot", "flipped_or_degenerate")) and report["peak_added_mm"] <= cap
        and report["peak_total_mm"] <= 2 * cap and report["max_edge_slope"] <= SLOPE
        and report["sum_move_mm"] <= data["extra_budget_mm"])
    return report


def save_control(path, local, data):
    with path.open("xb") as dst:
        np.savez_compressed(dst, local=local, world=world_of(local, data["matrix"]),
                            **{k: data["original"][k] for k in ("triangles", "loops", "polygons", "matrix")})
    return pin(path)


def evaluate(args):
    begun = perf_counter_ns()
    data = case_data(args.case, args.permission, args.visibility)
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    report = {"case": args.case, "inputs": data["input_proof"],
              "visibility_note": ("Caller-supplied current witnessed native indices" if args.visibility
                                  else "Frozen arithmetic scope, no point visibility inferred")}
    medium = statistics(data, data["selected"]["local"])
    actual = {}
    if args.mode == "grade":
        need(args.final is not None, "Grade requires independently reopened regional native arrays")
        for key, path in (("final", args.final), ("center_only_reopened", args.local_control)):
            if path is None:
                continue
            raw = packet(pin(path))
            validate_arrays(raw, data["original"])
            actual[key] = {"artifact": pin(path), "statistics": statistics(data, raw["local"])}
    offline = controls(data, actual["final"]["statistics"]["sum_move_mm"] if actual else None)
    arithmetic = {key: statistics(data, positions) for key, positions in offline.items()}
    proofs = {key: save_control(out / name, offline[key], data) for key, name in (
        ("center_only", "CENTER_ONLY.npz"), ("same_dose_uniform", "SAME_DOSE.npz"),
        ("transition_arithmetic_only", "ARITHMETIC_TRANSITION.npz"))}
    report.update(selected_medium=medium, cold_native=actual, control_arrays=proofs, arithmetic=arithmetic)
    if actual:
        current = actual["final"]["statistics"]
        center_control = actual.get("center_only_reopened", {}).get("statistics", arithmetic["center_only"])
        rms = center_control["zones"]["whole"]["whole_rms_mm"] - current["zones"]["whole"]["whole_rms_mm"]
        angle = center_control["mean_reference_normal_angle_deg"] - current["mean_reference_normal_angle_deg"]
        intended = TARGET * medium["center_mm"]
        report["gates"] = {
            "target_mm": intended, "center_error_mm": abs(current["center_mm"] - intended),
            "center_control_error_mm": abs(center_control["center_mm"] - intended),
            "center_within_0.02mm": abs(current["center_mm"] - intended) <= .02,
            "geometry_limits_pass": current["geometry_limits_pass"],
            "matched_dose_rounding_error_mm": arithmetic["same_dose_uniform"]["sum_move_mm"] - current["sum_move_mm"],
            "whole_rms_improvement_vs_center_only_mm": rms, "normal_improvement_deg": angle,
            "face_shape_margins_met": rms >= .06 and angle >= 2 if args.case == "face" else None,
            "center_only_compared_from_reopened_native": "center_only_reopened" in actual,
        }
        with np.load(proofs["center_only"]["path"], allow_pickle=False) as control:
            if args.local_control:
                report["gates"]["center_only_matches_control_bitwise"] = equal_native(
                    packet(pin(args.local_control))["local"], control["local"])
    report["elapsed_ns"] = perf_counter_ns() - begun
    put(out / "QUALITY.json", report)
    print(args.case, {key: {k: value[k] for k in ("center_mm", "sum_move_mm", "mean_reference_normal_angle_deg")}
                      for key, value in arithmetic.items()}, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(__doc__)
    cli.add_argument("mode", choices=("controls", "grade"))
    cli.add_argument("--case", required=True, choices=CASES)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--permission", type=Path, help="Exact trusted edit vertices and additional dose limit")
    cli.add_argument("--visibility", type=Path, help="Current witnessed native vertex IDs as a JSON array")
    cli.add_argument("--final", type=Path, help="Cold independently reopened regional NATIVE.npz")
    cli.add_argument("--local-control", type=Path, help="Cold independently reopened local-control NATIVE.npz")
    evaluate(cli.parse_args())
