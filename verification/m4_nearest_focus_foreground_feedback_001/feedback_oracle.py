"""Exact foreground depth and remaining-lattice verification for one captured camera."""

from collections import Counter
from fractions import Fraction as F


def intervals(shape, pixel, size_px):
    """Enumerate eligible centre coordinates independently of producer scanlines."""
    width, height = size_px
    bounds = [(max(0, min(p[i] for p in shape).__floor__() - 1),
               min(limit - 1, max(p[i] for p in shape).__ceil__() + 1))
              for i, limit in enumerate((width, height))]
    return {(y, x) for y in range(bounds[1][0], bounds[1][1] + 1)
            for x in range(bounds[0][0], bounds[0][1] + 1)
            if pixel.inside(pixel.pixel_center(y, x), shape, strict=True)}


def barycentric(p, tri, pixel):
    a, b, c = tri
    area = pixel.signed(a, b, c)
    if not area:
        raise ValueError("foreground_projection_is_degenerate")
    return (pixel.signed(b, c, p) / area, pixel.signed(c, a, p) / area,
            pixel.signed(a, b, p) / area)


def interpolate(p, tri, axis, pixel):
    return sum(x * c[axis] for x, c in zip(barycentric(p, tri, pixel), tri, strict=True))


def face(capture, pose, identity, pixel):
    oid, rid = identity
    mesh = capture["meshes"][oid]
    return pixel.project([mesh["vertices"][v] for v in mesh["faces"][rid]], pose)


def certificate(pose, capture, source, identity, shape, pixel):
    """Check the observed triangle itself, exact affine depth and actual clipping."""
    target = face(capture, pose, source, pixel)
    blocker = face(capture, pose, identity, pixel)
    triangle = [p[:2] for p in blocker]
    if not pixel.signed(*triangle):
        return {"state": "degenerate", "face": triangle}
    patch = pixel.intersection(shape, triangle)
    if abs(pixel.area(patch)) == 0:
        return {"state": "no_overlap", "face": triangle}
    # Difference of affine camera depths attains its extrema on the vertices.
    diffs = [interpolate(p, target, 3, pixel) - interpolate(p, blocker, 3, pixel) for p in patch]
    original_vertex_diffs = [interpolate(p, target, 3, pixel) - p[3] for p in blocker]
    if any(not -1 <= p[2] <= 1 or not p[3] > 0 for p in blocker):
        result = "clipped"
    elif min(diffs) > 0:
        result = "strictly_front"
    elif max(diffs) == min(diffs) == 0:
        result = "equal_depth"
    elif min(diffs) <= 0 < max(diffs):
        result = "crossing_or_touch"
    else:
        result = "behind_or_touch"
    return {"state": result, "minimum_patch_gap_m": min(diffs), "maximum_patch_gap_m": max(diffs),
            "minimum_face_vertex_gap_m": min(original_vertex_diffs), "face": triangle, "patch": patch,
            "target": target, "blocker": blocker}


def independently_blocked(coords, proof, pixel):
    removed = set()
    if proof["state"] != "strictly_front":
        return removed
    for rc in coords:
        q = pixel.pixel_center(*rc)
        if not pixel.inside(q, proof["face"], strict=True):
            continue
        t, b = proof["target"], proof["blocker"]
        if interpolate(q, t, 3, pixel) <= interpolate(q, b, 3, pixel):
            raise ValueError("discarded_pixel_has_no_strict_current_foreground")
        removed.add(rc)
    return removed


def addresses(rows):
    return [(r["row"], r["column"]) for r in rows]


def owners(rows):
    return Counter((r["owner_object_index"], r["owner_source_triangle_index"]) for r in rows
                   if r["owner_object_index"] is not None and r["owner_object_index"] >= 0)


def exact_report(proof):
    return {k: str(v) for k, v in proof.items() if k.endswith("_m")} | {"state": proof["state"]}
