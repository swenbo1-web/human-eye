"""Recompute the off-axis witness on the portable graph, without a solver.

The package does not include the whole scene. First-hit verification requires
observed.py on the original private fixtures. Here we recheck the local math.
"""
from fractions import Fraction as F
from hashlib import sha256
import json
from math import dist, fsum, sqrt
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from integer_surface import need

PIN = "3e67597b3ac442401cbb48cc43355bc462a7078abe635ad23a2a32ef5b3179bd"


def fraction(deltas, threshold):
    """Independent clipping of the triangle in affine barycentric coordinates."""
    points = [(F(0), F(0)), (F(1), F(0)), (F(0), F(1))]
    out = []
    for i, (p, a) in enumerate(zip(points, deltas)):
        q, b = points[i-1], deltas[i-1]
        if (a > threshold) != (b > threshold):
            out.append(tuple(x+(y-x)*(threshold-a)/(b-a) for x, y in zip(p, q)))
        if a > threshold:
            out.append(p)
    return abs(sum(x*out[i-1][1]-y*out[i-1][0] for i, (x, y) in enumerate(out)))


def area3(a, b, c):
    u, v = [[x-y for x, y in zip(p[:3], a[:3])] for p in (b, c)]
    return .5*sqrt(sum((u[j]*v[j-1]-v[j]*u[j-1])**2 for j in range(3)))


def calculate(blob):
    need(blob["read_only"] and not blob["writes"] and not blob["trial_authorized"])
    need(blob["schema"] == "m6.study.off_axis.v1" and blob["front_resolution"] == 640)
    need(blob["scale_mm"] == .021 and blob["camera_z_mm"] == 250.)
    need([v["shape"] for v in blob["native"]] == ["current", "target", "low"])
    pts = {i: a for i, *a in blob["vertices"]}
    faces = {i: t for i, *t in blob["triangles"]}
    info = blob["profile"]
    moving = set(info["moving"])
    domain = set(info["domain"])
    threshold = F(blob["scale_mm"])
    tol = 1.e-9

    def shift(i, k):
        return F(pts[i][2])-F(pts[i][3+k]) if i in moving else F(0)

    def projection(p):
        x, y = p[:2]
        return [320+x/blob["mm_per_pixel"], 320-y/blob["mm_per_pixel"]]

    need(len(domain) == 164 and len(moving) == 66)
    need({k for k, t in faces.items() if moving.intersection(t)} == domain)
    need(all(pts[i][3] == pts[i][5] for i in pts) and blob["outside_changes"] > 0)
    diff = {i: shift(i, 0)-shift(i, 1) for i in pts}
    peak = max(map(abs, diff.values()))
    all_area, changed, counted = [], [], []
    for f in domain:
        tri = faces[f]
        values = [diff[i] for i in tri]
        a = area3(*(pts[i] for i in tri))
        all_area.append(a)
        if any(values):
            changed.append(a)
        ratio = sum(fraction([v*s for v in values], threshold) for s in (1, -1))
        counted.append(a*float(ratio))
    data = blob["comparisons"]["different"]
    need(0 <= data["peak_difference_upper_mm"]-float(peak) <= 1.01e-10)
    need(len(changed) == data["different_faces"])
    need(abs(fsum(all_area)-data["reference_area_current_mm2"]) < tol)
    need(abs(fsum(changed)-data["changed_area_mm2"]) < tol)
    need(abs(fsum(counted)-data["above_scale_mm2"]) < tol)
    need(blob["comparisons"]["remote"]["changed_area_mm2"] == 0)

    def at(ids, w, get):
        return fsum(float(get(j))*weight for j, weight in zip(ids, w, strict=True))

    need(len(info["lines"]) == 5 and info["lines"][2]["pixel"] == [320., 320.])
    for i, station in enumerate(info["lines"]):
        need(dist(station["pixel"], [320+(i-2)*352/13, 320]) < tol)
        need(min(station["weights"]) >= 0 and abs(sum(station["weights"])-1) < tol)
        ids, w = faces[station["face"]], station["weights"]
        for k in range(3):
            gap = at(ids, w, lambda i: pts[i][3+k]-pts[i][2])
            need(abs(gap-station["gap_mm"]) < tol)
            if station["face"] not in domain:
                need(station["change_mm"] is None)
            else:
                need(abs(at(ids, w, lambda i: shift(i, k))-station["change_mm"]) < tol)
            need(dist(station["pixel"], projection([at(ids, w, lambda i: pts[i][j]) for j in range(2)])) < tol)
    h = data["witness"]
    tri, bary = faces[h["face"]], h["barycentric"]
    need(tri == h["ordered_vertices"] and min(bary) >= .125)
    depth = []
    for k, entry in enumerate(blob["native"]):
        anchor, point, rounded = entry["reads"]
        need(anchor["pixel"] == [320, 320] and point["pixel"] == h["origin_xy_px"])
        need(rounded["pixel"] == list(map(round, point["pixel"])))
        need(point["triangle"] == rounded["triangle"] == h["face"])
        need(dist(point["barycentric"], bary) < tol)
        need(abs(entry["delta_mm"]-1000*dist(point["world_m"], rounded["world_m"])) < tol)
        for p in (anchor, point, rounded):
            vertices, w = faces[p["triangle"]], p["barycentric"]
            need(min(w) >= 0 and abs(sum(w)-1) < tol)
            need(p["front"]["pixel"] == p["pixel"])
            for angle in ("front", "oblique"):
                need(p[angle]["triangle"] == p["triangle"])
                need(dist(p[angle]["barycentric"], w) < tol)
            world = [at(vertices, w, lambda i: pts[i][j]) for j in (0, 1, 2+k)]
            need(dist([1000*x for x in p["world_m"]], world) < tol)
            need(dist(projection(world), p["pixel"]) < tol)
            need(abs(1000*p["front"]["depth_m"]-(250.-world[2])) < tol)
        depth.append(1000*point["front"]["depth_m"])
    for s, key in enumerate(("left", "right")):
        predicted = at(tri, bary, lambda i: shift(i, s))
        need(abs(predicted-h[key]["depth_change_mm"]) < tol)
        need(abs(predicted-(depth[s+1]-depth[0])) < tol)
    return dict(same_reference_gaps=len(info["lines"]),
                actual_station_values=sum(line["change_mm"] is not None for line in info["lines"]),
                max_mm=float(peak), different_faces=len(changed),
                larger_than_scale_mm2=fsum(counted), continuous_pixel=h["origin_xy_px"],
                off_axis_depth_difference_mm=abs(depth[1]-depth[2]),
                current_rounding_distance_mm=blob["native"][0]["delta_mm"],
                within_same_domain_remote_difference_mm=0)


def check():
    raw = (HERE/"profile.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha256(raw).hexdigest() == PIN)
    return calculate(json.loads(raw))


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
