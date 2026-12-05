"""Bounded cross-view shoulder proof using one current point per merged item."""
from collections import Counter, defaultdict, deque
from math import cos, floor, pi, sin
from time import perf_counter_ns

import numpy as np

import domain


POLICY = {
    "merged_limit": 48,
    "registered_view_limit": 8,
    "fresh_rank_ray_limit": 864,
    "local_face_limit": 4096,
    "local_edge_hops": 24,
    "local_extent_m": 0.045,
    "shoulder_radius_m": 0.018,
    "shoulder_count": 8,
    "min_opposite_pairs": 3,
    "min_frontality": 0.45,
    "independent_angle_min_degrees": 32,
    "independent_angle_max_degrees": 100,
    "min_recess_lower_m": 0.0015,
    "noise_floor_m": 0.0004,
    "max_fit_residual_m": 0.0015,
    "radius_fraction_tolerance": 0.34,
    "max_center_pitch_m": 0.003,
    "covered_radius_m": 0.012,
    "max_fit_condition": 4.0,
}


def unit(vector):
    return vector / np.linalg.norm(vector)


def normal_and_basis(triangle, toward):
    n = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
    if not np.isfinite(n).all() or np.linalg.norm(n) <= 1e-15:
        return None
    n = unit(n)
    if np.dot(n, toward) < 0:
        n = -n
    basis = np.eye(3)[np.argmin(np.abs(n))]
    u = unit(basis - np.dot(n, basis) * n)
    return np.column_stack((u, np.cross(n, u), n))


def local_patch(world, faces, boxes, center, start):
    r = POLICY["local_extent_m"]
    lo, hi = boxes
    candidates = np.flatnonzero((lo <= center + r).all(axis=1) & (hi >= center - r).all(axis=1))
    if len(candidates) > POLICY["local_face_limit"]:
        return {}, len(candidates)
    inside = (np.abs(world - center) <= r).all(axis=1)
    edges = defaultdict(list)
    for index in candidates:
        a, b, c = map(int, faces[index])
        for v, w in ((a, b), (b, c), (c, a)):
            if v != w and inside[v] and inside[w]:
                edges[tuple(sorted((v, w)))].append(int(index))
    neighbors = defaultdict(list)
    for rows in edges.values():
        if len(rows) == 2 and rows[0] != rows[1]:
            a, b = rows
            neighbors[a].append(b)
            neighbors[b].append(a)
    paths = {start: [start]}
    pending = deque([start])
    while pending:
        i = pending.popleft()
        if len(paths[i]) > POLICY["local_edge_hops"]:
            continue
        for j in sorted(set(neighbors[i])):
            if j not in paths:
                paths[j] = [*paths[i], j]
                pending.append(j)
    return paths, len(candidates)


class RankRays:
    def __init__(self, optical):
        self.optical = optical
        self.rays = {}
        self.virtual_requests = 0

    def read(self, where):
        self.virtual_requests += 1
        if where not in self.rays:
            if len(self.rays) == POLICY["fresh_rank_ray_limit"]:
                return {"yaw": where[0], "pixel_rc": list(where[1:]), "status": "rank_exact_ray_limit"}
            self.rays[where] = self.optical.probe(*where, fresh=True)
        return dict(self.rays[where])


def pixel(view, point):
    rr, cc, d = map(float, view.project(point))
    if not np.isfinite([rr, cc, d]).all() or d < 0:
        return None
    r, c = floor(rr + .5), floor(cc + .5)
    return (r, c) if 0 <= r < view.height and 0 <= c < view.width else None


def compatible_center(record, hit, center, basis, paths, pitch, accuracy):
    if not domain.same_subject(record, hit):
        return hit["status"]
    if int(hit["triangle"]) not in paths:
        return "different_local_component"
    dx = (np.asarray(hit["xyz_world"]) - center) @ basis
    if np.linalg.norm(dx) > 1.65 * pitch + accuracy or abs(dx[2]) > .50 * pitch + accuracy:
        return "nearby_pixel_does_not_rehit_continuous_patch"
    return None


def shoulder_fit(samples, pitch):
    radius = POLICY["shoulder_radius_m"]
    active = {s["sector"]: s for s in samples if s["decision"] == "same_patch_shoulder"}
    pairs = [i for i in range(4) if i in active and i + 4 in active]
    result = {"opposite_pairs": pairs, "signed_depth_m": None, "uncertainty_m": None,
              "lower_m": None, "upper_m": None}
    if len(pairs) < POLICY["min_opposite_pairs"]:
        return {**result, "status": "unknown", "reason": "insufficient_opposite_shoulders"}
    used = [i for pair in pairs for i in (pair, pair + 4)]
    points = np.asarray([active[i]["tangent_xyz_m"] for i in used], dtype=np.float64)
    xx = np.column_stack((np.ones(len(used)), points[:, :2] / radius))
    coef, _, rank, singular = np.linalg.lstsq(xx, points[:, 2], rcond=None)
    if rank != 3 or singular[0] > POLICY["max_fit_condition"] * singular[-1]:
        return {**result, "status": "unknown", "reason": "ill_conditioned_shoulders"}
    residual = float(np.max(np.abs(xx @ coef - points[:, 2])))
    d = float(coef[0])
    u = max(POLICY["noise_floor_m"], residual, .25 * pitch)
    result.update(signed_depth_m=d, uncertainty_m=u, lower_m=d-u, upper_m=d+u,
                  slope_per_m=(coef[1:] / radius).tolist(), maximum_residual_m=residual,
                  fitted_sectors=used)
    if residual > POLICY["max_fit_residual_m"]:
        return {**result, "status": "unknown", "reason": "inconsistent_shoulder_plane"}
    if d-u >= POLICY["min_recess_lower_m"]:
        return {**result, "status": "positive", "reason": "signed_recess_with_opposite_shoulders"}
    if d+u <= -POLICY["min_recess_lower_m"]:
        return {**result, "status": "negative", "reason": "confirmed_bulge"}
    if abs(d)+u < POLICY["min_recess_lower_m"]:
        return {**result, "status": "negative", "reason": "confirmed_below_minimum_recess"}
    return {**result, "status": "unknown", "reason": "signed_depth_interval_touches_threshold"}


def one_view(record, rrays, yaw, view, center, basis, paths):
    where = pixel(view, center)
    result = {"yaw": yaw, "status": "unknown", "center": None, "rings": [], "signed_depth_m": None}
    if where is None:
        return {**result, "reason": "anchor_outside_registered_view"}
    toward = -np.asarray(view.ray(*where)[1])
    frontality = float(toward @ basis[:, 2])
    result.update(toward_camera=toward.tolist(), frontality=frontality)
    if frontality < POLICY["min_frontality"] or view.step > POLICY["max_center_pitch_m"]:
        return {**result, "reason": "opposed_grazing_or_insufficient_pitch"}
    hit = rrays.read((yaw, *where))
    result["center"] = hit
    invalid = compatible_center(record, hit, center, basis, paths, view.step, rrays.optical.accuracy)
    if invalid:
        return {**result, "reason": invalid}
    result["center_path"] = paths[int(hit["triangle"])]
    radius = POLICY["shoulder_radius_m"]
    samples = []
    used = {where}
    for sector in range(POLICY["shoulder_count"]):
        angle = sector * pi / 4
        delta = np.array([radius * cos(angle), radius * sin(angle)])
        p = pixel(view, center + basis[:, :2] @ delta)
        sample = {"sector": sector, "expected_tangent_xy_m": delta.tolist(), "pixel_rc": p, "first_layer": None}
        samples.append(sample)
        if p is None or p in used:
            sample["decision"] = "out_of_view_or_repeated_pixel"
            continue
        used.add(p)
        shoulder = rrays.read((yaw, *p))
        sample["first_layer"] = shoulder
        if not domain.same_subject(record, shoulder):
            sample["decision"] = shoulder["status"]
            continue
        tri = int(shoulder["triangle"])
        if tri not in paths:
            sample["decision"] = "different_local_component"
            continue
        d = (np.asarray(shoulder["xyz_world"]) - center) @ basis
        sample["tangent_xyz_m"] = d.tolist()
        if np.linalg.norm(d[:2] - delta) > radius * POLICY["radius_fraction_tolerance"]:
            sample["decision"] = "shoulder_crosses_geometric_boundary"
            continue
        sample.update(decision="same_patch_shoulder", path=paths[tri])
    result["rings"] = [{"radius_m": radius, "samples": samples}]
    return {**result, **shoulder_fit(samples, view.step)}


def corroboration(views):
    positive = [v for v in views if v["status"] == "positive"]
    negative = [v for v in views if v["status"] == "negative"]
    votes = []
    for i, a in enumerate(positive):
        for b in positive[i+1:]:
            d = float(np.clip(np.dot(a["toward_camera"], b["toward_camera"]), -1., 1.))
            angle = float(np.degrees(np.arccos(d)))
            if not POLICY["independent_angle_min_degrees"] <= angle <= POLICY["independent_angle_max_degrees"]:
                continue
            if max(a["lower_m"], b["lower_m"]) > min(a["upper_m"], b["upper_m"]):
                continue
            votes.append((min(a["lower_m"], b["lower_m"]), a["yaw"], b["yaw"], angle))
    if positive and negative:
        return "unknown", "certified_views_disagree", None
    if votes:
        best = min(votes, key=lambda row: (-row[0], row[1], row[2]))
        return "eligible", "two_independent_consistent_views", best
    if negative and not positive:
        return "negative", "no_positive_with_certified_negative", None
    return "unknown", "no_independent_consistent_recess_pair", None


def rank(record, stock, optical):
    started = perf_counter_ns()
    before = optical.work()["counts"]
    rrays = RankRays(optical)
    world, faces, _ = record["geometry"]
    triworld = world[faces]
    boxes = triworld.min(axis=1), triworld.max(axis=1)
    opened = stock["simulated_opens"]
    opened_keys = [row["key"] for row in opened]
    footprint = [x["hit"] for x in domain.first_two_witnesses(stock)]
    proposals = stock["merged"]
    domain.require(len(optical.views) <= POLICY["registered_view_limit"], "unexpected registered view count")
    result = []
    for i, region in enumerate(proposals):
        ordinal = int(region["ordinal"])
        entry = {"original_ordinal": ordinal, "key": region["key"], "rank": None,
                 "anchor": None, "views": [], "status": "unknown"}
        result.append(entry)
        if region["key"] in opened_keys:
            entry.update(status="already_opened", reason="same_archived_opened_region")
            continue
        if i >= POLICY["merged_limit"]:
            entry["reason"] = "merged_item_limit"
            continue
        source = next((p for p in region["witnesses"] if domain.same_subject(record, p)), None)
        if source is None:
            entry["reason"] = "no_archived_direct_bound_representative"
            continue
        yaw, row, col = domain.address(source)
        actual = rrays.read((yaw, row, col))
        entry["anchor_attempt"] = actual
        if (not domain.same_subject(record, actual) or actual["triangle"] != source["triangle"]
                or np.linalg.norm(np.asarray(actual["xyz_world"])-source["xyz_world"]) > optical.accuracy):
            entry["reason"] = "original_anchor_no_longer_verified"
            continue
        entry["anchor"] = actual
        point = np.asarray(actual["xyz_world"], dtype=np.float64)
        start = int(actual["triangle"])
        view = optical.views[yaw]
        basis = normal_and_basis(triworld[start], -np.asarray(view.ray(row, col)[1]))
        if basis is None:
            entry["reason"] = "degenerate_anchor_normal"
            continue
        paths, local_count = local_patch(world, faces, boxes, point, start)
        entry.update(local_faces=local_count, path_count=len(paths), tangent_basis=basis.tolist())
        if not paths:
            entry["reason"] = "local_topology_face_limit"
            continue
        if any(w["triangle"] in paths and np.linalg.norm(point - w["xyz_world"]) <= POLICY["covered_radius_m"]
               for w in footprint):
            entry.update(status="already_opened", reason="verified_cover_of_archived_opened_patch")
            continue
        entry["views"] = [one_view(record, rrays, k, v, point, basis, paths)
                          for k, v in sorted(optical.views.items())]
        status, reason, pair = corroboration(entry["views"])
        entry.update(status=status, reason=reason, corroboration=pair)
        if pair is not None:
            entry["reference"] = next(v["center"] for v in entry["views"] if v["yaw"] == pair[1])
    eligible = sorted((r for r in result if r["status"] == "eligible"),
                      key=lambda row: (-row["corroboration"][0], row["original_ordinal"],
                                       *domain.address(row["reference"])))
    for i, row in enumerate(eligible, 1):
        row["rank"] = i
    return {"method": "same_current_anchor_physical_opposite_shoulder_proof", "policy": POLICY,
            "items": result, "eligible_ordinals": [r["original_ordinal"] for r in eligible],
            "selected": ({"reference": eligible[0]["reference"], "original_ordinal": eligible[0]["original_ordinal"],
                          "key": eligible[0]["key"], "reason": "qualified_cross_view_recess"}
                         if eligible else None),
            "held_out_addresses": sorted(rrays.rays),
            "work": {"rank_unique_addresses": len(rrays.rays), "rank_requested_addresses": rrays.virtual_requests,
                     "actual_optical": domain.phase_work(optical, before),
                     "item_statuses": dict(Counter(item["status"] for item in result)),
                     "elapsed_ns": perf_counter_ns() - started}}
