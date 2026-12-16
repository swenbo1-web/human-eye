"""Offline optical audit for registered profiles and fixed centerlines.

No application imports, ranking callbacks, private labels or stored depth maps.
World-space Moller-Trumbore intersections over every original triangle.
Front sections are independently split at triangle boundaries.
"""
import math
from fractions import Fraction

if __package__:
    from .profile_intervals import trace_profile
else:
    from profile_intervals import trace_profile

import numpy as np


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def close(u, v, eps=1e-11):
    return np.asarray(u).shape == np.asarray(v).shape and np.allclose(u, v, atol=eps, rtol=0)


class Rays:
    def __init__(self, arrays, view, clip):
        m = np.asarray(view["world_camera"], dtype=float)
        nx, ny = view["full_resolution"]
        require(nx == ny and view["crop"] is None, "unsupported_registered_view")
        self.pitch = view["scale"] / nx
        self.t = m[:3, 3]
        self.axis = m[:3, 0:2]
        self.direction = -m[:3, 2]
        self.centre = nx / 2
        self.near, self.far = clip
        self.triangles = arrays["world"][arrays["triangles"]]
        a, b, c = self.triangles.transpose(1, 0, 2)
        self.a = a
        self.e = b - a
        self.f = c - a
        self.normal = np.cross(self.direction, self.f)
        det = np.einsum("ij,ij->i", self.e, self.normal)
        self.valid = np.abs(det) > 1.e-18
        self.inv = np.divide(1., det, where=self.valid, out=np.zeros_like(det))
        self.count = 0

    def hit(self, pixel):
        self.count += 1
        x, y = pixel
        ori = self.t + self.pitch * (self.axis @ [x-self.centre, self.centre-y])
        s = ori - self.a
        q = np.cross(s, self.e)
        u = self.inv * np.einsum("ij,ij->i", s, self.normal)
        v = self.inv * np.einsum("ij,j->i", q, self.direction)
        depth = self.inv * np.einsum("ij,ij->i", self.f, q)
        hits = np.flatnonzero(self.valid & (u >= -1.e-11) & (v >= -1.e-11)
                              & (u+v <= 1.+1.e-11)
                              & (depth > self.near) & (depth < self.far))
        if not len(hits):
            return None
        i = int(hits[np.argmin(depth[hits])])
        if np.count_nonzero(abs(depth[hits]-depth[i]) < 1.e-12) != 1:
            return None
        w = np.array([1-u[i]-v[i], u[i], v[i]])
        point = w @ self.triangles[i]
        require(close(point, ori+depth[i]*self.direction), "ray_closure")
        return dict(face=i, w=w, depth=float(depth[i]), world=point, pixel=list(pixel))


def grid_and_scores(ray, arrays, box, skin, *, fixed=False, center=(6, 6)):
    """Recompute the grid and chord distances using binary64 world rays."""
    left, top, right, bottom = map(Fraction, box)
    hits = {}
    for j in ((center[1],) if fixed else range(13)):
        for i in (range(center[0]-2, center[0]+3) if fixed else range(13)):
            x = (left * (25 - 2*i) + right * (1 + 2*i)) / 26
            y = (top * (25 - 2*j) + bottom * (1 + 2*j)) / 26
            h = ray.hit((float(x), float(y)))
            if h and int(arrays["material_slots"][h["face"]]) in skin:
                hits[i, j] = h
    scores = []
    for (i, j), m in hits.items():
        for dx, dy in ((1, 0), (0, 1)):
            seq = [hits.get((i+k*dx, j+k*dy)) for k in range(-2, 3)]
            if not all(seq) or len({int(arrays["material_slots"][h["face"]]) for h in seq}) > 1:
                continue
            distances = []
            for k in (1, 2):
                a, b = seq[2-k], seq[2+k]
                x0, x1, xc = [h["pixel"][dy] * ray.pitch for h in (a, b, m)]
                rise = b["depth"] - a["depth"]
                run = x1 - x0
                estimate = a["depth"] + rise*(xc-x0)/run
                distances.append((estimate-m["depth"]) * run / math.hypot(rise, run))
            if not fixed and (min(map(abs, distances)) <= 1.e-12 or math.prod(distances) <= 0):
                continue
            order = (-min(map(abs, distances)), (i-6)**2+(j-6)**2, j, i, dy)
            scores.append((order, distances, seq))
    return hits, sorted(scores, key=lambda item: item[0])


def contribution(arrays, hit, shape):
    """Subtract the undeformed carrier at the *three* material vertices."""
    if hit is None:
        return None
    tri = arrays["triangles"][hit["face"]]
    x, y, z = arrays["world"][tri].T
    if shape["carrier"] == "bow":
        base = np.sqrt(.19**2-x*x) - .19 + .03*y
    else:
        require(shape["carrier"] == "plane", "unknown_carrier")
        base = x/8
    return float(hit["w"] @ (z-base)) * 1000


def audit(opt, source, arrays, cameras, shape=None):
    rays = {}
    for name, view in source["views"].items():
        cam, = [c for c in cameras if c["world_camera"] == view["world_camera"]
                and c["scale"] == view["scale"]]
        rays[name] = Rays(arrays, view, cam["clip"])
    front = rays["front"]
    policy = opt.get("work", {}).get("policy")
    fixed = policy in ("horizontal_center", "assisted_horizontal", "assisted_grid")
    center = (6, 6)
    if policy in ("assisted_horizontal", "assisted_grid"):
        center = opt["work"]["selection"]["grid_xy"]
        steps = (2, 4, 6, 8, 10) if policy == "assisted_grid" else (4, 6, 8)
        require(len(center) == 2 and all(type(n) is int and n in steps for n in center), "wrong_anchor")
    hits, scores = grid_and_scores(front, arrays, opt["request"]["region_xyxy_px"],
                                  source["skin_material_slots"], fixed=fixed, center=center)
    report = dict(status=opt["status"], eligible=len(hits), profiles=len(scores),
                  faces=len(arrays["triangles"]), vertices=len(arrays["world"]))
    point = opt["point"]
    primary = None
    if point is None:
        require(opt["reason"] == "no_supported_profile" and not scores and hits, "unexpected_unknown")
        report.update(reason=opt["reason"])
    else:
        work = opt["work"]
        require(len(hits) == work["eligible_front"] and len(scores) == work["ranked_profiles"]
                and work["front_probes"] == (5 if fixed else 169), "different_grid")
        require(1 <= work["checked_profiles"] <= min(12, len(scores)), "profile_budget")
        profile = opt["profile"]
        key, distances, seq = scores[work["checked_profiles"]-1]
        require(len(seq) == len(profile["stations"]) == 5 and key[-1] == "xy".index(profile["image_axis"])
                and close(np.array(distances)*1000, profile["chord_departures_mm"], 1.e-8), "wrong_rank")
        for measured, issued in zip(seq, profile["stations"]):
            require(measured["face"] == issued["triangle"] and measured["pixel"] == issued["pixel"]
                    and close(measured["depth"], issued["depth_m"]), "wrong_station")
        primary = seq[2]
        i = primary["face"]
        require(point["role"] == "primary" and point["triangle"] == i
                and point["pixel"] == primary["pixel"] and point["polygon"] == int(arrays["polygons"][i])
                and point["ordered_vertices"] == arrays["triangles"][i].tolist()
                and point["loop_indices"] == arrays["triangle_loops"][i].tolist()
                and point["material_slot"] == int(arrays["material_slots"][i])
                and close(point["barycentric"], primary["w"]), "wrong_source")
        errors = []
        for name, ray in rays.items():
            item = point[name]
            hit = ray.hit(item["pixel"])
            require(item["first_layer"] and hit and hit["face"] == item["triangle"] == i
                    and close(hit["world"], point["world_m"])
                    and close(hit["depth"], item["depth_m"])
                    and close(hit["w"], item["barycentric"]), "wrong_first_layer")
            errors.append(float(np.linalg.norm(hit["world"]-point["world_m"]))*1000)
        path = profile["front_path"]
        ends = [seq[k]["pixel"] for k in (0,4)]
        probes = trace_profile(arrays, source["views"]["front"], (front.near,front.far),
                               ends, point["material_slot"], path)
        for face, pixel in probes:
            sample = front.hit(pixel)
            require(sample and sample["face"] == face, "profile_probe_mismatch")
        report.update(triangle=i, peak_error_mm=max(errors), path_faces=len(path),
                      checked=work["checked_profiles"], path_samples=len(probes))
    if shape is not None:
        height = shape["height_m"]*1000
        delta = contribution(arrays, primary, shape)
        center = contribution(arrays, hits.get((6, 6)), shape)
        def meets(d):
            return bool(height and d is not None and d/height >= .5)
        report["effect"] = dict(peak_mm=height, primary_mm=delta, centre_mm=center,
                                primary_pass=meets(delta) if height else None,
                                centre_pass=meets(center) if height else None)
    report["all_face_rays"] = sum(ray.count for ray in rays.values())
    return report
