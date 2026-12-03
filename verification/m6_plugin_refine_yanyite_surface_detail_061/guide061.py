"""Bind the original public polyline continuously to current visible material."""
from dataclasses import dataclass
from fractions import Fraction as F

import numpy as np


def exact(values):
    return tuple(F(float(value)) for value in values)


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b, strict=True))


def clip(bounds, initial, final):
    """Retain t where the affine value between initial and final is >= zero."""
    lo, hi = bounds
    rate = final - initial
    if not rate:
        return (lo, hi) if initial >= 0 else None
    at = -initial / rate
    if rate > 0:
        lo = max(lo, at)
    else:
        hi = min(hi, at)
    return (lo, hi) if lo <= hi else None


def within(a, b, floors=(F(0), F(0), F(0))):
    bounds = (F(0), F(1))
    for x, y, floor in zip(a, b, floors, strict=True):
        bounds = clip(bounds, x - floor, y - floor)
        if bounds is None:
            return None
    return bounds


@dataclass(frozen=True)
class Span:
    row: int
    lo: F
    hi: F
    first: tuple
    last: tuple
    depths: tuple

    def weights(self, t):
        return mix(self.first, self.last, t)

    def depth(self, t):
        return sum(w * z for w, z in zip(self.weights(t), self.depths, strict=True))


def spans(view, start, last):
    s, t = exact(start), exact(last)
    low, high = np.minimum(start, last), np.maximum(start, last)
    rows = np.flatnonzero(((high >= view.lo) & (low <= view.hi)).all(axis=1))
    output = []
    for row in rows:
        idx = view.geometry.faces[row]
        a, b, c = (exact(view.pixel[i]) for i in idx)
        u, v = sub(b, a), sub(c, a)
        det = cross(u, v)
        if not det:
            raise ValueError(f"Line intersects edge-on projection at original row {row}")

        def bary(p):
            q = sub(p, a)
            x, y = cross(q, v) / det, cross(u, q) / det
            return 1 - x - y, x, y

        first, end = bary(s), bary(t)
        interval = within(first, end)
        if interval is not None:
            output.append(Span(int(row), *interval, first, end, exact(view.depth[idx])))
    return output


def material_point(mesh, span, point):
    return (np.asarray(span.weights(point), dtype=np.float64) @ mesh.world[mesh.faces[span.row]])


def validate_front(mesh, pieces, start, stop, chosen, *, reference_depth=None):
    """Compare affine depths at both endpoints of every covered overlap."""
    minimum_clearance = None
    for other in pieces:
        if other.row == chosen.row:
            continue
        lo, hi = max(start, other.lo), min(stop, other.hi)
        if hi < lo:
            continue
        gap = min(chosen.depth(t) - other.depth(t) for t in (lo, hi))
        separation = float(gap) * 1000
        if reference_depth is not None and reference_depth > 2.e-6:
            raise ValueError("Declared angled source cannot reconstruct its exact front material point")
        same_seam = (len(set(mesh.faces[chosen.row]) & set(mesh.faces[other.row])) > 0
                     and any(np.linalg.norm(material_point(mesh, chosen, t) - material_point(mesh, other, t)) < 1.e-11
                             for t in (lo, hi)))
        if separation <= .002:
            if not same_seam or separation < -1.e-7:
                raise ValueError(f"Line source {chosen.row} has unqualified competing row {other.row}, gap {separation:.9g} mm")
            continue
        minimum_clearance = separation if minimum_clearance is None else min(minimum_clearance, separation)
    return minimum_clearance


def guide(mesh, pixels):
    front, angle = mesh.at["front"], mesh.at["oblique"]
    result = []
    for index, (start, last) in enumerate(zip(pixels[:-1], pixels[1:], strict=True)):
        visible = spans(front, start, last)
        stops = sorted({F(0), F(1), *(end for item in visible for end in (item.lo, item.hi))})
        for a, b in zip(stops[:-1], stops[1:], strict=True):
            mid = (a + b) / 2
            candidates = [item for item in visible if item.lo < mid < item.hi]
            if not candidates:
                raise ValueError(f"No current surface on guide interval {index}/{a}/{b}")
            winner = max(candidates, key=lambda item: (item.depth(mid), -item.row))
            if (not mesh.main_faces[winner.row] or mesh.normals[winner.row] @ front.back < .25
                    or mesh.normals[winner.row] @ angle.back < .25):
                raise ValueError(f"Wrong layer or orientation on guide row {winner.row}")
            clearance = validate_front(mesh, visible, a, b, winner)
            world = [material_point(mesh, winner, t) for t in (a, b)]
            angular_pixels, depth = angle.project(world)
            angular = spans(angle, *angular_pixels)
            source = next((row for row in angular if row.row == winner.row), None)
            if source is None or float(source.lo) > 1.e-7 or float(1 - source.hi) > 1.e-7:
                raise ValueError(f"Guide row {winner.row} cannot be bound across the angled interval")
            join_error = max(abs(float(source.depth(t)) - z) for t, z in zip((F(0), F(1)), depth, strict=True))
            gap = validate_front(mesh, angular, F(0), F(1), source, reference_depth=join_error)
            if join_error > 2.e-6:
                raise ValueError(f"Angled guide row {winner.row} did not preserve the anchored depth")
            if result and np.linalg.norm(world[0] - result[-1]["world"][-1]) > 2.e-6:
                raise ValueError(f"Gap or disconnected first layer at guide row {winner.row}")
            result.append({"segment": index, "parameter": [str(a), str(b)], "native_triangle": winner.row,
                           "native_polygon": int(mesh.polygons[winner.row]), "parent_vertices": mesh.faces[winner.row].tolist(),
                           "parent_loop_corners": mesh.loops[winner.row].tolist(),
                           "start_barycentric": [str(w) for w in winner.weights(a)],
                           "end_barycentric": [str(w) for w in winner.weights(b)],
                           "world": [point.tolist() for point in world], "angle_reprojection_error_mm": join_error * 1000,
                           "resolved_competing_depth_mm": {"front": clearance, "angle": gap}})
    return result
