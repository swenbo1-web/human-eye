"""Reconstruct a pinned factory-only analytic graph without Blender.

The independent expressions below implement the geometry of the new 116 test
fixtures on an existing 115 grid. The full packed vertices and triangle order
must first match the actual records. A different platform math result abstains.
"""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import math
from struct import pack, unpack
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_profile
from integer_surface import need


def repeat(case):
    xyz = []
    triangles = []
    for r in range(57):
        for c in range(63):
            x = (-44.2 + 88.4*c/62 + .099*math.sin(1.46*c+2.14*r+.41))*.001*1000.
            y = (-44.1 + 88.2*r/56 + .083*math.cos(1.82*c-2.02*r+.15))*.001*1000.
            z = .031*x-.049*y+.08*math.cos(x/3.7+y/4.1)+.001*x*y-.0006*y*y
            depth = .34*max(0., 1.-((x-.73)/8.8)**2-((y+.54)/7.05)**2)**2
            extra = .046875*max(0., 1.-((x-.5)/3.)**2-((y-3.55)/1.75)**2)**2
            d = {"current": 0., "target": depth+extra, "low": depth-extra}[case]
            xyz.append(unpack("<3f", pack("<3f", x*.001, y*.001, z*.001+d*.001)))
            if c and r:
                j = 63*r+c
                if (c+2*r) % 3 == 0:
                    triangles.extend(((j-64, j-63, j), (j-64, j, j-1)))
                else:
                    triangles.extend(((j-64, j-63, j-1), (j-63, j, j-1)))
    return xyz, triangles


import neighbourhood

VERTEX_PINS = {
    "current": "bb99a1883f59f4c748e03d801669130ae93218053e69d86b895282d764846c86",
    "target": "7c07db5a008ae6de92feab74f12c4694d8b1731b0763a9fb3ee89c595f5a1ebb",
    "low": "4be575cc291b4e443582dfc95f7957a5359ab3c156a1ba69f6b636e671e339dc",
}
TOPOLOGY = "c8e99f697a54a09011e09b5e0e03cd8f7a6e5fdf56972066155ee3a75bc48d79"
WIDTH = F(.10000000149011612)
AXES = {"front": (F(1), F(0)), "oblique": (F(.8660253286361694), F(.5000001192092896))}


def separated(a, b):
    """Strict separating axis for two closed convex polygons. Exact rationals."""
    for p in (a, b):
        for i, (x, y) in enumerate(p):
            nx, ny = y-p[i-1][1], p[i-1][0]-x
            aa, bb = [[nx*r+ny*s for r, s in h] for h in (a, b)]
            if max(aa) < min(bb) or max(bb) < min(aa):
                return True
    return False


def check_view(xyz, faces, index, corners, view):
    """No other triangle may even project into the box. A sufficient test only."""
    c, s = AXES[view]
    norm2 = c*c+s*s
    xy = [(c*x-s*z, y) for x, y, z in xyz]
    i, j, k = faces[index]
    a, b, d = xy[i], xy[j], xy[k]
    need((b[0]-a[0])*(d[1]-a[1]) != (b[1]-a[1])*(d[0]-a[0]))
    # The registered camera origin is (s/4, 0, c/4). Its orthographic
    # x-axis is (c, 0, -s); compensate the departure of c*c+s*s from 1.
    for m in (i, j, k):
        u, v = xy[m]
        x, _, z = xyz[m]
        need(abs(u) < WIDTH*norm2/2 and abs(v) < WIDTH/2)
        need(s*x+c*z < norm2/4)
    quad = [tuple(sum(w*xy[m][j] for w, m in zip(ws, faces[index], strict=True))
                  for j in (0, 1)) for ws in corners]
    x0, y0 = map(min, zip(*quad))
    x1, y1 = map(max, zip(*quad))
    narrowed = 0
    for n, face in enumerate(faces):
        if n == index:
            continue
        p = tuple(xy[m] for m in face)
        xx, yy = zip(*p)
        if max(xx) < x0 or min(xx) > x1 or max(yy) < y0 or min(yy) > y1:
            continue
        narrowed += 1
        need(separated(quad, p))
    return narrowed


def check():
    blob = (HERE/"profile.json").read_bytes().replace(b"\r\n", b"\n")
    need(sha256(blob).hexdigest() == check_profile.PIN)
    data = json.loads(blob)
    result = neighbourhood.example(data)
    h = data["comparisons"]["different"]["witness"]
    index = h["face"]
    x0, y0 = map(F, h["origin_xy_px"])
    front = [((x0+F(i, 2)-320)*WIDTH/640, (320-y0-F(j, 2))*WIDTH/640)
             for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    native = {}
    narrowed = 0
    for k, (case, pin) in enumerate(VERTEX_PINS.items()):
        xyz, faces = repeat(case)
        need(sha256(b"".join(pack("<3f", *v) for v in xyz)).hexdigest() == pin)
        need(sha256(b"".join(pack("<3I", *v) for v in faces)).hexdigest() == TOPOLOGY)
        need(list(faces[index]) == h["ordered_vertices"])
        xyz = [tuple(map(F, row)) for row in xyz]
        native[case] = xyz
        if k:
            need(all(a[:2] == b[:2] for a, b in zip(xyz, native["current"], strict=True)))
        for i, x, y, *z in data["vertices"]:
            need(tuple(map(F, (x, y, z[k]))) == tuple(v*1000 for v in xyz[i]))
        tri = [xyz[i][:2] for i in faces[index]]
        corners = [neighbourhood.weights(tri, p) for p in front]
        need(min(map(min, corners)) > 0)
        for view in AXES:
            narrowed += check_view(xyz, faces, index, corners, view)
    # This synthetic pair has a full fraction on the witness triangle.
    need(set(faces[index]) <= set(data["profile"]["moving"]))
    return dict(geometry="closed square projected on three complete synthetic single meshes",
                scopes=6, faces_per_mesh=len(faces), other_triangles_checked=(len(faces)-1)*6,
                requiring_polygon_separation=narrowed, overlaps=0,
                same_perturbation_min_mm=result["same_perturbation_min_mm"],
                independent_perturbations_min_mm=result["independent_perturbations_min_mm"],
                new_host_reads=0, editing=False)


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, allow_nan=False))
