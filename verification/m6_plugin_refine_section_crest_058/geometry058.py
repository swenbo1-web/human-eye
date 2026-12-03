"""Independent exact read of the registered half-section on the saved Fengchi drafts."""
from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent
sys.path[:0] = [str(VERIFY / name) for name in (
    "m6_plugin_refine_center_nose_balance_051", "m6_plugin_refine_paired_review_entry_055")]

from geometry055 import ROOT as REVIEW055, assets, check_pin, intake, pin, put, read, require
from audit051 import ortho_registration, sample_witness
from section037 import _sample, profile

ROOT = REVIEW055.with_name("M6-PLUGIN-REFINE-SECTION-CREST-058")
CONTRACT = "041a04e38fa0ac1139f810dcb3e17fb085c0df8d"
CONTRACT_BLOB = "8374c81422646743f8640c1ea430780f10770ea2"
CONTROL = "1ea56fdb1f6eb4be3fe18ec086cecca577aa9e78"
HALF = Fraction("3.5")
RESOLUTION = Fraction(".008")


def upper_set(points):
    """Exact maximum components of a continuous affine profile, including endpoints."""
    require(points[0][0] == -HALF and points[-1][0] == 0, "nasal half is not a closed interval")
    require(all(px < qx for (px, _), (qx, _) in zip(points[:-1], points[1:], strict=True)),
            "section axis reversed or repeated")
    high = max(height for _, height in points)
    peaks = []
    for pos, (x, h) in enumerate(points):
        if h != high:
            continue
        if peaks and pos > 0 and points[pos-1][1] == high:
            peaks[-1][1] = x
        else:
            peaks.append([x, x])
    return high, peaks


def interval_value(points, x):
    for (a, y), (b, z) in zip(points[:-1], points[1:], strict=True):
        if a <= x <= b:
            return y + (z-y)*(x-a)/(b-a)
    raise ValueError("point outside complete line")


def beside(points, at, direction):
    """Find an actually lower source extent along a verified monotone flank."""
    origin = interval_value(points, at)
    previous = origin
    ordered = points if direction == 1 else reversed(points)
    for x, height in ordered:
        if (x-at)*direction <= 0:
            continue
        if height > previous:
            return None
        if origin-height > RESOLUTION:
            return x
        previous = height
    return None


def exact_scene_line(registration, scene, side, expected_seed):
    center = registration.centers[side]
    rays = registration.ray_pair(scene, side)
    seed = sample_witness(registration, scene, side, center, 0., rays)
    require(seed["status"] == "measured" and seed["source_triangle"] == expected_seed,
            f"fixed projected center moved to a different layer: {side}")
    proof = registration.reg.copy()
    proof["source_triangle"] = expected_seed
    if side == "reference":
        proof["transition_vertices"] = np.unique(scene["subject"]["triangles"][registration.allowed[side]]).tolist()
        proof["hard_regions"] = {}
    frame = {"registration": proof, "right": [0, 1, 0], "up": [0, 0, 1], "outward": [1, 0, 0]}
    radius_fraction = HALF / 1000 / Fraction(str(proof["max_radius_m"]))
    center_exact = [Fraction(0), *map(Fraction, center.tolist())]
    result = profile(scene, frame, center_exact, "horizontal", radius_fraction)
    require(isinstance(result, tuple), f"front section first-skin proof unavailable: {result}")
    cap, (affine_spans, basis, transverse, scale) = result
    require(len(affine_spans) == cap["actual_foremost_affine_spans"], "front span denominator changed")
    scale_mm = Fraction(str(scale))
    center_t = center_exact[1]
    tangent_sign = 1 if side == "target" else -1
    def local(t):
        return (t-center_t) * scale_mm * tangent_sign

    t_left, _, first = affine_spans[0]
    _, t_right, last = affine_spans[-1]
    front_left, front_right = _sample(first, t_left), _sample(last, t_right)
    def relative(t, h):
        foot = front_left + (front_right-front_left)*(t-t_left)/(t_right-t_left)
        return (h-foot)*scale_mm

    heights = {}
    spans = []
    for a, b, affine in affine_spans:
        left, right = local(a), local(b)
        heights[left] = relative(a, _sample(affine, a))
        heights[right] = relative(b, _sample(affine, b))
        mid = (left+right)/2
        confirmed = sample_witness(registration, scene, side, center, float(mid), rays)
        require(confirmed["status"] == "measured" and confirmed["source_triangle"] == affine[-1],
                f"independent own-angle midpoint disagrees: {side}/{mid}")
        spans.append({"bounds_mm": sorted(map(float, (left, right))), "native_triangle": affine[-1],
                      "midpoint": confirmed, "midpoint_offset_mm": float(mid)})
    curve = sorted(heights.items())
    require(curve[0][0] == -HALF and curve[-1][0] == HALF and 0 in heights,
            "native section spans do not cover required closed 7 mm interval")

    def witness(x):
        height = interval_value(curve, x)
        t = center_t + x/(scale_mm*tangent_sign)
        active = [(span[-1], _sample(span, t))
                  for lo, hi, span in affine_spans if lo <= t <= hi]
        require(bool(active) and all(z == active[0][1] for _, z in active),
                "source spans disagree at a measured knot")
        material = sample_witness(registration, scene, side, center, float(x), rays)
        entry = {"offset_mm": float(x), "height_mm": float(height), "exact_height_mm": str(height),
                 "front_faces": sorted({face for face, _ in active}), "source": material}
        if material["status"] == "measured":
            world_mm_error = abs(float(active[0][1]*scale_mm) - material["world_mm_outward"])
            require(world_mm_error < 1e-8, "native material ray and exact front height disagree")
            entry["front_and_ray_depth_abs_error_mm"] = world_mm_error
        return entry

    half_curve = [(x, y) for x, y in curve if x <= 0]
    peak, peaks = upper_set(half_curve)
    resolved = []
    for lo, hi in peaks:
        position = (lo+hi)/2
        locations = [witness(x) for x in dict.fromkeys((lo, position, hi))]
        require(all(item["source"]["status"] == "measured" for item in locations),
                "exact maximum has an unqualified location")
        resolved.append({"interval_mm": list(map(float, (lo, hi))), "locations": locations})
    offsets = [x for lo, hi in peaks for x in (lo, hi)]
    boundary_has_high = -HALF in offsets or 0 in offsets
    sides = []
    for low, high in peaks:
        if low <= -HALF or high >= 0:
            continue
        near_nose, near_center = beside(half_curve, low, -1), beside(half_curve, high, 1)
        if near_nose is None or near_center is None:
            continue
        two = [witness(near_nose), witness(near_center)]
        if any(row["source"]["status"] != "measured" for row in two):
            continue
        sides.append({"maximizer_interval_mm": [float(low), float(high)], "nasal_side": two[0],
                      "center_side": two[1], "drops_mm": [float(peak - interval_value(half_curve, x))
                                                         for x in (near_nose, near_center)]})
    location_types = []
    for lo, hi in peaks:
        if lo == -HALF:
            location_types.append("nasal_endpoint")
        if hi == 0:
            location_types.append("center_boundary")
        if lo < hi or -HALF < lo < 0:
            location_types.append("interior")
    strict_smaller = []
    for j, (x, y) in enumerate(half_curve[1:-1], start=1):
        if y >= peak or y <= half_curve[j-1][1] or y <= half_curve[j+1][1]:
            continue
        lower, upper = beside(half_curve, x, -1), beside(half_curve, x, 1)
        if lower is not None and upper is not None:
            smaller = [witness(z) for z in (x, lower, upper)]
            if all(entry["source"]["status"] == "measured" for entry in smaller):
                strict_smaller.append({"position": smaller[0], "lower_flanks": smaller[1:]})
    old = max((x for x, _ in half_curve if x < 0), key=lambda x: (heights[x], x))
    return {"status": "measured", "center": witness(Fraction(0)), "center_sag_mm": -float(heights[0]),
            "nose_endpoint": witness(-HALF), "temple_endpoint": witness(HALF),
            "old_strict_negative_node": witness(old), "counterexample_interior_0p125_mm": witness(Fraction("-.125")),
            "nasal_half_maximum": {"height_mm": float(peak), "exact_height_mm": str(peak),
                                   "positions": resolved, "unique": len(peaks) == 1 and peaks[0][0] == peaks[0][1],
                                   "location": sorted(set(location_types)), "includes_observation_boundary": boundary_has_high},
            "interior_peak": {"status": "verified_at_maximum" if sides else "not_verified_at_maximum",
                              "two_sided_relief": sides},
            "smaller_interior_rises": strict_smaller,
            "exact_native_spans": sorted(spans, key=lambda span: span["bounds_mm"][0]),
            "curve_mm": [[float(x), float(y)] for x, y in curve]}


def mathematics():
    controls = [
        ("center", [(-3.5, 0), (-1, .2), (0, .3)], [[0, 0]], False),
        ("nose_endpoint", [(-3.5, 0), (-1, -.03), (0, -.1)], [[-3.5, -3.5]], False),
        ("interior", [(-3.5, 0), (-2, .2), (-1, .199), (0, .1)], [[-2, -2]], True),
        ("interior_plateau", [(-3.5, 0), (-2, .2), (-1, .2), (0, .1)], [[-2, -1]], True),
        ("boundary_plateau", [(-3.5, 0), (-2, .2), (-1, .2), (0, .2)], [[-2, 0]], False),
        ("equal_isolated", [(-3.5, 0), (-3, .25), (-2, .05), (-1, .25), (0, .1)], [[-3, -3], [-1, -1]], True),
        ("shallow_positive", [(-3.5, 0), (-1, .00799), (0, 0)], [[-1, -1]], False),
        ("flat_whole_half", [(-3.5, 0), (0, 0)], [[-3.5, 0]], False),
    ]
    checked = {}
    for label, raw, expected, supports_interior in controls:
        points = [(Fraction(str(x)), Fraction(str(y))) for x, y in raw]
        height, intervals = upper_set(points)
        inside = any(a > -HALF and b < 0 and beside(points, a, -1) is not None and beside(points, b, 1) is not None
                     for a, b in intervals)
        require([[float(a), float(b)] for a, b in intervals] == expected and inside == supports_interior,
                f"exact extremum control failed: {label}")
        checked[label] = {"curve_mm": raw, "maximum_mm": float(height), "maximizer_intervals_mm": expected,
                          "resolved_internal_flanks": inside}
    return checked


def freeze(out):
    started = perf_counter_ns()
    sealed055 = REVIEW055 / "geometry/INPUTS.json"
    require(pin(sealed055)["sha256"] == "9a67e673c8bdb96178a1ecf321b1418eaa412a8d067460a48bda8c0a9ef2f38f",
            "055 native archive intake bytes changed")
    fixed = assets()
    sources = intake(fixed)
    require(sources["stages"] == read(sealed055)["stages"], "independent source custody differs from prior exact intake")
    reg = ortho_registration()
    seeds = {side: sources["registered_pose"][f"{side}_registered_face"] for side in ("target", "reference")}
    data = {}
    for name, (scene, _, _, _) in fixed.items():
        data[name] = {side: exact_scene_line(reg, scene, side, seeds[side]) for side in seeds}
    for name in ("light", "balanced"):
        target, ref = (data[name][side] for side in ("target", "reference"))
        require(ref["nasal_half_maximum"]["location"] == ["center_boundary"] and
                ref["counterexample_interior_0p125_mm"]["height_mm"] - ref["old_strict_negative_node"]["height_mm"] > float(RESOLUTION) and
                ref["counterexample_interior_0p125_mm"]["source"]["source_triangle"] ==
                ref["old_strict_negative_node"]["source"]["source_triangle"] == ref["center"]["source"]["source_triangle"],
                "archived same-face reference counterexample did not reproduce")
        require(target["nasal_half_maximum"]["location"] == ["interior"]
                and target["interior_peak"]["status"] == "verified_at_maximum",
                "true target interior maximum did not reproduce")
    result = {"contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "control": CONTROL, "source_intake": pin(sealed055),
              "profile_registration": sources["profile_registration"], "registration_dossier": sources["dossier"],
              "native_sources": sources["stages"], "registered_geometry_camera": reg.camera,
              "scope": {"closed_nasal_half_mm": [-3.5, 0], "own_7mm_chord_sources": [-3.5, 3.5],
                        "positive_axis": "toward_temple", "height_axis": "outward_above_own_chord",
                        "documented_resolution_mm": float(RESOLUTION),
                        "limits": "First-layer continuity is exact along the front native cut. Own angled visibility is independently sampled at each span midpoint and at the claimed points. Interpret relief along this registered section only."},
              "sections": data, "analytic_controls": mathematics(), "wall_ns": perf_counter_ns() - started}
    out.mkdir(parents=True, exist_ok=True)
    put(out / "SECTION_TRUTH_001.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "geometry")
    freeze(parser.parse_args().out)
