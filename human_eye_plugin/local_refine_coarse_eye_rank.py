"""Shared deterministic preparation and bounded local ranking for rough under-eye reads."""
from __future__ import annotations

from math import isfinite
from time import perf_counter_ns

import numpy as np


FEATURES = ("corner_departure", "corner_excess", "local_inward", "broad_inward",
            "local_fit_quality", "broad_fit_quality")
SCALES = np.array([18., 12., .28, .35, 1., 1.])
MAX_REGIONS = 3
AREA_LIMIT = .25
MAX_SAMPLES = 6000
REGULARIZATION = .08


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-20)


def _angle(a, b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=-1), np.sum(a*b, axis=-1)))


def _corner_departure(points, triangles, normals, materials, selected_slots):
    xyz = points[triangles]
    edges = xyz[:, [1, 2, 0]] - xyz
    face_normals = unit(np.cross(edges[:, 0], -edges[:, 2]))
    theta = np.radians(_angle(unit(edges), unit(-edges[:, [2, 0, 1]])))
    departures = np.zeros(len(triangles))
    for slot in sorted(selected_slots):
        active = materials == slot
        physical = np.zeros_like(points)
        for corner in range(3):
            np.add.at(physical, triangles[active, corner],
                      face_normals[active] * theta[active, corner, None])
        same_slot = unit(physical)
        direction = unit(normals[active])
        valid = np.linalg.norm(direction, axis=2) > .99
        differences = np.where(valid, _angle(same_slot[triangles[active]], direction), 0.)
        departures[active] = np.max(differences, axis=1)
    return face_normals, departures


def _links(triangles):
    owners = {}
    links = [set() for _ in triangles]
    for number, corners in enumerate(triangles.tolist()):
        for i in range(3):
            key = tuple(sorted((corners[i], corners[(i+1) % 3])))
            incident = owners.setdefault(key, [])
            # Refuse connectivity across high-incidence nonmanifold edges.
            incident.append(number)
    for members in owners.values():
        if len(members) == 2:
            a, b = members
            links[a].add(b)
            links[b].add(a)
    return links


def _plane_fit(ring, scale, near, far):
    """Fit the visible outer samples in the local tangent frame, not the center."""
    if len(ring) < 12:
        return None
    u, v, z = ring.T
    r = np.hypot(u, v)
    ok = (r >= near*scale) & (r <= far*scale)
    if int(ok.sum()) < 12:
        return None
    u, v, z = u[ok]/scale, v[ok]/scale, z[ok]
    azimuths = np.floor((np.arctan2(v, u) + np.pi) / (np.pi / 2)).astype(int) % 4
    if len(set(azimuths.tolist())) < 3:
        return None
    x = np.column_stack([np.ones_like(u), u, v, u*u, u*v, v*v])
    try:
        fitted, _, rank, sv = np.linalg.lstsq(x, z, rcond=1e-6)
        if rank < 6 or sv[-1] < .001 * sv[0]:
            return None
        for _ in range(2):
            residual = z - x @ fitted
            scale_z = max(.045, 1.4826*float(np.median(np.abs(residual))))
            weight = np.sqrt(np.minimum(1., 2.5*scale_z / np.maximum(np.abs(residual), 1e-12)))
            fitted = np.linalg.lstsq(x*weight[:, None], z*weight, rcond=1e-6)[0]
    except np.linalg.LinAlgError:
        return None
    return {"inward_mm": float(fitted[0]), "residual_mm": float(np.quantile(np.abs(z-x @ fitted), .8)),
            "samples": len(z), "quadrants": len(set(azimuths.tolist())), "radius_mm": far*scale}


def _feature_vector(signal):
    local, broad = signal["local_support"], signal["broad_support"]
    lst = [signal["actual_corner_departure_deg"], signal["local_corner_departure_excess_deg"],
           0. if local is None else max(0., local["inward_mm"]-local["residual_mm"]),
           0. if broad is None else max(0., broad["inward_mm"]-broad["residual_mm"]),
           float(local is not None), float(broad is not None)]
    return np.minimum(4., np.asarray(lst) / SCALES)


def _public_signal(actual, extra, local, broad):
    shape = [x for x in (local,broad) if x is not None]
    shape_supports = len(shape) == 2 and all(
        x["inward_mm"] >= max(.12, 2.5*x["residual_mm"]) for x in shape)
    normal_supports = actual >= 36. and extra >= 8.
    supported = []
    if shape_supports:
        supported.append("local_shape_residual")
    if normal_supports:
        supported.append("resolved_shading_direction_difference")
    return {"actual_corner_departure_deg": actual, "local_corner_departure_excess_deg": extra,
            "local_support": local, "broad_support": broad, "supported_observations": supported,
            "cause": "unresolved", "lighting_material_separation": "not_measured_by_mesh",
            "localized_defect_confirmed": False}


def prepare_eye(snapshot):
    """Use only current-snapshot physical quantities. Produce one exact input for A and B."""
    start = perf_counter_ns()
    points = np.asarray(snapshot["points_world_mm"], dtype=np.float64)
    triangles = np.asarray(snapshot["triangles"], dtype=np.int64)
    material = np.asarray(snapshot["material_index"], dtype=np.int64)
    normals = np.asarray(snapshot["triangle_corner_normals_world"], dtype=np.float64)
    pixels = np.asarray(snapshot["screen_xy"], dtype=np.float64)
    seeds = snapshot["seeds"]
    _require(points.ndim == 2 and points.shape[1] == 3 and triangles.ndim == 2 and triangles.shape[1] == 3
             and material.shape == (len(triangles),) and normals.shape == (len(triangles), 3, 3)
             and pixels.shape == (len(points), 2) and len(seeds) <= MAX_SAMPLES
             and np.isfinite(points).all() and np.isfinite(normals).all() and np.isfinite(pixels).all()
             and (triangles >= 0).all() and (triangles < len(points)).all(), "coarse_eye_snapshot_limits_or_indices")
    validated = {}
    for seed in seeds:
        row = seed["row"]
        area = seed.get("area_px2")
        _require(type(row) is int and 0 <= row < len(triangles) and row not in validated
                 and seed["side"] in ("screen_left", "screen_right") and isinstance(area, (float,int))
                 and isfinite(area) and area > 0 and isinstance(seed["eye_width_mm"], (float,int))
                 and isfinite(seed["eye_width_mm"]) and seed["eye_width_mm"] > 0,
                 "coarse_eye_seed_identity_or_units")
        validated[row] = dict(seed)
    front = [row for row, seed in validated.items() if seed["front_visible"] is True]
    total_area = sum(float(validated[x]["area_px2"]) for x in front)
    live = [row for row in front if validated[row]["oblique_visible"] is True]
    result = {"rows": [], "screen_area_px2": total_area, "visible_front_rows": len(front),
              "double_view_rows": len(live), "double_view_area_px2": sum(float(validated[x]["area_px2"]) for x in live),
              "feature_names": list(FEATURES), "geometry": "paired native front and oblique observations",
              "plane_depth_estimator": "two visible local quadratic rings with at least 12 samples and three quadrants"}
    if not live:
        return {**result,"feature_wall_ns": perf_counter_ns()-start}
    actual, scoring = _corner_departure(points, triangles, normals, material, set(material[live]))
    centers = points[triangles[live]].mean(axis=1)
    base = [
        {**validated[row], "index": i, "material": int(material[row]), "nearby": set(),
         "center_mm": centers[i].tolist(),
         "display_pixel": validated[row].get("first_hit_px", pixels[triangles[row]].mean(axis=0).tolist())}
        for i, row in enumerate(live)]
    neighbors = _links(triangles[live])
    slots = material[live]
    visible_normals = actual[live]
    visible_departure = scoring[live]
    sides = np.asarray([row["side"] for row in base])
    for item, touching in zip(base,neighbors,strict=True):
        i, row = item["index"], item["row"]
        delta = centers-centers[i]
        range_mm = item["eye_width_mm"]
        distance = np.linalg.norm(delta, axis=1)
        same = (slots == slots[i]) & (sides == sides[i]) & (distance > 1e-8)
        sample = same & (distance <= .29 * range_mm) & (np.einsum("ij,j->i", visible_normals, actual[row]) >= .65)
        reference = np.eye(3)[int(np.argmin(np.abs(actual[row])))]
        tangent = unit(np.cross(actual[row], reference))
        basis = np.stack([tangent, np.cross(actual[row], tangent), actual[row]])
        ring = delta[sample] @ basis.T
        local = _plane_fit(ring, range_mm, .055, .155)
        broad = _plane_fit(ring, range_mm, .085, .275)
        near = same & (distance <= .17 * range_mm)
        departure = float(scoring[row])
        excess = float(max(0., departure - np.median(visible_departure[near]))) if near.sum() >= 5 else 0.
        evidence = _public_signal(departure, excess, local, broad)
        item["evidence"], item["features"] = evidence, _feature_vector(evidence).tolist()
        item["nearby"] = sorted(other for other in touching if same[other])
    return {**result, "rows":base, "feature_wall_ns":perf_counter_ns()-start}


def fit_eye_weights(packets):
    """Fixed small ridge readout. Labels are permitted here only for the development inputs."""
    count = len(FEATURES)+1
    xx, xy = np.zeros((2,count,count)), np.zeros((2,count))
    positive = np.zeros(2,dtype=np.int64)
    negative = np.zeros(2,dtype=np.int64)
    cases = np.zeros(2,dtype=np.int64)
    for values, labels in packets:
        labels = np.asarray(labels,dtype=bool)
        x = np.c_[np.ones(len(values)),np.asarray(values).reshape(-1,count-1)]
        _require(labels.shape == (len(x),2), "coarse_eye_development_labels_mismatch")
        for column in range(2):
            symbol = labels[:,column]
            for active, sign in ((symbol,1.),(~symbol,-1.)):
                selected = x[active]
                if len(selected):
                    weight = .5/len(selected)
                    xx[column] += weight * selected.T @ selected
                    xy[column] += weight * sign * selected.sum(axis=0)
            positive[column] += int(symbol.sum())
            negative[column] += len(symbol) - int(symbol.sum())
            cases[column] += int(bool(len(symbol)))
    _require((positive >= 8).all() and (negative >= 8).all() and (cases >= 3).all(),
             "coarse_eye_too_few_development_labels")
    prior = np.eye(count)*REGULARIZATION
    prior[0,0] = .001
    weights = np.stack([np.linalg.solve(a+prior,b) for a,b in zip(xx,xy,strict=True)])
    return {"schema":"coarse-eye-linear-ridge-v1","feature_names":list(FEATURES),"weights":weights.tolist(),
            "development_rows_by_layer":{"positive":positive.tolist(),"negative":negative.tolist()},
            "regularization":REGULARIZATION,"parameter_count":int(weights.size)}


def _priority(rows, weights):
    values = np.asarray([item["features"] for item in rows])
    if weights is None:
        shading = .50*values[:,0] + .50*values[:,1]
        shape = .57*values[:,2] + .43*values[:,3]
        labels = np.column_stack((shape,shading))
    else:
        coefficients = np.asarray(weights["weights"],dtype=float)
        _require(weights["schema"] == "coarse-eye-linear-ridge-v1" and weights["feature_names"] == list(FEATURES)
                 and coefficients.shape == (2,len(FEATURES)+1) and np.isfinite(coefficients).all(),
                 "coarse_eye_ranker_schema_or_scale_mismatch")
        labels = np.c_[np.ones(len(values)),values] @ coefficients.T
    return labels, np.max(labels,axis=1)


def rank_prepared(prepared, weights=None):
    """Pick disjoint connected areas under the shared visible projected area allowance."""
    started = perf_counter_ns()
    rows = prepared["rows"]
    total = prepared["screen_area_px2"]
    limit = total*AREA_LIMIT
    remaining = limit
    occupied = set()
    patches = []
    if rows:
        labels, score = _priority(rows,weights)
        ordered = sorted(range(len(rows)),key=lambda i:(-float(score[i]),rows[i]["row"]))
        centers = np.asarray([row["center_mm"] for row in rows])
        for index in ordered:
            seed = rows[index]
            if len(patches) == MAX_REGIONS:
                break
            if index in occupied or seed["area_px2"] > remaining or any(
                    np.linalg.norm(centers[index]-centers[old]) < .20 * seed["eye_width_mm"]
                    for old in (p["_seed"] for p in patches)):
                continue
            maximum = min(remaining,max(seed["area_px2"],limit/MAX_REGIONS))
            visited, frontier, selected = set(), {index}, []
            used = 0.
            while frontier:
                current = min(frontier,key=lambda i:(float(np.linalg.norm(centers[index]-centers[i])),-float(score[i]),i))
                frontier.remove(current)
                visited.add(current)
                face = rows[current]
                if (current in occupied or face["area_px2"]+used > maximum or
                        np.linalg.norm(centers[current]-centers[index]) > .20 * seed["eye_width_mm"]):
                    continue
                selected.append(current)
                used += face["area_px2"]
                frontier.update(set(face["nearby"])-visited-occupied)
            if not selected:
                continue
            occupied.update(selected)
            remaining -= used
            evidence = seed["evidence"]
            patches.append({"_seed":index,"source_triangle":seed["row"],"source_polygon":seed.get("source_polygon"),
                "side":seed["side"],"first_hit_px":seed["display_pixel"],"hit_world_mm":seed.get("hit_world_mm",seed["center_mm"]),
                "material_slot":seed["material"],"eye_width_mm":seed["eye_width_mm"],
                "two_view":"verified_sampled_native_triangle", "patch_faces":[rows[i]["row"] for i in selected],
                "area_px2":used,"rank_score":float(score[index]),"rank_layer_priorities": {
                    "local_shape":float(labels[index,0]),"shading_direction":float(labels[index,1])},
                "protection": "includes_protected_or_boundary_observations" if any(
                    rows[i].get("protected") for i in selected) else "read_only_local_observation",
                "evidence":evidence,"write_permission":False})
    for region in patches:
        del region["_seed"]
    return {"candidates":patches,"rule":"physical_fixed_weights" if weights is None else "development_ridge_same_features",
            "native_candidate_count":len(rows),"front_visible_rows":prepared["visible_front_rows"],
            "paired_visible_rows":prepared["double_view_rows"],"front_visible_area_px2":total,
            "paired_visible_area_px2":prepared["double_view_area_px2"],"area_limit_px2":limit,
            "selected_area_px2":limit-remaining,"views":"world camera first hits",
            "area_budget":{"permitted_px2":limit, "allocated_px2":limit-remaining, "visible_skin_px2":total,
                           "max_regions":MAX_REGIONS, "max_fraction":AREA_LIMIT},
            "area_measure":"projected sampled front-skin cell mass","ranking_wall_ns":perf_counter_ns()-started,
            "feature_wall_ns":prepared["feature_wall_ns"],"colors_or_reference_used":False,"write_permission":False}


def rank_eye(snapshot, *, weights=None):
    return rank_prepared(prepare_eye(snapshot),weights)
