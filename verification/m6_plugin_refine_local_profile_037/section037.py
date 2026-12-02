"""Exact independent cross-sections from the scene actually reopened in Blender."""
from __future__ import annotations

import argparse
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from native037 import load, load_snapshot, receipt, write


def _q(v):
    return Fraction(float(v))


def _sample(affine, t):
    left, right, a, b, *_ = affine
    return a if left == right else a + (b - a) * ((t - left) / (right - left))


def _plane_cut(world, triangles, basis, bounds, owner):
    cut = []
    ambiguous = []
    tangent, across, out = basis.T
    xy = world @ basis
    xy_tri = xy[triangles]
    lo = np.nextafter(np.array([float(bounds[0]), float(bounds[2])]), -np.inf)
    hi = np.nextafter(np.array([float(bounds[1]), float(bounds[2])]), np.inf)
    select = (xy_tri[:, :, :2].min(axis=1) <= hi).all(axis=1)
    select &= (xy_tri[:, :, :2].max(axis=1) >= lo).all(axis=1)
    for face in np.flatnonzero(select):
        tri = [list(map(_q, vertex)) for vertex in xy_tri[face]]
        if all(row[1] == bounds[2] for row in tri):
            ambiguous.append({"owner": owner, "triangle": int(face), "reason": "triangle_in_cut_plane"})
            continue
        crossings = set()
        for i, j in ((0, 1), (1, 2), (2, 0)):
            pa, pb = tri[i], tri[j]
            da, db = pa[1] - bounds[2], pb[1] - bounds[2]
            if da == 0:
                crossings.add((pa[0], pa[2]))
            if db == 0:
                crossings.add((pb[0], pb[2]))
            if da * db < 0:
                ratio = da / (da - db)
                crossings.add((pa[0] + ratio * (pb[0] - pa[0]), pa[2] + ratio * (pb[2] - pa[2])))
        if not crossings:
            continue
        left, right = min(crossings), max(crossings)
        if right[0] < bounds[0] or left[0] > bounds[1]:
            continue
        if left[0] == right[0] and left != right:
            ambiguous.append({"owner": owner, "triangle": int(face), "reason": "edge_on_at_section"})
            continue
        # Keep singleton vertex contacts. They may reveal an unrelated
        # layer at an event even though no open interval belongs to it.
        cut.append((left[0], right[0], left[1], right[1], owner, int(face)))
    return cut, ambiguous


def _front(cuts, at):
    active = [(entry, _sample(entry, at)) for entry in cuts if entry[0] <= at <= entry[1]]
    if not active:
        return (), None
    front = max(height for _, height in active)
    return tuple(entry for entry, height in active if height == front), front


def _linear(entry):
    left, right, a, b, *_ = entry
    if left == right:
        return None
    slope = (b - a) / (right - left)
    return a - left * slope, slope


def _weights(world_tri, point, tangent, transverse):
    p, q, r = [[_q(np.dot(vertex, axis)) for axis in (tangent, transverse)] for vertex in world_tri]
    a, b = q[0] - p[0], r[0] - p[0]
    c, d = q[1] - p[1], r[1] - p[1]
    x, y = point[0] - p[0], point[1] - p[1]
    det = a * d - b * c
    assert det
    beta, gamma = (d * x - b * y) / det, (a * y - c * x) / det
    return (1 - beta - gamma, beta, gamma)


def profile(data, case, anchor, axis, radius_fraction):
    registration = case["registration"]
    subject = data["subject"]
    triangles = subject["triangles"]
    allowed = set(registration["transition_vertices"])
    hard = set().union(*map(set, registration["hard_regions"].values()))
    source_index = registration["source_triangle"]
    source_material = subject["material_slots"][source_index]
    tangent = np.asarray(case["right"] if axis == "horizontal" else case["up"])
    transverse = np.asarray(case["up"] if axis == "horizontal" else case["right"])
    outward = np.asarray(case["outward"])
    basis = np.column_stack((tangent, transverse, outward))
    center = sum(_q(t) * v for t, v in zip(tangent, anchor, strict=True))
    transverse_center = sum(_q(t) * v for t, v in zip(transverse, anchor, strict=True))
    half = Fraction(str(registration["max_radius_m"])) * Fraction(str(radius_fraction)) / Fraction(str(registration["units_m"]))
    bounds = (center - half, center + half, transverse_center)
    scale_mm = registration["units_m"] * 1000
    cuts = []
    ambiguities = []
    for owner, mesh in (("subject", subject), *data["occluders"].items()):
        result, failures = _plane_cut(mesh["world"], mesh["triangles"], basis, bounds, owner)
        cuts += result
        ambiguities += failures
    if ambiguities:
        return {"status": "unknown", "reason": "edge_on_or_in_plane_native_surface", "first": ambiguities[0]}
    stops = {bounds[0], center, bounds[1]}
    source_bounds = sorted({max(bounds[0], x[0]) for x in cuts} | {min(bounds[1], x[1]) for x in cuts})
    stops.update(source_bounds)
    for first, second in combinations(cuts, 2):
        if (a := _linear(first)) is None or (b := _linear(second)) is None or a[1] == b[1]:
            continue
        crossing = (b[0] - a[0]) / (a[1] - b[1])
        if max(bounds[0], first[0], second[0]) <= crossing <= min(bounds[1], first[1], second[1]):
            stops.add(crossing)
    stops = sorted(stops)

    def admitted(entry, at):
        owner, face = entry[-2:]
        if owner != "subject":
            return {"reason": "unregistered_foremost_surface", "owner": owner, "triangle": face}
        ids = set(triangles[face].tolist())
        material_changed = bool(subject["material_slots"][face] != source_material)
        if ids & hard or not ids <= allowed or material_changed:
            return {"reason": "unconfirmed_source_face", "owner": owner, "triangle": face,
                    "inside_scope": ids <= allowed, "hard_protection": bool(ids & hard),
                    "matches_material": not material_changed, "pixel_line_offset_mm": float(at-center)*scale_mm}
        return None

    intervals = []
    for first, second in zip(stops[:-1], stops[1:], strict=True):
        at = (first + second) / 2
        fronts, z = _front(cuts, at)
        if len(fronts) != 1:
            return {"status": "unknown", "reason": "absent_or_ambiguous_open_span_first_layer",
                    "offset_mm": float(at-center)*scale_mm}
        entry = fronts[0]
        if issue := admitted(entry, at):
            return {"status": "unknown", **issue}
        for endpoint in (first, second):
            ties, value = _front(cuts, endpoint)
            ids = set(triangles[entry[-1]].tolist())
            for tie in ties:
                if issue := admitted(tie, endpoint):
                    return {"status": "unknown", **issue}
                if not ids.intersection(triangles[tie[-1]].tolist()):
                    return {"status": "unknown", "reason": "unrelated_equal_depth_surfaces"}
            if _sample(entry, endpoint) != value:
                return {"status": "unknown", "reason": "first_surface_discontinuous_at_natural_event"}
        if intervals and entry[-1] != intervals[-1][2][-1]:
            previous = intervals[-1][2]
            sharing = set(triangles[entry[-1]].tolist()) & set(triangles[previous[-1]].tolist())
            if len(sharing) != 2 or _sample(entry, first) != _sample(previous, first):
                return {"status": "unknown", "reason": "nonadjacent_or_noncontinuous_source_span"}
        intervals.append((first, second, entry))

    location = [bounds[0], center, bounds[1]]
    marks = [_front(cuts, point) for point in location]
    if any(len(winners) != 1 for winners, _ in marks):
        return {"status": "unknown", "reason": "unproved_unique_ends_or_center"}
    if marks[1][0][0][-1] != source_index:
        return {"status": "unknown", "reason": "center_not_registered_native_triangle"}
    xyz = lambda t, h: (float(t) * tangent + float(transverse_center) * transverse + float(h) * outward).tolist()
    left, mid, right = [height for _, height in marks]
    chord = lambda t: left + (right - left) * ((t - bounds[0]) / (bounds[1] - bounds[0]))
    heights = [(t, _front(cuts, t)[1]) for t in stops]
    residual = [height - chord(t) for t, height in heights]
    trough = min(range(len(heights)), key=lambda k: (residual[k], heights[k][0]))
    low_t, low_z = heights[trough]
    landmark_names = ["left", "center", "right", "minimum"]
    landmark_parameters = location + [low_t]
    landmarks = {}
    for name, at in zip(landmark_names, landmark_parameters, strict=True):
        tops, z = _front(cuts, at)
        faces = [item[-1] for item in tops]
        landmarks[name] = {"offset_mm": float(at-center)*scale_mm, "world": xyz(at, z),
                          "native_triangles": faces, "native_polygons": sorted(set(subject["polygons"][faces].tolist())),
                          "barycentric": [list(map(float, _weights(subject["world"][triangles[face]],
                                            (at, transverse_center), tangent, transverse))) for face in faces]}
    minimum_relative = float(residual[trough])*scale_mm
    record = {"status": "measured", "distance_centre_to_own_chord_mm": float((left+right)/2-mid)*scale_mm,
              "minimum_relative_height_mm": minimum_relative, "minimum_location_offset_mm": float(low_t-center)*scale_mm,
              "profile_vs_own_chord_mm": [[float(t-center)*scale_mm, float(gap)*scale_mm]
                                         for (t, _), gap in zip(heights, residual, strict=True)],
              "actual_foremost_affine_spans": len(intervals),
              "span_witnesses": [{"offset_bounds_mm": [float(t-center)*scale_mm for t in (l, r)],
                                    "midpoint_world": xyz((l+r)/2, _sample(item, (l+r)/2)),
                                    "native_triangle": item[-1], "native_polygon": int(subject["polygons"][item[-1]])}
                                   for l, r, item in intervals],
              "native_faces_in_order": list(dict.fromkeys(row[-1][-1] for row in intervals)),
              "landmarks": landmarks, "native_objects_examined": ["subject", *data["occluders"]]}
    return record, (intervals, basis, transverse_center, scale_mm)


def _mat_drift(old, current, before_section, after_section):
    a, basis, y, scale = before_section
    b, *_ = after_section
    tangent, transverse, outward = basis.T
    worst = 0.
    for (lo_a, hi_a, item_a), (lo_b, hi_b, item_b) in ((l, r) for l in a for r in b):
        low, high = max(lo_a, lo_b), min(hi_a, hi_b)
        if low > high:
            continue
        triangle_a = old["triangles"][item_a[-1]]
        triangle_b = current["triangles"][item_b[-1]]
        for at in (low, high):
            weights_old = np.array(list(map(float, _weights(old["world"][triangle_a], (at, y), tangent, transverse))))
            weights_current = np.array(list(map(float, _weights(current["world"][triangle_b],
                                                               (at, y), tangent, transverse))))
            material_delta = weights_current @ old["world"][triangle_b] - weights_old @ old["world"][triangle_a]
            # This is drift in the original surface material chart, not a
            # comparison of final projection coordinates (fixed by design).
            worst = max(worst, float(np.linalg.norm(material_delta))*scale)
    return worst


def measure_registered_anchor(before, registration):
    weights = list(map(_q, registration["barycentric"]))
    ids = registration["source_vertices"]
    anchor = [sum(w*_q(c) for w, c in zip(weights, col, strict=True))/sum(weights)
              for col in before["world"][ids].T]
    residual_mm = np.linalg.norm(np.array(list(map(float, anchor))) - np.asarray(registration["point_world"]))
    assert residual_mm * registration["units_m"] * 1000 <= .002
    return anchor


def real_panel_control(root, output, panel):
    config = load(root / "independent_freeze_001/CANDIDATE_INPUTS.json")["cases"]["wind"]
    source = load(panel)
    measured_panel = source["foreground_mesh"]
    rays = source["rays"]
    skin = config["registration"]["object_name"]
    assert source["same_topology_before_bind"] and source["registered_polygon"] == config["registration"]["source_polygon"]
    foreground = [r for r in rays if r["visible_top"] == measured_panel["name"]]
    assert len(foreground) == 1 and 0 < foreground[0]["offset_mm"] < 1.75
    assert all(r["visible_top"] == skin for r in rays if r["offset_mm"] in (-3.5, -1.75, 0., 1.75, 3.5))
    assert measured_panel["polygon"] == [0, 1, 2, 3]
    world = np.asarray(measured_panel["world_vertices"])
    assert len(world) == 4 and (world[:, 0] == world[0, 0]).all()
    layer = {"world": world, "triangles": np.array([[0, 1, 2], [0, 2, 3]])}
    stages = {name: load_snapshot(root / "independent_capture_001/wind" / name) for name in ("before", "subtle")}
    anchor = measure_registered_anchor(stages["before"]["subject"], config["registration"])
    results = {}
    for name, original in stages.items():
        assert not original["occluders"]
        tested = {"subject": original["subject"], "occluders": {measured_panel["name"]: layer}}
        results[name] = {}
        for axis in ("horizontal", "vertical"):
            for scale in config["scales"]:
                value = profile(tested, config, anchor, axis, scale["radius_fraction"])
                assert isinstance(value, dict) and value["status"] == "unknown"
                if axis == "horizontal":
                    assert value["reason"] == "unregistered_foremost_surface" and value["owner"] == measured_panel["name"]
                results[name][axis+"_"+scale["label"]] = value
    write(output, {"status": "pass", "measured_gui_foreground": receipt(panel),
          "screen_offset_covered_mm": foreground[0]["offset_mm"],
          "width_along_profile_mm": float(np.ptp(world[:, 1])) * config["registration"]["units_m"] * 1000,
          "control": "copied actual ordinary scene panel vertex positions into independently reopened native ray oracle",
          "stages": results})


def score(root, output, include_private_truth=False):
    started = perf_counter_ns()
    config = load(root / "independent_freeze_001" / "CANDIDATE_INPUTS.json")["cases"]
    results = {}
    for family, case in config.items():
        public = root / "independent_capture_001" / family
        states = {stage: load_snapshot(public / stage) for stage in case["stages"]}
        if family == "face" and include_private_truth:
            states["held_out_healthy"] = load_snapshot(root / "private_scoring_001/face/held_out_healthy")
        before = states["before"]["subject"]
        registration = case["registration"]
        anchor = measure_registered_anchor(before, registration)
        sheets = {}
        support = set(registration["transition_vertices"])
        hard = set().union(*map(set, registration["hard_regions"].values()))
        for stage, data in states.items():
            current = data["subject"]
            assert all(np.array_equal(before[key], current[key]) for key in ("triangles", "material_slots", "polygons", "triangle_loops", "matrix"))
            moved = set(np.flatnonzero(np.any(before["world"] != current["world"], axis=1)).tolist())
            if stage != "held_out_healthy":
                assert not moved & hard and moved <= support
            profiles = {}
            for axis in ("horizontal", "vertical"):
                for scale in case["scales"]:
                    label = axis + "_" + scale["label"]
                    p = profile(data, case, anchor, axis, scale["radius_fraction"])
                    profiles[label] = p if isinstance(p, tuple) else (p, None)
            sheets[stage] = {"profiles": profiles, "motion": {"moved": len(moved), "hard": len(moved & hard),
                            "outside_registration": len(moved-support),
                            "shape_difference_from_before": stage == "held_out_healthy"}}
        for stage, values in sheets.items():
            if stage == "before":
                continue
            for name, (value, downstream) in values["profiles"].items():
                old, upstream = sheets["before"]["profiles"][name]
                if downstream is None or upstream is None:
                    value["comparison_status"] = "unknown"
                    continue
                drift = _mat_drift(before, states[stage]["subject"], upstream, downstream)
                value["max_material_drift_in_continuous_line_mm"] = drift
                value["comparison_status"] = ("measured" if drift <= case["limits"]["material_drift_limit_mm"]
                                              else "unknown_material_drift")
                if value["comparison_status"] == "measured":
                    value["change_towards_own_chord_mm"] = old["distance_centre_to_own_chord_mm"] - value["distance_centre_to_own_chord_mm"]
                    value["minimum_relative_height_change_mm"] = value["minimum_relative_height_mm"] - old["minimum_relative_height_mm"]
                    endpoints_mm = np.array([value["landmarks"][k]["world"] for k in ("left", "right")])
                    endpoints_mm -= np.array([old["landmarks"][k]["world"] for k in ("left", "right")])
                    value["left_right_axial_motion_mm"] = (endpoints_mm @ np.asarray(case["outward"]) *
                                                           (registration["units_m"]*1000)).tolist()
        for values in sheets.values():
            values["profiles"] = {name: value for name, (value, _) in values["profiles"].items()}
        results[family] = {"fixed_layers": case["registration"]["object_name"], "pixel_axes": {k: case[k] for k in ("right", "up", "outward")},
                           "barycentric_original_anchor_world": list(map(float, anchor)), "units_m": registration["units_m"],
                           "depth_and_change_guard_mm": case["limits"], "stages": sheets}
    response = {"read_only": True, "candidate_received_healthy_reference": False,
                "includes_private_truth": include_private_truth, "cases": results, "wall_ns": perf_counter_ns()-started}
    write(output, response)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--private-truth", action="store_true")
    parser.add_argument("--real-panel", type=Path)
    arguments = parser.parse_args()
    if arguments.real_panel:
        real_panel_control(arguments.root, arguments.output, arguments.real_panel)
    else:
        score(arguments.root, arguments.output, arguments.private_truth)
