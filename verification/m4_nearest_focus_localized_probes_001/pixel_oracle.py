"""Independent exact screen-space oracle for actual orthographic pixel centres."""

from collections import Counter
from fractions import Fraction as F


def signed(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def area(poly):
    return sum(signed((0, 0), a, b) for a, b in zip(poly, poly[1:] + poly[:1]))


def multiply(left, right):
    columns = list(zip(*right, strict=True))
    return tuple(tuple(sum(a * b for a, b in zip(row, col, strict=True))
                       for col in columns) for row in left)


def project(vertices, pose):
    w, h = pose["size_px"]
    view, clip = (tuple(tuple(map(F, row)) for row in pose[key])
                  for key in ("view_matrix", "projection_matrix"))
    combined = multiply(clip, view)
    coordinates = multiply(combined, tuple(zip(*[(*map(F, p), F(1)) for p in vertices], strict=True)))
    depths, = multiply((view[2],), tuple(zip(*[(*map(F, p), F(1)) for p in vertices], strict=True)))
    output = []
    for (x, y, ndc, q), z in zip(zip(*coordinates, strict=True), depths, strict=True):
        if q != 1:
            raise ValueError("nonorthographic_probe_camera")
        output.append(((x + 1) * (w - 1) / 2, (1 - y) * (h - 1) / 2, ndc, -z))
    return output


def boundary(points):
    nodes = sorted(set(tuple(p[:2]) for p in points))
    def sweep(seq):
        hull = []
        for p in seq:
            while len(hull) > 1 and signed(*hull[-2:], p) <= 0:
                hull.pop()
            hull.append(p)
        return hull
    return sweep(nodes)[:-1] + sweep(reversed(nodes))[:-1]


def intersection(subject, clip):
    if area(clip) < 0:
        clip = clip[::-1]
    output = subject
    for a, b in zip(clip, clip[1:] + clip[:1], strict=True):
        vertices = []
        for u, v in zip(output, output[1:] + output[:1], strict=True):
            dist_u, dist_v = signed(a, b, u), signed(a, b, v)
            if dist_u >= 0:
                vertices.append(u)
            if dist_u * dist_v < 0:
                t = dist_u / (dist_u - dist_v)
                vertices.append(tuple(x + t * (y - x) for x, y in zip(u, v, strict=True)))
        output = vertices
    return output


def inside(point, polygon, *, strict=False):
    if len(polygon) < 3 or area(polygon) == 0:
        return False
    sign = 1 if area(polygon) > 0 else -1
    sides = (sign * signed(a, b, point)
             for a, b in zip(polygon, polygon[1:] + polygon[:1], strict=True))
    return all(x > 0 if strict else x >= 0 for x in sides)


def support(corners, sections, pose):
    source = [point[:2] for point in project(corners, pose)]
    projected_rings = [boundary(project(ring["corners_world_m"], pose)) for ring in sections]
    for ring in projected_rings:
        if len(ring) != 4:
            raise ValueError("probe_pose_has_degenerate_mouth_projection")
        source = intersection(source, ring)
    return source


def pixel_center(row, column):
    return F(2 * column + 1, 2), F(2 * row + 1, 2)


def triangles(capture, pose, displayed):
    """Project every allowed original face, retaining absolute mesh/source order and depth."""
    result = []
    offset = 0
    for oid, mesh in enumerate(capture["meshes"]):
        if displayed[mesh["object_id"]]:
            points = project(mesh["vertices"], pose)
            for rid, face in enumerate(mesh["faces"]):
                corners = tuple(points[k] for k in face)
                size = signed(*corners)
                if size:
                    xs, ys = zip(*(p[:2] for p in corners), strict=True)
                    result.append((oid, rid, offset + rid, corners, size, min(xs), max(xs), min(ys), max(ys)))
        offset += len(mesh["faces"])
    return result


def nearest(point, projected):
    hits = []
    for oid, rid, global_row, (a, b, c), size, low_x, high_x, low_y, high_y in projected:
        x, y = point
        if not low_x <= x <= high_x or not low_y <= y <= high_y:
            continue
        weights = (signed(b, c, point) / size, signed(c, a, point) / size,
                   signed(a, b, point) / size)
        if min(weights) < 0:
            continue
        ndc, depth = (sum(w * p[i] for w, p in zip(weights, (a, b, c), strict=True)) for i in (2, 3))
        if -1 <= ndc <= 1 and depth > 0:
            hits.append((depth, oid, rid, global_row))
    if not hits:
        return None, ()
    first = min(hits)
    return first, tuple(row for row in hits if row[0] == first[0])


def uniform_positions(pose):
    width, height = pose["size_px"]
    return [(min(height - 1, (2 * j + 1) * height // 16),
             min(width - 1, (2 * i + 1) * width // 16))
            for j in range(8) for i in range(8)]


def summarize_owners(rows):
    return dict(Counter(f"{r['owner_object_index']}/{r['owner_source_triangle_index']}" for r in rows))
