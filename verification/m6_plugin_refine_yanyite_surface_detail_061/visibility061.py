"""Independently prove visibility of whole actual composed native triangles.

Project real evaluated surfaces into the fixed orthographic camera frame. Broad
boxes use outward binary64 intervals for exact affine rows. Every surviving
closed screen overlap and signed depth extremum is evaluated with rationals.
No renderer, private reference, or product visibility code is used.
"""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np


MAX_BOX_ROWS = 30_000_000
MAX_PAIRS = 12_000
MAX_NATIVE_TRIANGLES = 750_000
MAX_VIEW_SECONDS = 65.
TOL_MM = Fraction(1, 500)


class Unknown(ValueError):
    pass


def pin(path):
    path = Path(path).resolve(strict=True)
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha256(path.read_bytes()).hexdigest()}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def fraction(value):
    return Fraction(float(value))


def dot(u, v):
    return sum((a*b for a, b in zip(u, v, strict=True)), Fraction())


def cross3(a, b):
    return tuple(a[(i+1)%3]*b[(i+2)%3] - a[(i+2)%3]*b[(i+1)%3] for i in range(3))


def affine(camera, model):
    cam = [[fraction(x) for x in row] for row in camera]
    obj = [[fraction(x) for x in row] for row in model]
    if len(cam) != 4 or len(obj) != 4 or cam[3] != [0, 0, 0, 1] or obj[3] != [0, 0, 0, 1]:
        raise Unknown("actual_camera_or_occurrence_matrix_not_affine")
    column = list(zip(*cam[:3], strict=True))
    dual = [cross3(column[(axis+1)%3], column[(axis+2)%3]) for axis in range(3)]
    det = dot(column[0], dual[0])
    if not det:
        raise Unknown("actual_orthographic_camera_basis_singular")
    translated = tuple(row[3]-cam[i][3] for i, row in enumerate(obj[:3]))
    return tuple(tuple(dot(direction, col)/det for col in zip(*obj[:3], strict=True))[:3] +
                 (dot(direction, translated)/det,) for direction in dual)


def coordinate_bounds(points, terms):
    """Bracket exact camera affine values of binary Blender points."""
    lower, upper = [], []
    for values in terms:
        t = np.asarray([float(value) for value in values], dtype=float)
        c_lo, c_hi = np.nextafter(t, -np.inf), np.nextafter(t, np.inf)
        lo = np.full(len(points), c_lo[3])
        hi = np.full(len(points), c_hi[3])
        for axis in range(3):
            first = points[:, axis]*c_lo[axis]
            second = points[:, axis]*c_hi[axis]
            lo = np.nextafter(lo + np.nextafter(np.minimum(first, second), -np.inf), -np.inf)
            hi = np.nextafter(hi + np.nextafter(np.maximum(first, second), np.inf), np.inf)
        lower.append(lo)
        upper.append(hi)
    return np.stack(lower, axis=1), np.stack(upper, axis=1)


def orient(a, b, c):
    return ((b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0]))


def clip(poly, inside):
    if not poly:
        return []
    out = []
    for previous, point in zip(poly[-1:] + poly[:-1], poly, strict=True):
        a, b = inside(previous), inside(point)
        if (a < 0) != (b < 0):
            part = a/(a-b)
            t = tuple(x + part*(y-x) for x, y in zip(previous, point, strict=True))
            if not out or out[-1] != t:
                out.append(t)
        if b >= 0 and (not out or out[-1] != point):
            out.append(point)
    return out[:-1] if len(out) > 1 and out[0] == out[-1] else out


def exact_relation(t, blocker, limits, tolerance, *, self_identity, target_ids, blocker_ids):
    det = orient(*t)
    if not det:
        return "unknown", "target_edge_on", None
    if any(not limits[0] <= p[2] <= limits[1] for p in t):
        return "unknown", "target_outside_actual_finite_ray", None
    footprint = clip(list(blocker), lambda p: p[2]-limits[0])
    footprint = clip(footprint, lambda p: limits[1]-p[2])
    for start, end in zip(t, t[1:]+t[:1], strict=True):
        footprint = clip(footprint, lambda point: orient(start, end, point)/det)
        if not footprint:
            return "clear", "disjoint_closed_projection", None
    weights = [(orient(t[1], t[2], p)/det, orient(t[2], t[0], p)/det, orient(t[0], t[1], p)/det)
               for p in footprint]
    depth = [p[2] - dot([q[2] for q in t], w) for p, w in zip(footprint, weights, strict=True)]
    amount = max(depth)
    if amount < -tolerance:
        return "clear", "strictly_behind", None
    area_twice = sum((a[0]*b[1]-a[1]*b[0]) for a, b in zip(footprint, footprint[1:]+footprint[:1], strict=True))
    if not area_twice and self_identity:
        shared = set(target_ids) & set(blocker_ids)
        shared_simplex = bool(shared) and len(shared) <= 2 and all(
            all(i in shared or q == 0 for i, q in zip(target_ids, w, strict=True))
            for w in weights)
        if shared_simplex and all(d == 0 for d in depth):
            return "clear", "same_native_boundary_simplex", None
    nearest = footprint[depth.index(amount)]
    evidence = {"screen_max_depth_difference": float(amount), "witness_camera_xy": [float(x) for x in nearest[:2]],
                "positive_area": bool(area_twice), "closed_overlap_vertices": len(footprint)}
    if area_twice and amount > tolerance:
        return "occluded", "strictly_in_front_on_some_positive_area", evidence
    return "unknown", "depth_tie_or_boundary_occlusion_unresolved", evidence


class Surface:
    def __init__(self, data, camera):
        points, tri = data["points"], data["triangles"]
        if (points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all() or tri.ndim != 2 or tri.shape[1] != 3
                or np.any(tri < 0) or np.any(tri >= len(points)) or not len(points)):
            raise Unknown("actual_native_triangle_or_point_domain_failed")
        self.points, self.faces = points, tri
        self.terms = affine(camera, data["matrix"])
        lo, hi = coordinate_bounds(points, self.terms)
        self.lo = lo[tri].min(axis=1)
        self.hi = hi[tri].max(axis=1)
        if not (np.isfinite(self.lo).all() and np.isfinite(self.hi).all()):
            raise Unknown("outward_projected_interval_is_not_finite")
        self.cache = {}

    def one(self, vertex):
        if vertex not in self.cache:
            position = tuple(fraction(x) for x in self.points[vertex]) + (Fraction(1),)
            projected = tuple(dot(row, position) for row in self.terms)
            if any(max(abs(x.numerator).bit_length(), x.denominator.bit_length()) > 512 for x in projected):
                raise Unknown("projection_exceeds_exact_coordinate_bits")
            self.cache[vertex] = projected
        return self.cache[vertex]

    def triangle(self, row):
        return tuple(self.one(int(i)) for i in self.faces[row])


def load_snapshot(folder):
    metadata = read(folder / "CONTACT.json")
    raw = metadata["context"]
    if raw.get("issues") or raw.get("local_refine_capture_unknown"):
        raise Unknown("actual_evaluated_snapshot_reported_missing_occurrence_or_surface")
    actual = {}
    with np.load(folder / "CONTACT.npz", allow_pickle=False) as arrays:
        for entry in metadata["meshes"]:
            identity = tuple(entry["identity"])
            if identity in actual:
                raise Unknown("actual_snapshot_ambiguous_occurrence_identity")
            actual[identity] = {key: arrays[entry["tag"]+key] for key in ("points", "matrix", "triangles", "loops", "polygons")}
    if sum(len(x["triangles"]) for x in actual.values()) > MAX_NATIVE_TRIANGLES:
        raise Unknown("actual_snapshot_triangle_limit")
    return metadata, actual


def evaluate(raw, camera, subject, affected, units):
    started = perf_counter()
    counts = Counter()
    camera = camera["camera_readback"] if "camera_readback" in camera else camera
    matrix = camera.get("matrix_world", camera.get("world_camera"))
    near = camera.get("clip_start", camera.get("actual_clip_start"))
    far = camera.get("clip_end", camera.get("actual_clip_end"))
    if matrix is None or near is None or far is None or not 0 < near < far or not units > 0:
        raise Unknown("actual_registered_orthographic_camera_or_clip_distances_missing")
    camera_type = camera.get("actual_camera_type", camera.get("projection", camera.get("type", "ORTHO")))
    if str(camera_type).lower() not in {"ortho", "orthographic"}:
        raise Unknown("actual_camera_is_not_orthographic")
    limits = (-fraction(far), -fraction(near))
    tolerance = TOL_MM/(1000*fraction(units))
    # Convert parametric camera depths to the physical length along its actual ray.
    ray_norm = float(np.linalg.norm(np.asarray(matrix, dtype=float)[:3, 2]))
    if not np.isfinite(ray_norm) or abs(ray_norm-1.) > 1.e-5:
        raise Unknown("actual_camera_ray_scale_unverified")
    tolerance *= fraction(np.nextafter(1./ray_norm, np.inf))
    surfaces = {identity: Surface(data, matrix) for identity, data in raw.items()}
    if subject not in surfaces:
        raise Unknown("actual_subject_not_in_all_scene_occurrences")
    target = surfaces[subject]
    if (not affected or len(set(affected)) != len(affected) or min(affected) < 0 or max(affected) >= len(target.faces)):
        raise Unknown("affected_native_triangles_missing_or_invalid")
    total = sum(len(data.faces) for data in surfaces.values())
    if len(affected)*total > MAX_BOX_ROWS:
        raise Unknown("independent_full_domain_box_work_exceeds_original_allowance")
    targets = {}
    samples = {}
    for i in affected:
        if perf_counter()-started >= MAX_VIEW_SECONDS:
            raise Unknown("independent_visibility_deadline")
        native = target.triangle(i)
        if not orient(*native) or not all(limits[0] <= p[2] <= limits[1] for p in native):
            targets[i] = "unknown"
            if "unknown" not in samples:
                samples["unknown"] = {"target_face": i, "why": "target_edge_on_or_outside_finite_ray"}
            continue
        status = "clear"
        for identity, blocker in surfaces.items():
            if perf_counter()-started >= MAX_VIEW_SECONDS:
                raise Unknown("independent_visibility_deadline")
            counts["boxes"] += len(blocker.faces)
            least = np.nextafter(float(limits[0]), -np.inf)
            most = np.nextafter(float(limits[1]), np.inf)
            tmax = np.nextafter(float(tolerance), np.inf)
            valid = ((blocker.lo[:, :2] <= target.hi[i, :2]) & (blocker.hi[:, :2] >= target.lo[i, :2])).all(axis=1)
            valid &= (blocker.hi[:, 2] >= least) & (blocker.lo[:, 2] <= most)
            valid &= blocker.hi[:, 2] >= np.nextafter(target.lo[i, 2] - tmax, -np.inf)
            if identity == subject:
                valid[i] = False
            for j0 in np.flatnonzero(valid):
                if perf_counter()-started >= MAX_VIEW_SECONDS:
                    raise Unknown("independent_visibility_deadline")
                counts["candidate_pairs"] += 1
                if counts["candidate_pairs"] > MAX_PAIRS:
                    raise Unknown("independent_visibility_exact_pair_limit")
                j = int(j0)
                outcome, reason, point = exact_relation(native, blocker.triangle(j), limits, tolerance, self_identity=identity == subject,
                                                      target_ids=target.faces[i].tolist(), blocker_ids=blocker.faces[j].tolist())
                counts[reason] += 1
                if outcome != "clear":
                    if outcome == "occluded" or status == "clear":
                        status = outcome
                    if outcome not in samples:
                        samples[outcome] = {"target_face": i, "blocker_occurrence": list(identity), "blocker_face": j,
                                            "why": reason, "camera_overlap": point}
        targets[i] = status
    overall = "occluded" if "occluded" in samples else "unknown" if "unknown" in samples else "clear"
    return {"status": overall, "triangles_in_capture": total, "affected_faces": targets, "witnesses": samples,
            "work": dict(counts), "wall_s": perf_counter()-started,
            "scope": "Continuous closed orthographic screen overlap, finite actual camera slab, both endpoint meshes audited separately; excludes swept and shader visibility."}


def whole_folder(folder, cameras, scope, out):
    config = read(scope)
    reports = {}
    try:
        attached, snapshot = load_snapshot(folder)
        if "phase" in config and config["phase"] != attached.get("phase"):
            raise Unknown("actual_snapshot_not_for_selected_stage")
        for name, pose in read(cameras).items():
            if name not in {"front", "target_angle", "oblique"}:
                continue
            try:
                reports[name] = evaluate(snapshot, pose, tuple(config["subject"]), config["affected_faces"], config["units_m"])
            except (Unknown, ArithmeticError) as failure:
                reports[name] = {"status": "unknown", "reason": str(failure)}
        if "front" not in reports or not ({"target_angle", "oblique"} & reports.keys()):
            raise Unknown("both_registered_actual_cameras_required")
        status = "occluded" if any(x["status"] == "occluded" for x in reports.values()) else (
            "clear" if all(x["status"] == "clear" for x in reports.values()) else "unknown")
        result = {"status": status, "actual_endpoint": attached, "views": reports}
    except (Unknown, ArithmeticError) as failure:
        result = {"status": "unknown", "reason": str(failure), "completed_views": reports}
    result["pins"] = {"metadata": pin(folder/"CONTACT.json"), "snapshot": pin(folder/"CONTACT.npz"), "cameras": pin(cameras), "scope": pin(scope)}
    with out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return result["status"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contact", required=True, type=Path)
    parser.add_argument("--camera", required=True, type=Path)
    parser.add_argument("--scope", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    print(whole_folder(args.contact, args.camera, args.scope, args.out))
