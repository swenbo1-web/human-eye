"""Bounded same-object local registration with an independent central holdout."""

from collections import Counter
from itertools import product
from math import cos, radians
from time import perf_counter_ns

import numpy as np


LIMITS = {"triangles": 160000, "vertices": 160000, "area_seeds": 640,
          "normal_transition_seeds": 240, "context_shortlist": 14,
          "retained_pairs": 16, "grid_entries": 1200000,
          "cells_per_face": 4096, "cells_per_ray": 64, "hash_faces_per_ray": 8192, "faces_per_ray": 768,
          "finite_rays": 96000, "held_pair_tests": 300}
THRESHOLDS = {"radii_m": [0.0175, 0.032], "ring_relief_m": 0.00028,
              "per_ring_support": 9, "patch_separation_radius": 1.65,
              "context_rmse_max_m": 0.00135, "context_p90_max_m": 0.00225,
              "context_normal_min": cos(radians(35)), "normal_field_min": cos(radians(58)),
              "context_ambiguity_margin_m": 0.00032, "clockwork_tie_precision_m": 1e-9,
              "local_multilayer_separation_m": 0.000035,
              "required_held_sites": 3, "residual_min_m": 0.003,
              "roundtrip_linear_error_m": 0.00045}


AZIMUTH = np.arange(12) * (np.pi / 6)
CIRCLE = np.column_stack((np.cos(AZIMUTH), np.sin(AZIMUTH)))
RINGS = np.vstack((0.56 * CIRCLE, 0.91 * CIRCLE))
CENTER_ANGLES = np.arange(8) * np.pi / 4 + np.pi / 16
HELD = np.vstack(([[0., 0.]], 0.23 * np.column_stack((np.cos(CENTER_ANGLES), np.sin(CENTER_ANGLES))),
                  0.37 * CIRCLE[1::3]))
MAPS = []
for mirror in (False, True):
    for rotation in range(12):
        ring = (rotation + (-1 if mirror else 1) * np.arange(12)) % 12
        MAPS.append((mirror, rotation, np.r_[ring, ring + 12]))
MAP_INDICES = np.asarray([m[2] for m in MAPS])


def _norm(value):
    return value / np.linalg.norm(value)


class _Surface:
    def __init__(self, triangles, normals, rows, work):
        self.triangles = triangles
        self.normals = normals
        self.rows = rows
        self.work = work
        self.width = 0.014
        self.grid = {}
        self.a = triangles[:, 0]
        self.u = triangles[:, 1] - self.a
        self.v = triangles[:, 2] - self.a
        self.face_min = triangles.min(axis=1) - 1e-10
        self.face_max = triangles.max(axis=1) + 1e-10
        low, high = self.bounds(self.face_min,self.face_max)
        extent = np.minimum(high - low + 1, LIMITS["cells_per_face"] + 1)
        count = np.prod(extent, axis=1)
        if count.max() > LIMITS["cells_per_face"] or count.sum() > LIMITS["grid_entries"]:
            raise OverflowError("local_index_budget")
        for local_face, (start, stop) in enumerate(zip(low, high, strict=True)):
            for cell in self.cells(start, stop):
                self.grid.setdefault(cell, []).append(local_face)
        work.update(grid_entries=int(count.sum()), grid_cells=len(self.grid))

    def bounds(self, low, high):
        return (np.floor((low - 1e-10) / self.width).astype(np.int64),
                np.floor((high + 1e-10) / self.width).astype(np.int64))

    @staticmethod
    def cells(low, high):
        return product(*(range(int(a), int(b) + 1) for a, b in zip(low, high, strict=True)))

    def shoot(self, site, direction, half):
        if self.work["finite_rays"] >= LIMITS["finite_rays"]:
            self.work["denied_rays"] += 1
            return None
        self.work["finite_rays"] += 1
        start, stop = site - direction * half, site + direction * half
        lo, hi = self.bounds(np.minimum(start, stop), np.maximum(start, stop))
        if np.prod(hi - lo + 1) > LIMITS["cells_per_ray"]:
            self.work["ray_cell_limit"] += 1
            return None
        potential = set()
        for cell in self.cells(lo, hi):
            potential.update(self.grid.get(cell, ()))
            if len(potential) > LIMITS["hash_faces_per_ray"]:
                self.work["ray_hash_face_limit"] += 1
                return None
        if not potential:
            return None
        ix = np.asarray(sorted(potential), dtype=np.intp)
        self.work["ray_indexed_boxes_checked"] += len(ix)
        low, high = self.face_min[ix], self.face_max[ix]
        moving = np.abs(direction) > 1e-15
        aligned = np.all((site[~moving] >= low[:,~moving]) & (site[~moving] <= high[:,~moving]),axis=1)
        t0 = (low[:,moving] - site[moving]) / direction[moving]
        t1 = (high[:,moving] - site[moving]) / direction[moving]
        enters = np.maximum(-half,np.max(np.minimum(t0,t1),axis=1))
        exits = np.minimum(half,np.min(np.maximum(t0,t1),axis=1))
        ix = ix[aligned & (enters <= exits + 1e-10)]
        if not len(ix):
            return None
        if len(ix) > LIMITS["faces_per_ray"]:
            self.work["ray_face_limit"] += 1
            return None
        self.work["ray_triangle_tests"] += len(ix)
        d = np.cross(direction, self.v[ix])
        den = np.einsum("ij,ij->i", self.u[ix], d)
        good = np.abs(den) > 1e-15
        ix, d, den = ix[good], d[good], den[good]
        offset = site - self.a[ix]
        alpha = np.einsum("ij,ij->i", offset, d) / den
        cross = np.cross(offset, self.u[ix])
        beta = cross @ direction / den
        z = np.einsum("ij,ij->i", self.v[ix], cross) / den
        hit = ((alpha >= -1e-10) & (beta >= -1e-10) & (alpha + beta <= 1 + 1e-10)
               & (np.abs(z) <= half + 1e-10))
        if not hit.any():
            return None
        ix, z = ix[hit], z[hit]
        if np.ptp(z) > THRESHOLDS["local_multilayer_separation_m"]:
            self.work["ambiguous_multilayer_probe"] += 1
            return None
        first = np.lexsort((self.rows[ix], np.abs(z)))[0]
        row, distance = ix[first], float(z[first])
        if np.any(self.normals[ix] @ self.normals[row] < THRESHOLDS["context_normal_min"]):
            self.work["ambiguous_fold_probe"] += 1
            return None
        return site + direction * distance, int(self.rows[row]), distance, self.normals[row]


def _seeds(world, faces, surface, areas):
    count = LIMITS["area_seeds"]
    cumulative = np.cumsum(areas)
    order = np.searchsorted(cumulative, (np.arange(count) + .5) / count * cumulative[-1])
    m = np.arange(count) + 0.5
    alpha = np.sqrt((m * 0.6180339887498949) % 1)
    beta = (m * 0.4142135623730950) % 1
    weights = np.column_stack((1 - alpha, alpha * (1 - beta), alpha * beta))
    positions = np.einsum("ijk,ij->ik", surface.triangles[order], weights)
    support = np.zeros(len(world))
    vector = np.zeros_like(world)
    for offset in range(3):
        ids = faces[surface.rows, offset]
        np.add.at(support, ids, areas)
        np.add.at(vector, ids, areas[:, None] * surface.normals)
    coherence = np.divide(np.linalg.norm(vector, axis=1), support, out=np.ones_like(support), where=support>0)
    topological_turn = np.max(1. - coherence[faces[surface.rows]], axis=1)
    features = []
    min_spacing = min(THRESHOLDS["radii_m"]) * 0.24
    feature_cells = {}
    for local in np.argsort(-np.round(topological_turn, 12), kind="stable"):
        if len(features) >= LIMITS["normal_transition_seeds"] or topological_turn[local] < 0.0005:
            break
        point = surface.triangles[local].mean(axis=0)
        cell = np.floor(point / min_spacing).astype(np.int64)
        neighbors = (p for k in surface.cells(cell - 1, cell + 1) for p in feature_cells.get(k, ()))
        if any(np.linalg.norm(p - point) < min_spacing for p in neighbors):
            continue
        feature_cells.setdefault(tuple(cell), []).append(point)
        features.append((point, int(local)))
    surface.work.update(area_seeds=len(order), normal_transition_seeds=len(features))
    return list(zip(positions, map(int, order), strict=True)) + features


def _chart(surface, seed, face, radius):
    n = surface.normals[face]
    triangle = surface.triangles[face]
    edges = np.roll(triangle, -1, axis=0) - triangle
    longest = int(np.argmax(np.round(np.linalg.norm(edges, axis=1), 12)))
    u = _norm(edges[longest])
    v = np.cross(n, u)
    half = radius * 0.64
    hits = []
    for x, y in RINGS:
        sample = surface.shoot(seed + radius * (x * u + y * v), n, half)
        hits.append(sample if sample is not None and sample[3] @ n >= THRESHOLDS["normal_field_min"] else None)
    mask = np.array([p is not None for p in hits])
    coverage = (int(mask[:12].sum()), int(mask[12:].sum()))
    if min(coverage) < THRESHOLDS["per_ring_support"]:
        return "incomplete_outer_surface", None
    design = np.column_stack((np.ones(24), RINGS))
    z = np.array([p[2] if p else 0. for p in hits])
    fit, _, rank, _ = np.linalg.lstsq(design[mask], z[mask], rcond=None)
    if rank != 3:
        return "outer_fit_degenerate", None
    relief = np.where(mask, z - design @ fit, 0.)
    spread = float(np.sqrt((relief[mask]**2).mean()))
    if spread < THRESHOLDS["ring_relief_m"]:
        return "outer_context_insufficient_structure", None
    # Fourier amplitude is a search index only. Registration and ambiguity use
    # the actual annular intersections and ordered face normals below.
    spectrum = np.abs(np.fft.rfft(relief.reshape(2, 12), axis=1)) / 12.
    # fit[0] is relative to the initial seed and can carry a central offset.
    # Only annular shape residuals may select a reference.
    descriptor = np.r_[spectrum.ravel(), spread]
    center = seed + fit[0] * n
    n_fit = _norm(n - fit[1] / radius * u - fit[2] / radius * v)
    u_fit = _norm(u - n_fit * np.dot(n_fit, u))
    return "context_ready", dict(center=center, normal=n_fit, u=u_fit, v=np.cross(n_fit, u_fit),
                                 hits=hits, mask=mask, relief=relief, desc=descriptor, coverage=coverage)


def _map_candidates(a, b):
    masks = a["mask"] & b["mask"][MAP_INDICES]
    selected = np.flatnonzero(np.minimum(masks[:,:12].sum(axis=1),masks[:,12:].sum(axis=1))
                              >= THRESHOLDS["per_ring_support"])
    if not len(selected):
        return []
    all_differences = a["relief"] - b["relief"][MAP_INDICES[selected]]
    valid = masks[selected]
    score = np.sqrt(np.sum(all_differences**2 * valid,axis=1) / valid.sum(axis=1))
    ranking = np.lexsort((selected,np.round(score,9)))
    return [(float(score[k]),*MAPS[selected[k]],valid[k]) for k in ranking]


def _register(a, b, mapped, work):
    work["actual_peripheral_registrations"] += 1
    _, mirror, rotation, indices, mask = mapped
    ia = np.flatnonzero(mask)
    ib = indices[ia]
    pa = np.asarray([a["hits"][i][0] for i in ia])
    pb = np.asarray([b["hits"][i][0] for i in ib])
    ca, cb = pa.mean(axis=0), pb.mean(axis=0)
    u, _, vh = np.linalg.svd((pa - ca).T @ (pb - cb))
    adjust = np.eye(3)
    det = np.linalg.det(u @ vh)
    adjust[2, 2] = (-1 if mirror else 1) * (1 if det >= 0 else -1)
    transform = u @ adjust @ vh
    translation = cb - ca @ transform
    mapped_diff = pa @ transform + translation - pb
    residual = np.linalg.norm(mapped_diff, axis=1)
    rms, p90 = float(np.sqrt(np.mean(residual**2))), float(np.quantile(residual, .9))
    na = np.asarray([a["hits"][i][3] for i in ia])
    nb = np.asarray([b["hits"][i][3] for i in ib])
    normal_agreement = np.einsum("ij,ij->i", na @ transform, nb)
    if (rms > THRESHOLDS["context_rmse_max_m"] or p90 > THRESHOLDS["context_p90_max_m"]
            or np.min(normal_agreement) < THRESHOLDS["context_normal_min"]
            or a["normal"] @ transform @ b["normal"] < THRESHOLDS["context_normal_min"]):
        return None
    score = rms + .35 * p90 + .25 * float(1. - normal_agreement.mean()) * THRESHOLDS["context_rmse_max_m"]
    return dict(transform=transform, translation=translation, score=float(score), rms=rms, p90=p90,
                mirror=mirror, rotation=rotation, mask=mask, paired_a=ia, paired_b=ib,
                normal_min=float(np.min(normal_agreement)))


def _lookup(charts, radius, work):
    if len(charts) < 2:
        work["patches_without_reference"] += len(charts)
        return {}
    features = np.asarray([r["desc"] for r in charts])
    positions = np.asarray([r["center"] for r in charts])
    choice = {}
    margin = THRESHOLDS["context_ambiguity_margin_m"]
    for label, patch in enumerate(charts):
        distances = np.linalg.norm(positions - positions[label], axis=1)
        other = np.flatnonzero(distances >= THRESHOLDS["patch_separation_radius"] * radius)
        if not len(other):
            work["patches_without_reference"] += 1
            continue
        metric = np.linalg.norm(features[other] - features[label], axis=1)
        order = np.lexsort((other, np.round(metric, 9)))
        valid = []
        for partner in other[order[:LIMITS["context_shortlist"]]]:
            work["local_reference_comparisons"] += 1
            context = charts[partner]
            checks = _map_candidates(patch, context)
            # Do not infer a plane from the model or use the holdout to choose
            # between possible angular alignments. The descriptor only prunes.
            registered = [_register(patch, context, m, work) for m in checks[:4]]
            fits = sorted((e for e in registered if e), key=lambda e: (round(e["score"], 9), e["mirror"], e["rotation"]))
            if fits:
                ambiguous = len(fits) > 1 and fits[1]["score"] - fits[0]["score"] < margin
                valid.append((fits[0], int(partner), ambiguous))
        if not valid:
            work["patches_without_reference"] += 1
            continue
        valid.sort(key=lambda e: (round(e[0]["score"], 9), e[1]))
        registered, best, ambiguous = valid[0]
        if ambiguous:
            work["ambiguous_angular_registration"] += 1
            continue
        alternatives = [q for q in valid[1:] if np.linalg.norm(positions[q[1]] - positions[best]) >= 0.65 * radius]
        if alternatives and alternatives[0][0]["score"] - registered["score"] < margin:
            work["ambiguous_reference_patch"] += 1
            continue
        if alternatives:
            registered["distinct_peer_margin_m"] = alternatives[0][0]["score"] - registered["score"]
        else:
            registered["distinct_peer_margin_m"] = None
        choice[label] = best, registered
    return choice


def _point(hit):
    return dict(point_m=hit[0].tolist(), triangle_index=hit[1])


def _held(surface, a, b, registered, radius):
    transform, translation = registered["transform"], registered["translation"]
    normal_to_b = a["normal"] @ transform
    half = radius * 0.70
    threshold = max(THRESHOLDS["residual_min_m"], 0.0015 + 1.45 * registered["p90"])
    values = []
    for i, (x, y) in enumerate(HELD):
        expected_a = a["center"] + radius * (x * a["u"] + y * a["v"])
        expected_b = expected_a @ transform + translation
        left = surface.shoot(expected_a, a["normal"], half)
        right = surface.shoot(expected_b, normal_to_b, half)
        if left is None or right is None:
            surface.work["held_sites_unbound"] += 1
            continue
        if left[3] @ a["normal"] < THRESHOLDS["normal_field_min"] or right[3] @ b["normal"] < THRESHOLDS["normal_field_min"]:
            surface.work["held_sites_bad_normal"] += 1
            continue
        diff = right[0] - (left[0] @ transform + translation)
        scalar = float(diff @ normal_to_b)
        reverse = float((left[0] - ((right[0] - translation) @ transform.T)) @ a["normal"])
        tangent = np.linalg.norm(diff - scalar * normal_to_b)
        if tangent > THRESHOLDS["roundtrip_linear_error_m"] or abs(scalar + reverse) > 1e-8:
            surface.work["held_sites_roundtrip_rejected"] += 1
            continue
        surface.work["held_sites_compared"] += 1
        magnitude = abs(scalar)
        surface.work["maximum_held_residual_um"] = max(surface.work["maximum_held_residual_um"],
                                                       int(round(magnitude * 1e6)))
        if magnitude >= threshold:
            surface.work["held_sites_at_residual_threshold"] += 1
            values.append((i, left, right, scalar))
    if len(values) < THRESHOLDS["required_held_sites"] or min(v[3] for v in values) < 0 < max(v[3] for v in values):
        return None
    ranked = sorted(values, key=lambda r: (-round(abs(r[3]), 9), r[0]))
    sides = [dict(center=_point(ranked[0][side]),
                  samples=[{**_point(r[side]),"held_site":r[0],"held_uv":HELD[r[0]].tolist(),
                            "signed_residual_m":r[3]} for r in ranked])
             for side in (1, 2)]
    context = [dict(site=int(i), source_uv=RINGS[i].tolist(), counterpart_uv=RINGS[j].tolist(),
                    source=_point(a["hits"][i]), counterpart=_point(b["hits"][j]))
               for i,j in zip(registered["paired_a"],registered["paired_b"],strict=True)]
    return dict(sides=sides, pair_score_m=float(np.median(np.abs([x[3] for x in values]))),
                attribution="unresolved", radius_m=radius,
                residual_threshold_m=threshold, heldout_site_count=len(values),
                context_rmse_m=registered["rms"],context_p90_m=registered["p90"],
                context_reflection=registered["mirror"],context_rotation_index=registered["rotation"],
                context_normal_min=registered["normal_min"], context=context,
                distinct_peer_margin_m=registered["distinct_peer_margin_m"],
                ring_counts=[list(a["coverage"]),list(b["coverage"])],
                center_excluded_from_fit=True, bidirectional_context=True,
                chart_transform_local={"matrix":transform.tolist(), "translation_m":translation.tolist()})


def _pairs_close(first, later):
    a = np.asarray([p["center"]["point_m"] for p in first["sides"]])
    b = np.asarray([p["center"]["point_m"] for p in later["sides"]])
    radius = min(first["radius_m"],later["radius_m"]) * 0.75
    return (np.max(np.linalg.norm(a - b,axis=1)) < radius
            or np.max(np.linalg.norm(a - b[::-1],axis=1)) < radius)


def analyze(vertices_m, triangle_indices):
    """Return same-mesh local pair proposals without using case metadata."""
    start = perf_counter_ns()
    work = Counter()
    points = np.asarray(vertices_m,dtype=np.float64)
    faces = np.asarray(triangle_indices,dtype=np.int64)
    output = dict(method="heldout_local_annulus_registration", pairs=[], work={}, stop_reason=None,
                  scale_receipts=[], limits=LIMITS.copy(), thresholds=THRESHOLDS.copy())

    def finish(stage):
        output.update(stop_reason=stage, work=dict(work), elapsed_ns=perf_counter_ns()-start)
        return output

    if (points.ndim!=2 or points.shape[1]!=3 or faces.ndim!=2 or faces.shape[1]!=3
            or not 1<=len(faces)<=LIMITS["triangles"] or not 3<=len(points)<=LIMITS["vertices"]
            or not np.isfinite(points).all() or faces.min()<0 or faces.max()>=len(points)):
        return finish("unsupported_mesh")
    origin = points[0].copy()
    points = points - origin
    if np.max(np.abs(points)) > 1000.:
        return finish("unsupported_physical_extent")
    triangles = points[faces]
    cross = np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    lengths = np.linalg.norm(cross,axis=1)
    rows = np.flatnonzero(lengths>1e-14)
    work.update(input_triangles=len(faces), usable_triangles=len(rows))
    if len(rows)<3:
        return finish("compiled_geometry_degenerate")
    areas = 0.5*lengths[rows]
    # A single ordered source triangle defines numerical indexing axes. This
    # keeps finite-ray lookup stable under rigid motion; it is never consulted
    # as a subject pose, opposite-side hypothesis, or admission criterion.
    reference = triangles[rows[0]]
    first = _norm(reference[1] - reference[0])
    third = cross[rows[0]] / lengths[rows[0]]
    numeric_basis = np.column_stack((first,np.cross(third,first),third))
    points = points @ numeric_basis
    triangles = points[faces]
    normals = (cross[rows] / lengths[rows,None]) @ numeric_basis
    try:
        surface = _Surface(triangles[rows],normals,rows,work)
    except OverflowError:
        return finish("local_index_budget")
    seeds = _seeds(points,faces,surface,areas)
    measured = []
    for radius in THRESHOLDS["radii_m"]:
        stage_work = work.copy()
        stage_started = perf_counter_ns()
        charts = []
        for site, face in seeds:
            work["proposed_local_charts"] += 1
            outcome, chart = _chart(surface,site,face,radius)
            work[outcome] += 1
            if chart is not None:
                charts.append(chart)
        choice = _lookup(charts,radius,work)
        for a,(b,match) in choice.items():
            if choice.get(b,(None,None))[0]!=a:
                work["nonreciprocal_context_match"] += 1
                continue
            if b<a:
                continue
            work["unique_reciprocal_pairs"] += 1
            if work["actual_held_pair_tests"] >= LIMITS["held_pair_tests"]:
                work["held_pair_limit_rejected"] += 1
                continue
            work["actual_held_pair_tests"] += 1
            pair = _held(surface,charts[a],charts[b],match,radius)
            if pair is None:
                work["held_residual_not_established"] += 1
            else:
                work["new_held_residual_pairs"] += 1
                for material in (entry for row in pair["sides"] for entry in [row["center"],*row["samples"]]):
                    material["point_m"] = (np.asarray(material["point_m"])@numeric_basis.T+origin).tolist()
                for context in pair["context"]:
                    for name in ("source","counterpart"):
                        context[name]["point_m"] = (np.asarray(context[name]["point_m"])@numeric_basis.T+origin).tolist()
                pair["chart_transform_local"]["coordinate_origin_m"] = origin.tolist()
                pair["chart_transform_local"]["index_basis"] = numeric_basis.tolist()
                measured.append(pair)
        output["scale_receipts"].append(dict(radius_m=radius, work=dict(work-stage_work),
                                             elapsed_ns=perf_counter_ns()-stage_started))
    measured.sort(key=lambda p: (-round(p["pair_score_m"],9),p["context_rmse_m"],p["radius_m"]))
    for pair in measured:
        if any(_pairs_close(pair,prior) for prior in output["pairs"]):
            work["local_pairs_merged"] += 1
        elif len(output["pairs"]) < LIMITS["retained_pairs"]:
            output["pairs"].append(pair)
        else:
            work["local_pair_rank_limit"] += 1
    if output["pairs"]:
        return finish("local_pairs_require_full_scene_first_layer")
    if work["actual_held_pair_tests"]:
        return finish("held_center_difference_not_established")
    if work["actual_peripheral_registrations"]:
        return finish("unique_reciprocal_local_context_not_established")
    return finish("peripheral_surface_context_insufficient")
