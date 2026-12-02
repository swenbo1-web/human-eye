"""Numerical planning probe on the reverted medium drafts. No Blender edits or product solver calls."""
from pathlib import Path
from heapq import heappop, heappush
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_refine_keep_center_030_review"))
from check import OLD023, HASH023, RAW as ROOT030, checked, hash_file, read, relax


def angles(world, indices):
    points = world[indices]
    raw = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    lengths = np.linalg.norm(raw, axis=1)
    assert np.all(lengths > 0)
    return raw / lengths[:, None], lengths * .5


def limiting_path(vertex, edges, bounds, ceiling):
    """Certify a per-point upper bound by summing edge bounds along one native path."""
    graph = {}
    for (i, j), limit in zip(edges, bounds, strict=True):
        graph.setdefault(int(i), []).append((int(j), limit))
        graph.setdefault(int(j), []).append((int(i), limit))
    parent = {vertex: None}
    best = {vertex: 0.}
    pending = [(0., vertex)]
    while pending:
        d, node = heappop(pending)
        if d != best[node]:
            continue
        for neighbor, cost in graph.get(node, []):
            if d + cost < best.get(neighbor, np.inf):
                best[neighbor] = d + cost
                parent[neighbor] = node
                heappush(pending, (d + cost, neighbor))
    end = min(best, key=lambda i: (ceiling[i] + best[i], i))
    path = [end]
    while path[-1] != vertex:
        path.append(parent[path[-1]])
    return {"vertices": list(reversed(path)), "end_ceiling_mm": float(ceiling[end]),
            "summed_edge_bounds_mm": float(best[end]), "upper_mm": float(ceiling[end] + best[end])}


def compare(case, state, pins):
    task = read(ROOT030 / "intake" / (case + ".json"))
    reg = read(checked(task["registration"]))
    ref_pin = read(checked(task["measurement"]))["reference"]
    obs = read(checked(pins[f"runtime/measure_003/{case}_{state}_samepose/MEASURE.json"]))
    ref_path = Path(ref_pin["path"])
    assert obs["reference"]["reference_sha256"] == ref_pin["sha256"] == hash_file(ref_path)
    ref = np.asarray(read(ref_path)["positions_world"])
    previous = read(ROOT030 / "intake/ACCEPTED_BASELINES.json")[case]["native"]
    with np.load(checked(task["old_original_native"]["arrays"]), allow_pickle=False) as a:
        source, triangles, matrix = a["world"], a["triangles"], a["matrix"]
    with np.load(checked(previous["arrays"]), allow_pickle=False) as a:
        medium, medium_local = a["world"], a["local"]
        assert np.array_equal(matrix, a["matrix"]) and np.array_equal(triangles, a["triangles"])
    scale = reg["units_m"] * 1000
    axis = np.asarray(reg["view_direction_outward"], dtype=float)
    axis /= np.linalg.norm(axis)
    displacement = (medium - source) @ axis * scale
    gap = (ref - medium) @ axis * scale
    existing_radius = reg["max_radius_m"] * 1000
    trial_max = .12 * existing_radius
    center = triangles[reg["source_triangle"]]
    assert np.array_equal(center, reg["source_vertices"])
    bary = np.array(reg["barycentric"])
    center_gap = float(bary @ gap[center])
    fraction = .5
    graded = np.zeros(len(source), bool)
    for row in obs["points"]:
        graded[row["vertex"]] = row["zone"] == "permitted_write_region" and row["classification"] != "unmatched"
    transition, hard = np.zeros_like(graded), np.zeros_like(graded)
    transition[reg["transition_vertices"]] = True
    for rows in reg["hard_regions"].values():
        hard[rows] = True
    edges = np.unique(np.sort(triangles[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    lengths = np.linalg.norm(source[edges[:, 0]] - source[edges[:, 1]], axis=1) * scale
    inside = transition[edges].all(axis=1)
    distance = np.full(len(source), np.inf)
    distance[center] = np.linalg.norm(source[center] - bary @ source[center], axis=1) * scale
    distance = relax(distance, edges[inside], lengths[inside])
    support = transition & graded & ~hard & (distance < existing_radius)
    support[np.unique(edges[transition[edges[:, 0]] != transition[edges[:, 1]]])] = False
    permitted = support & (gap > obs["classification_threshold_mm"])
    assert np.all(permitted[center])
    incident = permitted[edges].any(axis=1)
    pairs = edges[incident]
    old_edge_difference = np.abs(displacement[pairs[:, 0]] - displacement[pairs[:, 1]])
    strict_bound = .55 * lengths[incident]
    # Where the prior *stored* field already uses the numerical margin, keep it feasible.
    assert np.all(old_edge_difference <= strict_bound)
    edge_bound = np.maximum(old_edge_difference, np.maximum(0., strict_bound - .004))

    ceiling = displacement.copy()
    ceiling[permitted] += np.minimum(gap[permitted] - .005, trial_max - .002)
    ceiling = np.minimum(ceiling, 2 * trial_max - .002)
    free_upper = relax(ceiling, pairs, edge_bound)
    # A separate optimistic bound omits rounding margins. Use it to disprove impossible requests.
    generous = displacement.copy()
    generous[permitted] += np.minimum(gap[permitted], trial_max)
    generous = np.minimum(generous, 2 * trial_max)
    optimistic = relax(generous, pairs, strict_bound)
    inner = permitted & (distance <= existing_radius / 2)
    inner[center] = True
    attainable_fraction_upper = (optimistic[inner] - displacement[inner]) / gap[inner]
    bottleneck = int(np.flatnonzero(inner)[np.argmin(attainable_fraction_upper)])
    witness = limiting_path(bottleneck, pairs, strict_bound, generous)
    assert abs(witness["upper_mm"] - optimistic[bottleneck]) < 1e-10
    witness["new_motion_upper_mm"] = float(witness["upper_mm"] - displacement[bottleneck])
    witness["end_may_move"] = bool(permitted[witness["vertices"][-1]])
    # The smallest feasible field for the three declared native center-corner goals.
    requested = displacement.copy()
    requested[center] += fraction * gap[center]
    minimum = -relax(-requested, pairs, edge_bound)
    assert np.all(minimum <= free_upper + 1e-9)
    # Aim for the same fraction at every supported point, subject to each original edge.
    whole_goal = displacement.copy()
    whole_goal[permitted] += fraction * gap[permitted]
    surface = relax(np.minimum(ceiling, whole_goal), pairs, edge_bound)
    # Equal-center, equal-sum control: interpolate uniformly across the remaining reachable motion.
    pinned_ceiling = ceiling.copy()
    pinned_ceiling[center] = requested[center]
    pinned_upper = relax(pinned_ceiling, pairs, edge_bound)
    available = float((pinned_upper - minimum).sum())
    mix = 0. if abs(available) < 1e-9 else float((surface - minimum).sum() / available)
    assert -1e-9 <= mix <= 1 + 1e-9
    matched = minimum + mix * (pinned_upper - minimum)
    native_faces = triangles[support[triangles].all(axis=1)]
    ref_normals, areas = angles(ref, native_faces)

    def evaluate(field):
        increment = field - displacement
        assert np.all(increment >= -1e-8) and np.max(np.abs(increment[~permitted]), initial=0) < 1e-8
        increment[~permitted] = 0
        offset = np.linalg.solve(matrix[:3, :3], (increment[:, None] * axis / scale).T).T
        local = (medium_local.astype(float) + offset).astype(np.float32)
        assert np.array_equal(local[~permitted], medium_local[~permitted])
        world = local.astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
        delta = (world - medium) * scale
        cumulative = (world - source) * scale
        raw = (ref - world) * scale
        axial = raw @ axis
        amount = np.linalg.norm(delta, axis=1)
        normal, _ = angles(world, native_faces)
        change = np.degrees(np.arccos(np.clip(np.sum(ref_normals * normal, axis=1), -1., 1.)))
        slope = np.max(np.linalg.norm(cumulative[edges[:, 1]] - cumulative[edges[:, 0]], axis=1) /
                       np.maximum(lengths, 1e-12))
        assert amount.max() <= trial_max and np.linalg.norm(cumulative, axis=1).max() <= 2 * trial_max and slope <= .55
        assert not np.any((axial < -.105) & (gap >= -.105) & graded)
        return {"center_mm": float(bary @ axial[center]),
                "whole_rms_mm": float(np.sqrt(np.mean(np.sum(raw[graded] ** 2, axis=1)))),
                "remaining_over_105um": int(np.count_nonzero(axial[graded] > .105)),
                "support_rms_mm": float(np.sqrt(np.mean(np.sum(raw[support] ** 2, axis=1)))),
                "mean_reference_normal_angle_deg": float(np.average(change, weights=areas)),
                "vertices_moved": int(np.count_nonzero((local != medium_local).any(axis=1))),
                "sum_move_mm": float(amount.sum()), "peak_added_mm": float(amount.max()),
                "peak_total_mm": float(np.linalg.norm(cumulative, axis=1).max()), "max_edge_slope": float(slope)}

    metrics = {name: evaluate(v) for name, v in (("accepted", displacement), ("center_minimum", minimum),
                                                  ("half_surface", surface), ("matched_spend", matched))}
    ref_metrics = metrics["half_surface"]
    assert all(abs(v["center_mm"] - .5 * center_gap) < .003 for k, v in metrics.items() if k != "accepted")
    assert abs(ref_metrics["sum_move_mm"] - metrics["matched_spend"]["sum_move_mm"]) < .006
    return dict(measured_points=int(graded.sum()), supported_points=int(support.sum()), reference_triangles=len(native_faces),
                half_radius_and_center_corner_points=int(inner.sum()), smallest_half_radius_fraction_upper=float(min(attainable_fraction_upper)),
                limiting_vertex=bottleneck, limiting_residual_mm=float(gap[bottleneck]), native_path=witness,
                center_residual_lower_bound_mm=float(bary @ (gap - optimistic + displacement)[center]),
                native_geometry_forecasts=metrics,
                scope="Original stroke and registered known main skin. Fixed transition boundary and hard regions; approved public reference. "
                      "Extra peak at most one original moderate dose; cumulative peak bounded from the original source. "
                      "Native rounded geometry is arithmetic only. Visibility of new motion, contacts, normal shading, rendered appearance "
                      "and model decisions require ordinary Blender and client testing.")


if __name__ == "__main__":
    assert hash_file(OLD023 / "RAW_INVENTORY.json") == HASH023
    pins = {v["relative"]: v for v in read(OLD023 / "RAW_INVENTORY.json")["files"]}
    data = {"public_reference_archive": HASH023, "assets": {c: compare(c, state, pins) for c, state in
            (("face", "s61"), ("richie", "s21"))}}
    result = HERE / "CENTER_SPACE.json"
    result.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf8"))
    print(result)
