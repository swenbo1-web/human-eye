"""Freeze one public-source face-interior proposal before opening score truth."""
import argparse
from fractions import Fraction as F
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / "m6_plugin_refine_yanyite_patch_060")]

from human_eye_plugin import local_refine_contact as contact, local_refine_occlusion as occlusion
from guide061 import guide, within
from public_geometry060 import Current, file_pin, write


OLD = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-PATCH-060")
ROOT = OLD.with_name("M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061")
FREEZE_HASH = "9242dc49ce6c7d9526cd9005d6b5ed363b3fe9820f9bdcb5a23799b243236f05"
CAP_MM = 0.530518949701902
SINGLE_MM = 1.02
SLOPE = .55
RING_SCALE = F(11, 20)
COORD_MM = .002
RESERVE_MM = .00025
NUMERIC_PAIR_MM = .006
SHA_060 = "afcd55c6cfcfbe8d316417d0aa47e45628742d2dd478499c1c9b2c811414cb00"


def read(path):
    return json.loads(path.read_bytes())


def normalized(raw):
    values = tuple(F(str(value)) for value in raw)
    return tuple(value / sum(values) for value in values)


def exact_ring(center):
    return [tuple((1 - RING_SCALE) * val + (RING_SCALE if at == i else 0)
                  for at, val in enumerate(center)) for i in range(3)]


def partition():
    parts = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        parts.extend(((i, j, j + 3), (i, j + 3, i + 3), (i + 3, j + 3, 6)))
    return parts


def gradients(world, height):
    return [float(np.linalg.norm(np.linalg.lstsq(
        world[[b, c]] - world[a], np.asarray([height[b] - height[a], height[c] - height[a]]), rcond=None)[0]))
            for a, b, c in partition()]


def local_snapshot(current):
    with np.load(current.array_pin["path"], allow_pickle=False) as native:
        subject = ("object", current.receipt["object"])
        mesh = contact._geometry(native["local"].astype(np.float64), native["matrix"], native["triangles"],
                                 native["triangle_loops"], native["polygons"])
    shown = {name for name, row in current.receipt["visible_objects"].items() if row["viewport_visible"]
             and row["type"] not in contact.NON_SURFACES}
    if shown != {subject[1]}:
        raise ValueError("Public snapshot is missing other shown geometry")
    return {"issues": [], "meshes": {subject: mesh}}, subject


def parent_visibility(current, snapshot, subject, row, end_ns):
    def guard():
        if perf_counter_ns() >= end_ns:
            raise ValueError("Public qualification deadline reached")

    result = {}
    changed = np.zeros(len(current.world), dtype=bool)
    allowance = occlusion._Allowance()
    for role, view in current.at.items():
        camera = current.receipt["cameras"][role]
        near, far = camera["actual_clip_start"], camera["actual_clip_end"]
        result[role] = occlusion.check(snapshot, subject, changed, origin=view.matrix[:3, 3] - view.back * near,
                                       direction=-view.back, reach=far - near, tolerance=COORD_MM / 1000,
                                       metres=1., guard=guard, allowance=allowance, prefilter=True, _registered_row=row)
    return result


def carrier(current, row, center, role, desired, cap, points, snapshot, subject, allowed, frozen_domain, deadline):
    footprint = (1 - RING_SCALE) * np.asarray(center, dtype=object)
    line_crossings = [piece for piece in points if piece["native_triangle"] == row and within(
        tuple(F(w) for w in piece["start_barycentric"]), tuple(F(w) for w in piece["end_barycentric"]), footprint)]
    result = {"source_triangle": row, "source_polygon": int(current.polygons[row]), "role": role,
              "source_vertices": current.faces[row].tolist(), "source_loop_corners": current.loops[row].tolist(),
              "center_barycentric_exact": [str(w) for w in center], "line_hits_inner_footprint": len(line_crossings)}
    if not (row in frozen_domain and current.main_faces[row] and set(current.faces[row]).issubset(allowed)):
        return {**result, "status": "parent_outside_visible_public_permission"}
    if line_crossings:
        return {**result, "status": "zero_guide_crosses_proposed_inner_footprint"}
    direct = parent_visibility(current, snapshot, subject, row, deadline)
    result["whole_parent_visibility"] = direct
    if not all(v["status"] == "clear" for v in direct.values()):
        return {**result, "status": "whole_parent_visibility_unverified"}
    basis = tuple(tuple(F(int(i == j)) for i in range(3)) for j in range(3))
    sites = [*basis, *exact_ring(center), center]
    world_mm = np.asarray(sites, dtype=np.float64) @ current.world[current.faces[row]] * 1000.
    unit_gradients = gradients(world_mm, [0.] * 6 + [1.])
    bound = min((SLOPE - .0005) / max(unit_gradients), SINGLE_MM, cap)
    return {**result, "status": "qualified", "desired_mm": desired,
            "maximum_with_margin_mm": bound, "native_parent_area_mm2": float(np.linalg.norm(np.cross(
                world_mm[1] - world_mm[0], world_mm[2] - world_mm[0])) / 2),
            "interior": [{"barycentric": [float(v) for v in row], "barycentric_exact": [str(v) for v in row],
                          "lift_mm": 0.} for row in sites[3:]],
            "triangles": [list(tri) for tri in partition()], "unit_gradients": unit_gradients}


def allocate(accepted):
    if not accepted:
        return
    budget = CAP_MM - RESERVE_MM
    low, high = 0., max(part["maximum_with_margin_mm"] / part["desired_mm"] for part in accepted)
    for _ in range(70):
        mid = (low + high) / 2
        dose = sum(min(mid * part["desired_mm"], part["maximum_with_margin_mm"]) for part in accepted)
        if dose <= budget:
            low = mid
        else:
            high = mid
    for part in accepted:
        lift = min(low * part["desired_mm"], part["maximum_with_margin_mm"])
        part["interior"][-1]["lift_mm"] = lift
        part["gradient_norms_per_child"] = [lift * slope for slope in part["unit_gradients"]]
        part["integrated_positive_movement_mm3"] = part["native_parent_area_mm2"] * float(RING_SCALE**2) * lift / 3.


def freeze(output):
    began = perf_counter_ns()
    public = OLD / "annotation_001/frozen_public"
    fixed = file_pin(public / "PUBLIC_FREEZE.json")
    if fixed["sha256"] != FREEZE_HASH:
        raise ValueError("Public 060 freeze bytes changed")
    data = read(public / "PUBLIC_FREEZE.json")
    authored = read(OLD / "annotation_001/CHOICES_CURRENT.json")
    registration = read(public / "REGISTRATION.json")
    limits = read(OLD / "annotation_001/OPTICAL_AND_SUPPORT_001.json")["targets"]
    current = Current(OLD / "intake/public_open_001/current")
    if current.receipt["source_sha256"] != SHA_060 or current.receipt["unit_scale_metres"] != 1.:
        raise ValueError("Changed damaged source or units")
    line = guide(current, authored["guide"]["screen_xy"])
    fixed_knots = [line[0], next(row for row in line if row["segment"] == 2)]
    if [row["native_triangle"] for row in fixed_knots] != [37851, 38035]:
        raise ValueError("Continuous map disagrees with independent public witnesses")
    snapshot, subject = local_snapshot(current)
    domain = set(data["public_inspection_rows"])
    unknowns = set(data["unresolved_current_rows"])
    permitted = set(registration["transition_vertices"])
    proof = []
    for index, (mark, goal_row) in enumerate(zip(data["marks"], limits, strict=True)):
        desired = authored["targets"][index]["authored_outward_mm"]
        proof.append(carrier(current, mark["triangle"], normalized(mark["barycentric"]), f"mark_{index+1}", desired,
                             goal_row["common_interval_mm"][0], line, snapshot, subject, permitted,
                             domain - unknowns, began + 60_000_000_000))
    occupied = {mark["triangle"] for mark in data["marks"]}
    intended = np.asarray([data["marks"][i]["front"] for i in (1, 0, 2)])
    for index, (a, b) in enumerate(zip(intended[:-1], intended[1:], strict=True)):
        probe = (a + b) / 2 + [0., 4.5]
        shape = current.marker(probe)
        row = shape.get("triangle")
        if row is None or row in occupied or shape["status"] != "measured":
            proof.append({"role": f"bridge_{index+1}", "status": "no_distinct_visible_native_parent", "screen_probe": probe.tolist()})
            continue
        occupied.add(row)
        part = carrier(current, row, (F(1, 3),) * 3, f"bridge_{index+1}", .26,
                       min(v["common_interval_mm"][0] for v in limits), line, snapshot, subject, permitted,
                       domain - unknowns, began + 60_000_000_000)
        proof.append({**part, "screen_probe": probe.tolist()})
    accepted = [part for part in proof if part["status"] == "qualified"]
    allocate(accepted)
    moved = {part["role"]: part["interior"][-1]["lift_mm"] for part in accepted}
    marker_total_min = sum(row["common_interval_mm"][0] for row in limits)
    point_receipts = [{"source_triangle": row["triangle"], "target_mm_interval": row["common_interval_mm"],
                       "planned_mm": moved.get(f"mark_{i}", 0.),
                       "unmet_target_mm_interval": [max(0., q - moved.get(f"mark_{i}", 0.))
                                                    for q in row["common_interval_mm"]]}
                      for i, row in enumerate(limits, 1)]
    direct = {row["native_triangle"] for row in line} | {row["triangle"] for row in data["marks"]}
    fed_corners = set(current.faces[sorted(direct)].ravel())
    neighbours = {row for row in domain - direct if set(current.faces[row]) & fed_corners}
    scored = domain - direct - unknowns
    bridge_area = sum(part["native_parent_area_mm2"] * float(RING_SCALE**2) for part in accepted
                      if part["source_triangle"] in scored and part["interior"][-1]["lift_mm"] > NUMERIC_PAIR_MM)
    write(output, {"status": "public_frozen_for_zero" if bridge_area > 0 else "public_insufficient_unmarked_support",
                   "source": file_pin(Path(read(public / "INPUTS.json")["asset"]["path"])),
                   "frozen_public_060": fixed, "outward_world": registration["view_direction_outward"],
                   "visual": file_pin(OLD / "annotation_001/VISUAL.json"), "units_m": 1.0,
                   "purpose": "study once, operator-authorized partial outward detail within registered parent interiors",
                   "resolution": "three fixed original corners, three stationary ring vertices, one live center per accepted parent",
                   "ring_fraction": str(RING_SCALE), "original_control_points_fixed": True, "scope": proof,
                   "subdivisions": accepted, "guide_pieces": line, "guided_witness_faces": [row["native_triangle"] for row in fixed_knots],
                   "score_domain": {"inspection": sorted(domain), "unknown_kept": sorted(unknowns & domain),
                                    "excluded_direct_inputs": sorted(direct & domain),
                                    "excluded_additional_common_corner_strict": sorted(neighbours),
                                    "primary_known_rows": sorted(scored), "strict_known_rows": sorted(scored - neighbours),
                                    "primary_changed_footprint_mm2_in_damaged_state": bridge_area,
                                    "tolerance_mm": .105, "separate_paired_sensitivity_mm": NUMERIC_PAIR_MM},
                   "dose": {"original_total_mm": CAP_MM, "original_per_node_mm": SINGLE_MM, "original_slope_cap": SLOPE,
                            "coordinate_tolerance_mm": COORD_MM, "rounding_reserve_mm": RESERVE_MM,
                            "planned_total_mm": sum(moved.values()), "planned_largest_mm": max(moved.values(), default=0.),
                            "full_mark_goals_min_total_mm": marker_total_min, "full_mark_goals_feasible": marker_total_min <= CAP_MM,
                            "marks": point_receipts},
                   "zero_gate": {"geometry_mm": COORD_MM, "pixel_threshold_channel": 4,
                                 "rule": "actual same-position source repeat measured. Stop on any visible contiguous new tonal seam outside repeat variability or unexplained large differences in the fixed crops.",
                                 "new_skin_object_rendered": False},
                   "before_private_health_read": True, "no_candidate_generated": True,
                   "elapsed_ns": perf_counter_ns() - began})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Proposal must be frozen inside the owned 061 archive")
    freeze(args.output)
